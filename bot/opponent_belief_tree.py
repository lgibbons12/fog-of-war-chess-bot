"""Fog chess tree search with independently reconstructed opponent information sets."""
from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from time import perf_counter

import chess

from bot.deep_search import material, to_scale
from bot.misty_belief import (_can_match, _changed_visible_pieces, _matches_visible_pieces,
                              _view_masks)
from bot.particles import CaptureModel, OpponentModel
from referee import FowBoard, fow_moves, observation, outcome, position_key

View = tuple[str, chess.Move | None]
History = tuple[View, ...]
CAPTURE_PRIOR = CaptureModel()


class PlyBudgetExhausted(Exception):
    """The tree has consumed its allowed move-by-world expansions."""


class SearchExpired(Exception):
    """The current comparison did not finish within its clock budget."""


def check_time(deadline: float) -> None:
    if perf_counter() >= deadline:
        raise SearchExpired


@dataclass(frozen=True)
class World:
    board: FowBoard
    repetitions: Counter
    weight: float = 1.0

    def push(self, move: chess.Move, *, likelihood: float = 1.0,
             keep_history: bool = False) -> World:
        """Return a successor without changing the parent board or its counts."""
        board = self.board.copy(stack=keep_history)
        board.push(move)
        key = position_key(board)
        reset = board.halfmove_clock == 0 or key[2] != self.board.clean_castling_rights()
        repetitions = Counter() if reset else self.repetitions.copy()
        repetitions[key] += 1
        return World(board, repetitions, self.weight * likelihood)


def initial_belief() -> list[World]:
    board = FowBoard()
    return [World(board, Counter({position_key(board): 1}))]


def advance(worlds: Sequence[World], view: View, side: chess.Color, width: int,
            deadline: float, *, keep_history: bool = False,
            prior: OpponentModel | None = None,
            retention: str = "top") -> list[World]:
    """Retain the highest-weight histories matching the next referee observation."""
    if prior is None:
        prior = CAPTURE_PRIOR
    observed, known_move = view
    masks = _view_masks(observed)
    matches = []
    for world in worlds:
        check_time(deadline)
        board = world.board
        moves = fow_moves(board)
        changes = _changed_visible_pieces(board, masks)
        if board.turn != side:
            weights = prior.weights(board, moves)
            total = sum(weights)
            choices = zip(moves, (weight / total for weight in weights))
        else:
            choices = [(known_move, 1.0)] if known_move in moves else []
        for move, likelihood in choices:
            check_time(deadline)
            if not _can_match(board, move, observed, changes):
                continue
            board.push(move)
            try:
                compatible = (_matches_visible_pieces(board, masks)
                              and observation(board, side) == observed)
            finally:
                board.pop()
            if compatible:
                child = world.push(move, likelihood=likelihood, keep_history=keep_history)
                if outcome(child.board, child.repetitions) is None:
                    matches.append(child)
    if not keep_history:
        merged: dict[tuple, World] = {}
        for world in matches:
            key = (position_key(world.board), world.board.halfmove_clock,
                   frozenset(world.repetitions.items()))
            previous = merged.get(key)
            merged[key] = (world if previous is None else
                           World(previous.board, previous.repetitions, previous.weight + world.weight))
        matches = list(merged.values())
    ranked = sorted(matches, key=lambda world: -world.weight)
    if retention == "unique":
        representatives: dict[tuple, World] = {}
        for world in ranked:
            key = (position_key(world.board), world.board.halfmove_clock)
            representatives.setdefault(key, world)
        ranked = list(representatives.values())
    elif retention != "top":
        raise ValueError(f"unknown belief retention method: {retention}")
    ranked = ranked[:width]
    total = sum(world.weight for world in ranked)
    return [World(world.board, world.repetitions, world.weight / total) for world in ranked]


def private_history(board: FowBoard, side: chess.Color, deadline: float) -> History:
    """Project a full hypothetical game path onto one player's observations and actions."""
    replay = board.root()
    views: list[View] = [(observation(replay, side), None)]
    for move in board.move_stack:
        check_time(deadline)
        own_move = move if replay.turn == side else None
        replay.push(move)
        views.append((observation(replay, side), own_move))
    return tuple(views)


def common_moves(worlds: Sequence[World]) -> list[chess.Move]:
    """Actions legal in every world in this information set, in stable order."""
    legal = fow_moves(worlds[0].board)
    for world in worlds[1:]:
        allowed = set(fow_moves(world.board))
        legal = [move for move in legal if move in allowed]
    return legal


