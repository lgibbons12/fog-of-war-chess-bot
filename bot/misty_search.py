# SPDX-License-Identifier: GPL-3.0-or-later
# Adapted from Brian Liou's Misty (https://github.com/brianhliou/misty),
# src/fow_chess/cfr/gt_cfr.py and cfr/leaf_eval.py at db06fc7b1e2fd37956af3ecdd1ec0fc59aa11334.
# This adaptation uses the MIT referee, bounded wall time, and an optional opponent prior.
"""One-sided growing-tree PCFR+ over observation-consistent hypothetical worlds."""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
import math
import random
import sys
import time

import chess

from referee import FowBoard, fow_moves, observation, outcome, position_key

OpponentProfile = Callable[[FowBoard, Sequence[chess.Move]], Mapping[chess.Move, float]]
# Optional batch leaf evaluator (bot/stockfish_leaf.py): non-terminal boards and our side ->
# values in [-0.99, 0.99] on the material leaf's scale. Any exception switches it off.
LeafEval = Callable[[Sequence[FowBoard], chess.Color], Sequence[float]]
PositionKey = tuple[str, chess.Color, int, int | None]
PIECE_VALUES = (100, 320, 330, 500, 900)
PROFILE_MIX = 0.20
SAMPLED_LOSS_PENALTY = 0.12
TACTICAL_ROOTS = 8


@dataclass(frozen=True, slots=True)
class SearchResult:
    move: chess.Move
    expansions: int  # completed non-root expansions
    max_depth: int  # deepest ply evaluated in a complete pass (or root bootstrap)
    worlds: int
    nodes: int  # constructed nodes in complete expansions, including roots
    iterations: int  # complete equilibrium passes over both players and all worlds
    tree_depth: int
    profile_infosets: int
    timed_out: bool
    root_replies: int  # distinct root moves with a reply visited in a complete pass
    root_continuations: int  # distinct root moves with our next move visited in a complete pass
    root_counter_replies: int  # distinct root moves with a second opponent reply visited
    # Per-root selection score of the last complete pass, in ``roots`` order (higher is
    # better; the move above maximizes it), and the one-ply mean leaf values. Empty when
    # no bootstrap completed. Used by the experimental hybrid rerank (ADR draft, Dec 7).
    root_scores: tuple[float, ...] = ()
    root_means: tuple[float, ...] = ()
    leaf_evals: int = 0  # leaf values asked of the optional engine evaluator (Dec 7 experiment)
    leaf_failed: bool = False  # the engine evaluator raised; material values were used after that


class _Deadline(Exception):
    pass


class _ChildRepetitions:
    """Let the referee compute a child's repetition key and include the child itself."""

    def __init__(self, past: Counter[PositionKey]):
        self.past = past
        self.key: PositionKey | None = None

    def __getitem__(self, key: PositionKey) -> int:
        self.key = key
        return self.past[key] + 1


@dataclass(slots=True)
class _InfoSet:
    regrets: dict[int, float] = field(default_factory=dict)
    last_regret: dict[int, float] = field(default_factory=dict)
    visits: int = 0
    action_visits: Counter[int] = field(default_factory=Counter)
    value_sums: dict[int, float] = field(default_factory=dict)
    squared_sums: dict[int, float] = field(default_factory=dict)
    prior_sums: dict[int, float] = field(default_factory=dict)

    def strategy(self, keys: Sequence[int]) -> list[float]:
        """Normalize positive predictive regrets and mix any opponent-only prior."""
        positive = [max(0.0, self.regrets.get(k, 0.0) + self.last_regret.get(k, 0.0))
                    for k in keys]
        total = sum(positive)
        probabilities = [v / total for v in positive] if total else [1 / len(keys)] * len(keys)
        if self.prior_sums:
            prior = [self.prior_sums.get(k, 0.0) for k in keys]
            total = sum(prior)
            if total:
                probabilities = [(1 - PROFILE_MIX) * p + PROFILE_MIX * v / total
                                 for p, v in zip(probabilities, prior)]
        return probabilities

    def seed_prior(self, keys: Sequence[int], weights: Sequence[float]) -> None:
        """Pool normalized estimates from worlds sharing this information set."""
        total = sum(weights)
        if total:
            for key, weight in zip(keys, weights):
                self.prior_sums[key] = self.prior_sums.get(key, 0.0) + weight / total

    def puct(self, key: int) -> float:
        """Misty's empirical-variance exploration score, with two prior ±1 samples."""
        visits = self.action_visits[key]
        value_sum = self.value_sums.get(key, 0.0)
        mean = value_sum / visits if visits else 0.0
        prior_mean = value_sum / (visits + 2)
        variance = (self.squared_sums.get(key, 0.0) + 2) / (visits + 2) - prior_mean**2
        return mean + math.sqrt(max(0.0, variance) * max(1, self.visits)) / (1 + visits)


