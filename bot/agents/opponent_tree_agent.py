"""V16 with a bounded opponent-belief rerank of its scored moves."""
from __future__ import annotations

from dataclasses import dataclass
from heapq import heappop, heappush
from math import exp
from pathlib import Path
from time import perf_counter

import chess

from bot.agents.hidden_safety_agent import HiddenSafetyAgent
from bot.opponent_belief_tree import (OpponentBeliefTree, PlyBudgetExhausted, SearchExpired, View, World, advance,
                                      initial_belief)
from bot.observation_policy import ObservationPolicy
from referee import fow_moves, observation


@dataclass(frozen=True)
class BeliefSnapshot:
    """A fully synchronized, immutable input snapshot for tree search."""

    worlds: tuple[World, ...]
    cursor: int
    width: int
    generation: int


@dataclass(frozen=True)
class TreeContext:
    """Validated tree inputs; the search never reads mutable agent history."""

    snapshot: BeliefSnapshot
    worlds: tuple[World, ...]
    legal: tuple[frozenset[chess.Move], ...]


class OpponentTreeAgent(HiddenSafetyAgent):
    """Keep V16's baseline and change it only after a completed, safety-checked comparison."""

    history_width = 48
    tree_clock_floor = 90.0
    search_worlds = 6
    search_roots = 4
    search_seconds = 3.0
    deepening_seconds = 3.0
    minimum_depth = 2
    max_depth = 4  # Used by the historical fixed-depth comparison.
    use_priority_queue = True
    stockfish_nodes = 64
    queue_continuation_width = 2
    ply_limit = 3000
    prediction_move_limit = 4
    prediction_world_limit = 6
    continuation_limit = 10
    deepening_roots = 4
    continuation_width = 5
    search_margin = 0.05
    belief_recovery_widths = (48, 144, 432)
    belief_prepare_seconds = 0.15
    belief_prepare_max_seconds = 1.0

    def __init__(self, *args, use_observation_policy: bool = False,
                 observation_policy_path: Path | None = None,
                 belief_retention: str = "top", **kwargs):
        super().__init__(*args, **kwargs)
        if use_observation_policy and observation_policy_path is None:
            observation_policy_path = Path(__file__).resolve().parents[1] / "data" / "observation_policy.json.gz"
        self._history_prior = (
            ObservationPolicy.load(observation_policy_path) if observation_policy_path is not None else None
        )
        self._belief_retention = belief_retention
        self.history_worlds = initial_belief()
        self.history_views: list[View] = []
        self.history_cursor = 0
        self.history_width_now = self.history_width
        self._belief_generation = 0
        self._belief_prepare_budget = self.belief_prepare_seconds
        self._tree_snapshot: BeliefSnapshot | None = BeliefSnapshot(
            tuple(self.history_worlds), 0, self.history_width, self._belief_generation)
        self._tree_preflight_status = "ready"

    def observe(self, obs: str) -> None:
        """Append an observation event without mutating the committed belief."""
        super().observe(obs)
        if self.ply == 0:
            if observation(self.history_worlds[0].board, self.side) != obs:
                # The initial view is deterministic. Keep a fresh root rather than
                # allowing an impossible observation to create an empty belief.
                self.history_worlds = initial_belief()
                self.history_views = []
                self.history_cursor = 0
                self.history_width_now = self.history_width
                self._belief_generation += 1
        else:
            after_own = (self.ply % 2 == 0) != self.side
            self.history_views.append((obs, self.last_move if after_own else None))

    def _commit_belief(self, worlds: list[World], cursor: int, width: int) -> BeliefSnapshot:
        """Commit only a complete, nonempty replay as the next tree snapshot."""
        self.history_worlds = worlds
        self.history_cursor = cursor
        self.history_width_now = width
        self._belief_generation = getattr(self, "_belief_generation", 0) + 1
        self._belief_prepare_budget = self.belief_prepare_seconds
        snapshot = BeliefSnapshot(tuple(worlds), cursor, width, self._belief_generation)
        self._tree_snapshot = snapshot
        self._tree_preflight_status = "ready"
        return snapshot

    def _replay_belief(self, views: tuple[View, ...], width: int,
                       deadline: float) -> list[World] | None:
        """Replay all queued views transactionally at one beam width."""
        worlds = initial_belief()
        for view in views:
            if not worlds:
                return None
            worlds = advance(worlds, view, self.side, width, deadline, keep_history=True,
                             prior=getattr(self, "_history_prior", None),
                             retention=getattr(self, "_belief_retention", "top"))
        return worlds or None

    def _prepare_tree_belief(self, deadline: float) -> BeliefSnapshot | None:
        """Synchronize the belief before tree search, recovering without empty state."""
        views = tuple(self.history_views)
        current_worlds = list(getattr(self, "history_worlds", ()))
        current_cursor = getattr(self, "history_cursor", 0)
        current_width = getattr(self, "history_width_now", self.history_width)

        # Fast path: continue the last committed snapshot. No partial update is
        # committed if a later view times out or produces no compatible worlds.
        worlds = current_worlds
        cursor = current_cursor
        try:
            while cursor < len(views) and worlds:
                next_worlds = advance(worlds, views[cursor], self.side, current_width,
                                       deadline, keep_history=True,
                                       prior=getattr(self, "_history_prior", None),
                                       retention=getattr(self, "_belief_retention", "top"))
                if not next_worlds:
                    break
                worlds = next_worlds
                cursor += 1
            if cursor == len(views) and worlds:
                return self._commit_belief(worlds, cursor, current_width)
        except SearchExpired:
            self._tree_preflight_status = "time_limit"
            self._tree_snapshot = None
            budget = getattr(self, "_belief_prepare_budget", self.belief_prepare_seconds)
            self._belief_prepare_budget = min(self.belief_prepare_max_seconds, budget * 2.0)
            return None

        # Recovery replays the immutable event log from the root with wider beams.
        # A failed recovery leaves the previous committed fields untouched.
        for width in self.belief_recovery_widths:
            if width < current_width:
                continue
            try:
                worlds = self._replay_belief(views, width, deadline)
            except SearchExpired:
                self._tree_preflight_status = "time_limit"
                self._tree_snapshot = None
                budget = getattr(self, "_belief_prepare_budget", self.belief_prepare_seconds)
                self._belief_prepare_budget = min(self.belief_prepare_max_seconds, budget * 2.0)
                return None
            if worlds:
                return self._commit_belief(worlds, len(views), width)

        self._tree_preflight_status = "no_belief"
        self._tree_snapshot = None
        return None

    def _legacy_snapshot(self) -> BeliefSnapshot | None:
        """Build a compatibility snapshot for direct unit calls outside ``_select``."""
        worlds = tuple(getattr(self, "history_worlds", ()))
        if not worlds:
            return None
        return BeliefSnapshot(worlds, getattr(self, "history_cursor", 0),
                              getattr(self, "history_width_now", self.history_width),
                              getattr(self, "_belief_generation", 0))

    def _record_tree_skip(self, reason: str) -> None:
        """Expose why the optional reranker was bypassed for this move."""
        self.stats["opponent_tree_skip"] = reason
        self.stats["opponent_tree_ready"] = False

    def _tree_context(self, snapshot: BeliefSnapshot | None, baseline: chess.Move,
                      moves: list[chess.Move]) -> TreeContext | None:
        """Validate snapshot freshness and the common legal action set."""
        if snapshot is None:
            self._record_tree_skip(getattr(self, "_tree_preflight_status", "no_snapshot"))
            return None
        if snapshot.cursor != len(self.history_views):
            self._record_tree_skip("stale_snapshot")
            return None
        worlds = tuple(snapshot.worlds[:self.search_worlds])
        if not worlds:
            self._record_tree_skip("no_worlds")
            return None
        legal = tuple(frozenset(fow_moves(world.board)) for world in worlds)
        if any(baseline not in menu for menu in legal):
            self._record_tree_skip("baseline_not_common")
            return None
        if not any(move != baseline and all(move in menu for menu in legal) for move in moves):
            self._record_tree_skip("no_common_alternatives")
            return None
        self.stats["opponent_tree_ready"] = True
        return TreeContext(snapshot, worlds, legal)

    def _select(self, remaining: float) -> chess.Move:
        """Complete belief preflight before allowing V16/tree move selection."""
        started = perf_counter()
        if remaining >= self.tree_clock_floor:
            budget = getattr(self, "_belief_prepare_budget", self.belief_prepare_seconds)
            self._prepare_tree_belief(started + min(budget, max(0.0, remaining - 5.0)))
        else:
            self._tree_snapshot = None
            self._tree_preflight_status = "low_clock"
        return super()._select(remaining - (perf_counter() - started))

    def _deepen_queue(self, tree: OpponentBeliefTree, worlds: list[World], baseline: chess.Move,
                      screen: dict[chess.Move, float], *, breadth_first: bool = False) -> tuple[dict[chess.Move, float], int]:
        """Deepen likely challengers, reusing one same-depth baseline score."""
        results = {self.minimum_depth: screen}
        pending: list[tuple[int, float, int, int, chess.Move]] = []
        baseline_prior = self.last_keys[baseline]
        start_depth = self.minimum_depth + 1

        def enqueue(move: chess.Move, depth: int, margin: float, order: int) -> None:
            # A relative play-likelihood heuristic. Discount repeated promotions
            # so another close move can be checked before going much deeper.
            prior = self.last_keys.get(move, baseline_prior)
            weight = exp((margin + 0.25 * (prior - baseline_prior)) / 0.20)
            priority = weight * 0.65 ** (depth - start_depth)
            heappush(pending, (depth if breadth_first else 0, -priority, order, depth, move))

        for order, (move, value) in enumerate(screen.items()):
            if move != baseline:
                enqueue(move, start_depth, value - screen[baseline], order)
        deepest = self.minimum_depth
        unavailable_depth = None
        while pending:
            _, _, order, depth, move = heappop(pending)
            if unavailable_depth is not None and depth >= unavailable_depth:
                continue
            at_depth = results.setdefault(depth, {})
            try:
                if baseline not in at_depth:
                    value = tree.root_value(worlds, baseline, target_depth=depth,
                                            continuation_width=self.queue_continuation_width)
                    if value is None:
                        unavailable_depth = depth
                        continue
                    at_depth[baseline] = value
                value = tree.root_value(worlds, move, target_depth=depth,
                                        continuation_width=self.queue_continuation_width)
            except SearchExpired:
                self.stats["opponent_tree_deepening_timeout"] = depth
                break
            except PlyBudgetExhausted:
                self.stats["opponent_tree_ply_limit_hit"] = True
                break
            if value is None:
                continue
            at_depth[move] = value
            deepest = max(deepest, depth)
            # Terminal wins cannot improve, and clearly inferior moves need no extra pass.
            if value < 1.0 and (breadth_first or value >= at_depth[baseline] - self.score_margin):
                enqueue(move, depth + 1, value - at_depth[baseline], order)
        return results[deepest], deepest

    def _tree_limits(self, started: float) -> tuple[float, float | None, int | None, bool]:
        """Return the screen deadline, optional total deadline, ply cap, and queue mode."""
        deadline = started + self.search_seconds
        return deadline, deadline, self.ply_limit, False

    def _scored_move(self, moves: list[chess.Move], deadline: float, size: int) -> chess.Move | None:
        """Rerank close V16 candidates while preserving its king-risk bound."""
        baseline = super()._scored_move(moves, deadline, size)
        if baseline is None:
            self._record_tree_skip("no_baseline")
            return baseline
        if "evals" not in self.stats or baseline not in self.last_keys:
            self._record_tree_skip("baseline_unscored")
            return baseline
        if self._hidden_clock < self.tree_clock_floor:
            self._record_tree_skip("low_clock")
            return baseline
        # ``None`` is an explicit preflight failure. Only direct unit callers
        # that never initialized the field may use the compatibility snapshot.
        snapshot = (self._tree_snapshot if hasattr(self, "_tree_snapshot")
                    else self._legacy_snapshot())
        context = self._tree_context(snapshot, baseline, moves)
        if context is None:
            return baseline

        started = perf_counter()
        screen_deadline, total_deadline, ply_limit, breadth_first = self._tree_limits(started)
        tree = OpponentBeliefTree(self.side, screen_deadline, ply_limit=ply_limit,
                                  prediction_move_limit=self.prediction_move_limit,
                                  prediction_world_limit=self.prediction_world_limit,
                                  continuation_limit=self.continuation_limit,
                                  reuse_transitions=self.use_priority_queue)
        worlds = list(context.worlds)
        legal = context.legal
        keys = self.last_keys
        alternatives = sorted(
            (move for move in moves if move != baseline and all(move in menu for menu in legal)),
            key=lambda move: (-keys.get(move, float("-inf")), move.uci()),
        )
        if self.minimum_depth == 3:
            alternatives = [move for move in alternatives if move in keys
                            and keys[move] >= keys[baseline] - self.score_margin][:self.search_roots - 1]
        if not alternatives:
            return baseline

        candidates = [baseline, *alternatives]
        scores = {}
        try:
            for move in candidates:
                value = tree.root_value(worlds, move, reply_only=self.minimum_depth == 2)
                if value is not None:
                    scores[move] = value
        except SearchExpired:
            self.stats["opponent_tree_timeout"] = True
        except PlyBudgetExhausted:
            self.stats["opponent_tree_ply_limit_hit"] = True

        shallow_scored = len(scores)
        shallow_plies = tree.plies
        depth = self.minimum_depth if scores else 0
        deepening_started = perf_counter()
        if baseline in scores and len(scores) > 1 and (
                self.minimum_depth == 3 or shallow_scored == len(candidates)):
            tree.deadline = (total_deadline if total_deadline is not None
                             else deepening_started + self.deepening_seconds)
            if self.use_priority_queue:
                scores, depth = self._deepen_queue(tree, worlds, baseline, scores, breadth_first=breadth_first)
            else:
                for target_depth in range(self.minimum_depth + 1, self.max_depth + 1):
                    challengers = sorted((move for move in scores if move != baseline),
                                         key=scores.__getitem__, reverse=True)
                    limit = self.search_roots if target_depth == 3 else self.deepening_roots
                    finalists = [baseline, *challengers[:limit - 1]]
                    deeper_scores = {}
                    try:
                        for index, move in enumerate(finalists):
                            value = tree.root_value(
                                worlds, move, continuation_width=self.continuation_width if target_depth >= 4 else 0,
                                fifth_ply=target_depth == 5)
                            if value is not None:
                                deeper_scores[move] = value
                            elif index < 2:
                                break
                    except SearchExpired:
                        self.stats["opponent_tree_deepening_timeout"] = target_depth
                    except PlyBudgetExhausted:
                        self.stats["opponent_tree_ply_limit_hit"] = True
                    if baseline not in deeper_scores or challengers[0] not in deeper_scores:
                        break
                    scores, depth = deeper_scores, target_depth
        deepening_elapsed = perf_counter() - deepening_started
        if baseline not in scores:
            scores = {}
            depth = 0
        best = self._final_tree_move(baseline, scores)
        self.stats["opponent_tree"] = {
            "worlds": len(worlds),
            "depth": depth,
            "shallow_candidates": len(candidates),
            "shallow_scored": shallow_scored,
            "shallow_plies": shallow_plies,
            "plies": tree.plies,
            "opening_pass": breadth_first,
            "deepening_seconds": deepening_elapsed,
            "predictions": sum(pred.move is not None for pred in tree.predictions.values()),
            "scores": {move.uci(): value for move, value in scores.items()},
            "baseline": baseline.uci(),
            "move": best.uci(),
            "replies": {reply.uci(): round(weight, 3) for reply, weight in
                        tree.root_replies[best].most_common(3)} if best in tree.root_replies else {},
            "seconds": perf_counter() - started,
        }
        return best

    def _final_tree_move(self, baseline: chess.Move,
                         scores: dict[chess.Move, float]) -> chess.Move:
        """Require a clear tree improvement and check it against V16's broad belief."""
        best = max(scores, key=scores.__getitem__) if scores else baseline
        if best == baseline or scores[best] < scores[baseline] + self.search_margin:
            return baseline
        safety_boards = self._boards(2048)
        if not safety_boards:
            return baseline
        risk = self._risk_many(safety_boards, [baseline, best])
        if risk[best][0] > risk[baseline][0] or self._visible_hang(safety_boards[0], best):
            return baseline
        return best