def terminal(world: World, side: chess.Color) -> float | None:
    result = outcome(world.board, world.repetitions)
    if result is None:
        return None
    if result[0] == "1/2-1/2":
        return 0.0
    return 1.0 if (result[0] == "1-0") == side else -1.0


def evaluate(world: World, side: chess.Color) -> float:
    """Evaluate terminal outcome or material from ``side``'s perspective.

    Nonterminal values use only the pieces on the board.  The material
    difference is converted to the tree's bounded scale so terminal wins and
    losses remain dominant.
    """
    end = terminal(world, side)
    if end is not None:
        return end
    return to_scale(material(world.board, side))


def expected(values: Sequence[tuple[float, float]]) -> float:
    """Return the weighted mean utility for one information set."""
    mass = sum(weight for weight, _ in values)
    return sum(weight * value for weight, value in values) / mass


@dataclass(frozen=True)
class Prediction:
    worlds: tuple[World, ...]
    move: chess.Move | None


class OpponentBeliefTree:
    """Cache bounded opponent posteriors and predict one reply per private history."""

    def __init__(self, side: chess.Color, deadline: float, width: int = 24, *,
                 ply_limit: int | None = 1000, prediction_move_limit: int | None = None,
                 prediction_world_limit: int | None = None, continuation_limit: int | None = None,
                 reuse_transitions: bool = False):
        self.side = side
        self.deadline = deadline
        self.width = width
        self.ply_limit = ply_limit
        self.plies = 0
        self.prediction_move_limit = prediction_move_limit
        self.prediction_world_limit = prediction_world_limit
        self.continuation_limit = continuation_limit
        self.transitions: dict[tuple[int, chess.Move], tuple[World, World]] | None = (
            {} if reuse_transitions else None)
        self.prefixes: dict[History, list[World]] = {}
        self.predictions: dict[History, Prediction] = {}
        self.root_replies: dict[chess.Move, Counter[chess.Move]] = {}

    def _value(self, world: World, side: chess.Color) -> float:
        """Return the material-only minimax utility for one world."""
        return evaluate(world, side)

    def _push(self, world: World, move: chess.Move, *, keep_history: bool = False) -> World:
        """Charge one move on one board to the shared decision-tree budget."""
        check_time(self.deadline)
        transitions = self.transitions
        stored_history = keep_history or transitions is not None
        key = (id(world), move, stored_history)
        if transitions is not None and key in transitions:
            return transitions[key][1]
        if self.ply_limit is not None and self.plies >= self.ply_limit:
            raise PlyBudgetExhausted
        self.plies += 1
        child = world.push(move, keep_history=keep_history or transitions is not None)
        if transitions is not None:
            # Keep the parent alive so its identity remains unique for this decision.
            transitions[key] = (world, child)
        return child

    @staticmethod
    def _rank_replies(board: FowBoard, moves: Sequence[chess.Move]) -> list[chess.Move]:
        """Order by visible captures, promotion, then closeness to the center."""
        def priority(move: chess.Move) -> tuple[int, int]:
            rank = chess.square_rank(move.to_square)
            file = chess.square_file(move.to_square)
            return (move.promotion or 0, -abs(2 * rank - 7) - abs(2 * file - 7))
        weights = CAPTURE_PRIOR.weights(board, list(moves))
        return [move for _, move in sorted(zip(weights, moves),
                key=lambda pair: (pair[0], *priority(pair[1])), reverse=True)]

    def predict(self, history: History) -> Prediction:
        """Replay the opponent's information, then choose its minimax reply.

        The opponent must select one action for all worlds sharing its private
        history.  Since utility is measured for ``self.side``, its action is
        the minimum weighted value among those common actions.
        """
        cached = self.predictions.get(history)
        if cached is not None:
            return cached
        initial = initial_belief()
        first = (observation(initial[0].board, not self.side), None)
        worlds = initial if history[:1] == (first,) else []
        for length in range(2, len(history) + 1):
            check_time(self.deadline)
            if not worlds:
                break
            prefix = history[:length]
            if prefix not in self.prefixes:
                self.prefixes[prefix] = advance(
                    worlds, prefix[-1], not self.side, self.width, self.deadline)
            worlds = self.prefixes[prefix]
        move = None
        if worlds:
            best = float("inf")
            moves = common_moves(worlds)
            if self.prediction_move_limit is not None:
                moves = self._rank_replies(worlds[0].board, moves)[:self.prediction_move_limit]
            for candidate in moves:
                values = []
                for world in worlds[:self.prediction_world_limit]:
                    child = self._push(world, candidate)
                    values.append((world.weight, self._value(child, self.side)))
                value = expected(values)
                if value < best or (value == best and (move is None or candidate.uci() < move.uci())):
                    move, best = candidate, value
        result = Prediction(tuple(worlds), move)
        self.predictions[history] = result
        return result

    def _opponent_layer(self, worlds: Sequence[World], remaining: int,
                        width: int) -> list[tuple[float, float]] | None:
        """Play a shared reply per opponent history, then partition by our new views."""
        values = []
        groups: dict[tuple[str, str], list[World]] = defaultdict(list)
        for world in worlds:
            check_time(self.deadline)
            end = terminal(world, self.side)
            if end is not None:
                values.append((world.weight, end))
                continue
            history = private_history(world.board, not self.side, self.deadline)
            reply = self.predict(history).move
            if reply is None or reply not in fow_moves(world.board):
                return None
            response = self._push(world, reply, keep_history=remaining > 2)
            end = terminal(response, self.side)
            if end is not None or remaining == 1:
                values.append((world.weight, end if end is not None else self._value(response, self.side)))
            else:
                key = observation(world.board, self.side), observation(response.board, self.side)
                groups[key].append(response)

        for group in groups.values():
            leaves = self._our_layer(group, remaining - 1, width)
            if leaves is None:
                return None
            values.extend(leaves)
        return values

    def _our_layer(self, worlds: Sequence[World], remaining: int,
                   width: int) -> list[tuple[float, float]] | None:
        """Rank continuations and choose one action for the whole information set."""
        moves = common_moves(worlds)
        if self.continuation_limit is not None:
            moves = self._rank_replies(worlds[0].board, moves)[:self.continuation_limit]
        candidates_by_value = []
        for move in moves:
            children = [self._push(world, move, keep_history=remaining > 1) for world in worlds]
            leaves = [(child.weight, self._value(child, self.side)) for child in children]
            candidates_by_value.append((expected(leaves), children, leaves))
        if not candidates_by_value:
            return None
        candidates_by_value.sort(key=lambda entry: -entry[0])
        if remaining == 1:
            return candidates_by_value[0][2]
        deeper = []
        for _, children, _ in candidates_by_value[:width]:
            leaves = self._opponent_layer(children, remaining - 1, width)
            if leaves is not None:
                deeper.append(leaves)
        return max(deeper, key=expected) if deeper else None

    def root_value(self, worlds: Sequence[World], move: chess.Move, *,
                   continuation_width: int = 0, fifth_ply: bool = False,
                   reply_only: bool = False, target_depth: int | None = None) -> float | None:
        """Average predicted replies, sharing our continuation across identical views."""
        depth = target_depth if target_depth is not None else (
            2 if reply_only else 5 if fifth_ply else 4 if continuation_width else 3)
        groups: dict[History, list[World]] = defaultdict(list)
        replies: Counter[chess.Move] = Counter()
        mass = sum(world.weight for world in worlds)
        values = []
        for world in worlds:
            check_time(self.deadline)
            child = self._push(world, move, keep_history=True)
            end = terminal(child, self.side)
            if end is not None:
                values.append((world.weight, end))
                continue
            history = private_history(child.board, not self.side, self.deadline)
            # Even the two-ply screen uses the same information-set minimizer
            # as deeper passes.  ``reply_only`` limits our continuation search,
            # but never replaces the opponent's minimax decision with a move
            # ordering heuristic.
            reply = self.predict(history).move
            if reply is None or reply not in fow_moves(child.board):
                return None
            replies[reply] += world.weight / mass
            response = self._push(child, reply, keep_history=depth > 3)
            end = terminal(response, self.side)
            if end is not None:
                values.append((world.weight, end))
                continue
            if reply_only:
                values.append((world.weight, self._value(response, self.side)))
                continue
            key = ((observation(child.board, self.side), move),
                   (observation(response.board, self.side), None))
            groups[key].append(response)

        for group in groups.values():
            leaves = self._our_layer(group, depth - 2, continuation_width)
            if leaves is None:
                return None
            values.extend(leaves)
        self.root_replies[move] = replies
        return expected(values)