@dataclass(slots=True)
class _Node:
    board: FowBoard
    key: PositionKey | None  # immediate king-capture terminals need no repetition key
    parent_histories: tuple[int, int]
    incoming_action: int  # -1 for roots, whose supplied histories are current
    value: float
    expandable: bool
    depth: int
    first_action: int = 0  # bit for the root move that reached this node
    children: list[tuple[chess.Move, int, _Node]] = field(default_factory=list)
    keys: tuple[int, ...] = ()
    info: _InfoSet | None = None  # populated only when expanded


def _move_key(move: chess.Move) -> int:
    """Encode a chess action as a cheap, collision-free regret-table key."""
    return move.from_square | (move.to_square << 6) | ((move.promotion or 0) << 12)


def _sample(probabilities: Sequence[float], rng: random.Random) -> int:
    """Sample from an ordered, normalized discrete strategy."""
    threshold = rng.random()
    cumulative = 0.0
    for index, probability in enumerate(probabilities):
        cumulative += probability
        if threshold < cumulative:
            return index
    return len(probabilities) - 1


def _material_value(board: FowBoard, side: chess.Color) -> float:
    """Use Misty's material leaf scale, with king outcomes handled by the referee."""
    ours, theirs = board.occupied_co[side], board.occupied_co[not side]
    pieces = (board.pawns, board.knights, board.bishops, board.rooks, board.queens)
    score = sum(value * ((piece & ours).bit_count() - (piece & theirs).bit_count())
                for piece, value in zip(pieces, PIECE_VALUES))
    return min(0.99, max(-0.99, math.tanh(score / 500.0)))