class OpeningTreeAgent(OpponentTreeAgent):
    """Search opening roots breadth-first, then use a clock- and ply-limited queue."""

    tree_clock_floor = 8.0
    opening_turns = 3
    opening_seconds = 3.0
    opening_score_tolerance = 0.10
    opening_baseline_tolerance = 0.08
    opening_temperature = 0.05
    analysis_seconds = 3.0
    ply_limit = 3000

    def _select(self, remaining: float) -> chess.Move:
        """Start a shared wall-clock budget before V16's initial scoring pass."""
        opening = self.ply // 2 < self.opening_turns
        allowance = min(self.max_move_s,
                        self.opening_seconds if opening else self.analysis_seconds)
        self.analysis_deadline = perf_counter() + min(allowance, max(0.0, remaining - 3.0))
        return super()._select(remaining)

    def _belief_move(self, view: str, moves: list[chess.Move], remaining: float,
                     deadline: float) -> tuple[chess.Move | None, str]:
        """Use the scored entry point on budgeted turns, including book positions."""
        if remaining < self.tree_clock_floor:
            return super()._belief_move(view, moves, remaining, deadline)
        seed_deadline = min(deadline, perf_counter() + 1.0, self.analysis_deadline)
        return self._scored_move(moves, seed_deadline, self.enum.size), "scored"

    def _tree_limits(self, started: float) -> tuple[float, float | None, int | None, bool]:
        """Share the move deadline with V16 and reserve time for the final safety check."""
        opening = self.ply // 2 < self.opening_turns
        deadline = self.analysis_deadline - 0.10
        screen_deadline = deadline
        return screen_deadline, deadline, self.ply_limit, opening

    def _final_tree_move(self, baseline: chess.Move,
                         scores: dict[chess.Move, float]) -> chess.Move:
        """Sample close opening moves, weighted toward the best safe score."""
        if self.ply // 2 >= self.opening_turns or not scores:
            return super()._final_tree_move(baseline, scores)

        baseline_key = self.last_keys[baseline]
        plausible = [
            move for move in scores
            if move == baseline or self.last_keys.get(move, float("-inf"))
            >= baseline_key - self.opening_baseline_tolerance
        ]
        if len(plausible) <= 1:
            return baseline
        boards = self._boards(2048)
        if not boards:
            return baseline
        risk = self._risk_many(boards, plausible)
        safe = [
            move for move in plausible
            if move == baseline or (scores[move] > -1.0
                and risk[move][0] <= risk[baseline][0]
                and not self._visible_hang(boards[0], move))
        ]
        best_score = max(scores[move] for move in safe)
        pool = [move for move in safe if scores[move] >= best_score - self.opening_score_tolerance]
        if len(pool) == 1:
            return pool[0]
        weights = [exp((scores[move] - best_score) / self.opening_temperature) for move in pool]
        self.stats["opening_choices"] = [move.uci() for move in pool]
        return self.rng.choices(pool, weights=weights, k=1)[0]