class _Search:
    def __init__(self, side: chess.Color, rng: random.Random, deadline: float,
                 profile: OpponentProfile | None, depth_priority: bool,
                 leaf_eval: LeafEval | None = None, leaf_max_depth: int = 1_000_000):
        self.side = side
        self.leaf_eval = leaf_eval
        self.leaf_max_depth = leaf_max_depth
        self.leaf_evals = 0
        self.leaf_failed = False
        self.rng = rng
        self.equilibrium_rng = random.Random(rng.getrandbits(64))
        self.deadline = deadline
        self.profile = profile
        self.depth_priority = depth_priority
        self.history_ids: dict[tuple[chess.Color, int, int, str], int] = {}
        self.infosets: dict[int, _InfoSet] = {}
        self.nodes = 0
        self.tree_depth = 0
        self.pass_depth = 0
        self.pass_replies = 0
        self.pass_continuations = 0
        self.pass_counter_replies = 0
        self.profile_infosets = 0

    def check_time(self) -> None:
        """Abort before continuing any uncommitted tree work past the wall deadline."""
        if time.perf_counter() >= self.deadline:
            raise _Deadline

    def history_id(self, board: FowBoard, side: chess.Color, parent: int, action: int) -> int:
        """Intern each private observation and own action as an exact history key."""
        key = (side, parent, action, observation(board, side))
        return self.history_ids.setdefault(key, len(self.history_ids))

    def root(self, board: FowBoard) -> tuple[_Node, Counter[PositionKey]] | None:
        """Build a root from one supplied world and count its real hypothetical history."""
        history = board.copy()
        key = position_key(history)
        repetitions = Counter({key: 1})
        while history.move_stack:
            self.check_time()
            history.pop()
            repetitions[position_key(history)] += 1
        if outcome(board, repetitions) is not None:
            return None
        ids = (self.history_id(board, chess.BLACK, -1, -1),
               self.history_id(board, chess.WHITE, -1, -1))
        return _Node(board, key, ids, -1, 0.0, True, 0), repetitions

    def expand(self, node: _Node, repetitions: Counter[PositionKey],
               moves: Sequence[chess.Move]) -> None:
        """Build all referee-legal children, then publish the whole expansion at once."""
        self.check_time()
        keys = tuple(_move_key(move) for move in moves)
        children = []
        depth = node.depth + 1
        turn = node.board.turn
        child_repetitions = _ChildRepetitions(repetitions) if self.depth_priority else None
        histories = node.parent_histories
        if node.incoming_action != -1:
            # Leaves carry values alone until expanded. Computing their private
            # observations eagerly would pay for both players on every child.
            histories = (self.history_id(node.board, chess.BLACK, histories[chess.BLACK],
                                         node.incoming_action if turn == chess.WHITE else -1),
                         self.history_id(node.board, chess.WHITE, histories[chess.WHITE],
                                         node.incoming_action if turn == chess.BLACK else -1))
        for index, (move, action) in enumerate(zip(moves, keys)):
            self.check_time()
            board = node.board.copy(stack=False)
            board.push(move)
            if child_repetitions is None:
                key = position_key(board)
                repetitions[key] += 1
                result = outcome(board, repetitions)
                repetitions[key] -= 1
            else:
                child_repetitions.key = None
                result = outcome(board, child_repetitions)
                key = child_repetitions.key
            if result is None:
                value = 0.0 if self.leaf_eval is not None and depth <= self.leaf_max_depth                     else _material_value(board, self.side)
            else:
                winner = result[0]
                value = 0.0 if winner == "1/2-1/2" else (1.0 if (winner == "1-0") == self.side else -1.0)
            first_action = node.first_action or (1 << index)
            children.append((move, action, _Node(board, key, histories, action, value,
                                                  result is None, depth, first_action)))

        if self.leaf_eval is not None and depth <= self.leaf_max_depth:
            self._engine_values([child for _, _, child in children if child.expandable])

        info_id = histories[turn]
        weights = []
        if self.profile is not None and turn != self.side:
            prior = self.profile(node.board, moves)
            if prior:
                weights = [float(prior.get(move, 0.0)) for move in moves]
                if any(not math.isfinite(w) or w < 0 for w in weights):
                    raise ValueError("Opponent profile weights must be finite and nonnegative")
        self.check_time()
        info = self.infosets.get(info_id)
        if info is None:
            info = self.infosets[info_id] = _InfoSet()
            if children:
                select = max if turn == self.side else min
                seed = select(children, key=lambda edge: edge[2].value)[1]
                info.regrets[seed] = 1.0
        if weights and sum(weights):
            self.profile_infosets += not info.prior_sums
            info.seed_prior(keys, weights)
        node.children, node.keys, node.info = children, keys, info
        node.expandable = any(child.expandable for _, _, child in children)
        self.nodes += len(children)
        self.tree_depth = max(self.tree_depth, depth)

    def _engine_values(self, leaves: list[_Node]) -> None:
        """Set engine leaf values on new non-terminal children, or material values if it fails."""
        if not leaves:
            return
        values = None
        if self.leaf_eval is not None:
            try:
                values = list(self.leaf_eval([leaf.board for leaf in leaves], self.side))
                if len(values) != len(leaves):
                    raise ValueError("leaf evaluator returned the wrong number of values")
                self.leaf_evals += len(leaves)
            except Exception as error:
                print(f"misty_search: leaf evaluator failed: {error!r}", file=sys.stderr, flush=True)
                self.leaf_eval = None
                self.leaf_failed = True
                values = None
        for index, leaf in enumerate(leaves):
            leaf.value = values[index] if values is not None else _material_value(leaf.board, self.side)

    def equilibrium(self, node: _Node, player: chess.Color) -> float:
        """Traverse all actions for the updating player and sample the other player's reply."""
        if node.depth > self.pass_depth:
            self.pass_depth = node.depth
        if node.depth == 2:
            self.pass_replies |= node.first_action
        elif node.depth == 3:
            self.pass_continuations |= node.first_action
        elif node.depth == 4:
            self.pass_counter_replies |= node.first_action
        info = node.info
        if info is None:
            return node.value if player == self.side else -node.value
        self.check_time()
        strategy = info.strategy(node.keys)
        info.visits += 1
        if node.board.turn != player:
            return self.equilibrium(node.children[_sample(strategy, self.equilibrium_rng)][2], player)

        values = [self.equilibrium(child, player) for _, _, child in node.children]
        value = sum(p * v for p, v in zip(strategy, values))
        for key, action_value in zip(node.keys, values):
            regret = action_value - value
            info.regrets[key] = max(0.0, info.regrets.get(key, 0.0) + regret)
            info.last_regret[key] = regret
            info.action_visits[key] += 1
            info.value_sums[key] = info.value_sums.get(key, 0.0) + action_value
            info.squared_sums[key] = info.squared_sums.get(key, 0.0) + action_value**2
        return value

    def expansion_path(self, root: _Node, explorer: chess.Color) -> list[_Node]:
        """Follow Misty's strategy-support/PUCT mixture to a nonterminal frontier node."""
        path = [root]
        node = root
        while node.info is not None:
            self.check_time()
            candidates = [(key, child) for _, key, child in node.children if child.expandable]
            keys = [key for key, _ in candidates]
            strategy = node.info.strategy(keys)
            if node.board.turn != explorer:
                index = _sample(strategy, self.rng)
            elif self.rng.random() < 0.5:
                index = self.rng.choice([i for i, p in enumerate(strategy) if p > 0.0])
            else:
                index = max(range(len(keys)), key=lambda i: node.info.puct(keys[i]))
            node = candidates[index][1]
            path.append(node)
        return path

    def grow(self, path: Sequence[_Node], past: Counter[PositionKey]) -> None:
        """Extend one frontier and retain per-path repetitions without copying full boards."""
        repetitions = past.copy()
        for node in path[1:]:
            assert node.key is not None
            repetitions[node.key] += 1
        leaf = path[-1]
        self.expand(leaf, repetitions, fow_moves(leaf.board))
        for ancestor in reversed(path[:-1]):
            ancestor.expandable = any(child.expandable for _, _, child in ancestor.children)
            if ancestor.expandable:
                break

    def tactical_path(self, root: _Node, action: int, explorer: chess.Color,
                      progress: int) -> list[_Node]:
        """Examine a strong reply and our counter before resuming Misty's frontier walk."""
        branch = root.children[action][2]
        if progress == 1:
            replies = [child for _, _, child in branch.children if child.expandable]
            reply = min(replies, key=lambda child: child.value)
            return [root, branch, reply]
        if progress in (2, 3):
            path = [root, branch]
            for _ in range(progress - 1):
                expanded = [child for _, _, child in path[-1].children
                            if child.expandable and child.info]
                if not expanded:
                    break
                path.append(expanded[0])
            continuations = [child for _, _, child in path[-1].children if child.expandable]
            select = max if path[-1].board.turn == self.side else min
            return [*path, select(continuations, key=lambda child: child.value)]
        return [root, *self.expansion_path(branch, explorer)]


def _tactical_branch(trees: Sequence[tuple[_Node, Counter[PositionKey]]],
                     ranked: Sequence[int], work: Sequence[Sequence[int]],
                     sizes: Sequence[int], rng: random.Random) -> tuple[int, int] | None:
    """Balance growth over competitive root actions and their reachable worlds."""
    frontiers = []
    for action in ranked:
        worlds = [i for i, (root, _) in enumerate(trees) if root.children[action][2].expandable]
        if worlds:
            frontiers.append((action, worlds))
            if len(frontiers) == TACTICAL_ROOTS:
                break
    if not frontiers:
        return None
    leader, leader_worlds = frontiers[0]
    verified = [i for i in leader_worlds if work[i][leader] == 3]
    # Give the current leader a fifth-ply check once the alternatives have
    # reply coverage. Limit this extra allocation to one world per candidate.
    if verified and not any(row[leader] >= 4 for row in work) and all(
            any(row[action] for row in work) for action, _ in frontiers):
        return min(verified, key=lambda i: sizes[i]), leader
    action, worlds = min(frontiers, key=lambda frontier: sum(row[frontier[0]] for row in work))
    # Broaden after one fourth-ply threat check per root. The first two worlds,
    # when available, get a reply and continuation before that threat check.
    covered = [i for i in worlds if work[i][action] >= 2]
    verified_reply = len(covered) >= min(2, len(worlds)) and not any(
        row[action] >= 3 for row in work)
    eligible = covered if verified_reply else worlds
    world = min(eligible, key=lambda i: (work[i][action] != 1, work[i][action], sizes[i], rng.random()))
    return world, action


def search(boards: Sequence[FowBoard], roots: Sequence[chess.Move], side: chess.Color,
           rng: random.Random, *, deadline: float, max_expansions: int,
           opponent_profile: OpponentProfile | None = None,
           depth_priority: bool = False, leaf_eval: LeafEval | None = None,
           leaf_max_depth: int = 1_000_000) -> SearchResult:
    """Choose a root move by shared-information-set PCFR+, returning the last complete pass.

    ``boards`` are hypotheses derived from our observations and must agree on our
    current view. ``roots`` are observation-legal moves in fallback order. The
    first root is the fallback when no complete bootstrap fits the deadline.
    ``deadline`` is an absolute ``perf_counter`` timestamp. ``max_expansions``
    limits post-bootstrap expansion so changing time alone can be measured.
    Depth priority batches growth and covers replies and continuations across
    promising root actions before spending more search on an individual line.
    ``leaf_eval`` (optional) replaces the material leaf value of new non-terminal
    nodes at most ``leaf_max_depth`` plies below the root; deeper nodes and any
    node after an evaluator exception keep the material value.
    """
    if not roots:
        raise ValueError("Search requires at least one observation-legal root move")
    if max_expansions < 0:
        raise ValueError("max_expansions must be nonnegative")
    selected = roots[0]
    expansions = depth = iterations = worlds = 0
    replies = continuations = counter_replies = 0
    timed_out = False
    root_scores: tuple[float, ...] = ()
    root_means: tuple[float, ...] = ()
    solver = _Search(side, rng, deadline, opponent_profile, depth_priority, leaf_eval, leaf_max_depth)
    trees: list[tuple[_Node, Counter[PositionKey]]] = []
    try:
        root_set = set(roots)
        for board in boards:
            solver.check_time()
            if board.turn != side or not root_set.issubset(fow_moves(board)):
                continue
            world = solver.root(board)
            if world is not None and (not trees or world[0].parent_histories[side]
                                     == trees[0][0].parent_histories[side]):
                trees.append(world)
        for node, repetitions in trees:
            solver.expand(node, repetitions, roots)
            solver.nodes += 1
        if trees:
            worlds = len(trees)
            depth = 1
            values = [[node.children[i][2].value for node, _ in trees] for i in range(len(roots))]
            losses = [row.count(-1.0) / worlds for row in values]
            means = [sum(row) / worlds for row in values]
            best = max(range(len(roots)), key=lambda i: means[i] - SAMPLED_LOSS_PENALTY * losses[i])
            selected = roots[best]
            root_means = tuple(means)
            root_scores = tuple(means[i] - SAMPLED_LOSS_PENALTY * losses[i] for i in range(len(roots)))
            info = trees[0][0].info
            keys = trees[0][0].keys
            assert info is not None
            info.regrets = {keys[best]: 1.0}
            sizes = [len(roots) + 1] * worlds
            work = [[0] * len(roots) for _ in trees] if depth_priority else []
            while means[best] < 1.0:
                solver.check_time()
                solver.pass_depth = 0
                solver.pass_replies = solver.pass_continuations = solver.pass_counter_replies = 0
                for player in (side, not side):
                    for node, _ in trees:
                        solver.equilibrium(node, player)
                solver.check_time()
                strategy = info.strategy(keys)
                selected = roots[max(range(len(roots)), key=lambda i: (
                    strategy[i] - SAMPLED_LOSS_PENALTY * losses[i], means[i]))]
                root_scores = tuple(strategy[i] - SAMPLED_LOSS_PENALTY * losses[i] for i in range(len(roots)))
                iterations += 1
                depth = max(depth, solver.pass_depth)
                replies |= solver.pass_replies
                continuations |= solver.pass_continuations
                counter_replies |= solver.pass_counter_replies
                if expansions >= max_expansions:
                    break
                before_batch = expansions
                batch = 1 if not depth_priority or iterations < 2 else (2 if solver.nodes < 2000 else 4)
                if depth_priority:
                    ranked = sorted(range(len(roots)), key=lambda i: (
                        strategy[i] - SAMPLED_LOSS_PENALTY * losses[i], means[i]), reverse=True)
                for _ in range(min(batch, max_expansions - expansions)):
                    solver.check_time()
                    explorer = side if expansions % 2 == 0 else not side
                    if depth_priority:
                        branch = _tactical_branch(trees, ranked, work, sizes, solver.rng)
                        if branch is None:
                            break
                        world_index, action = branch
                        node, past = trees[world_index]
                        path = solver.tactical_path(node, action, explorer, work[world_index][action])
                        work[world_index][action] += 1
                    else:
                        growable = [i for i, (node, _) in enumerate(trees) if node.expandable]
                        if not growable:
                            break
                        world_index = min(growable, key=lambda i: (sizes[i], solver.rng.random()))
                        node, past = trees[world_index]
                        path = solver.expansion_path(node, explorer)
                    before = solver.nodes
                    solver.grow(path, past)
                    sizes[world_index] += solver.nodes - before
                    expansions += 1
                if expansions == before_batch:
                    break
    except _Deadline:
        timed_out = True
    return SearchResult(selected, expansions, depth, worlds, solver.nodes, iterations,
                        solver.tree_depth, solver.profile_infosets, timed_out,
                        replies.bit_count(), continuations.bit_count(), counter_replies.bit_count(),
                        root_scores, root_means, solver.leaf_evals, solver.leaf_failed)
