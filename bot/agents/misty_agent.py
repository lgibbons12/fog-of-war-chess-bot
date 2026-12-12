"""Misty's belief and growing-tree search on the course observation protocol."""
from __future__ import annotations

from collections import deque
from collections.abc import Sequence
from pathlib import Path
import math
import random
import time

import chess

from bot.agent import Agent, NoLegalMoves
from bot.misty_belief import MistyBelief
from bot.misty_clock import MistyClock, game_phase
from bot.misty_scout import load_profile
from bot.misty_search import search
from bot.safety import (apply_move, attackers_of, immediate_capture_loss, king_capture_after_move,
                        king_safety, material_score)


def move_budget(remaining: float, increment: float, ply: int, *,
                threatened: bool, cap: float, fixed: float | None = None) -> float:
    """Allocate wall time below the clock, protecting the bank on long games."""
    reserve = 3.0
    increment_share = 0.65 * increment
    bank_share = max(remaining - reserve, 0.0) / 55.0
    budget = increment_share + bank_share if fixed is None else fixed
    if fixed is None and ply < 8 and not threatened:
        cap *= 0.45
    headroom = remaining - 0.06 if remaining > reserve else remaining * 0.25
    return max(0.0, min(cap, budget, headroom))


class MistyAgent(Agent):
    """Build worlds from queued views, then solve a shared information-set tree."""

    def __init__(self, side: chess.Color, base: float, increment: float, seed: int | None,
                 strict: bool = False, *, use_profile: bool = True, max_seconds: float = 2.4,
                 fixed_seconds: float | None = None, search_worlds: int = 8,
                 belief_worlds: int = 256, opponent_move_limit: int = 8,
                 move_temperature: float = 1.0,
                 max_expansions: int = 240, coverage_priority: bool = False,
                 depth_priority: bool = False, clock_target: float | None = None,
                 scout_path: Path | None = None,
                 opponent_team: str | None = None, opponent_version: str | None = None):
        super().__init__(side, base, increment, seed, strict)
        self.belief = MistyBelief(side, random.Random(self.rng.getrandbits(64)),
                                 coverage=coverage_priority, max_boards=belief_worlds,
                                 opponent_move_limit=opponent_move_limit,
                                 move_temperature=move_temperature)
        self.search_rng = random.Random(self.rng.getrandbits(64))
        self.profile = load_profile(scout_path, opponent_team, opponent_version) if use_profile else None
        self.max_seconds = max_seconds
        self.fixed_seconds = fixed_seconds
        self.search_worlds = search_worlds
        self.max_expansions = max_expansions
        self.coverage_priority = coverage_priority
        self.depth_priority = depth_priority
        self.clock = None if clock_target is None else MistyClock(base, increment, clock_target)
        self.pending_views: deque[tuple[str, chess.Move | None]] = deque()
        self.last_decision: dict | None = None

    def observe(self, obs: str) -> None:
        """Keep observation handling cheap until the referee sends the clock."""
        super().observe(obs)
        previous_was_ours = self.ply > 0 and ((self.ply - 1) % 2 == 0) == self.side
        self.pending_views.append((obs, self.last_move if previous_was_ours else None))

    def _weighted_world_sample(self, boards: Sequence[FowBoard]) -> tuple[list[FowBoard], list[float]]:
        """Sample search worlds without replacement, preserving belief probabilities."""
        if len(boards) <= self.search_worlds:
            weights = list(self.belief.weights)
            total = sum(weights)
            normalized = [weight / total for weight in weights] if total else []
            return list(boards), normalized

        weights = list(self.belief.weights)
        remaining_boards = list(boards)
        remaining_weights = list(weights)
        selected_boards = []
        selected_weights = []
        for _ in range(min(self.search_worlds, len(remaining_boards))):
            total = sum(remaining_weights)
            threshold = self.search_rng.random() * total
            cumulative = 0.0
            index = len(remaining_weights) - 1
            for candidate, weight in enumerate(remaining_weights):
                cumulative += weight
                if threshold < cumulative:
                    index = candidate
                    break
            selected_boards.append(remaining_boards.pop(index))
            selected_weights.append(remaining_weights.pop(index))
        total = sum(selected_weights)
        selected_weights = [weight / total for weight in selected_weights] if total else []
        return selected_boards, selected_weights

    def _update_belief(self, deadline: float) -> bool:
        """Process views in order and keep unfinished clock-limited updates queued."""
        timed_out = False
        if self.clock is None:
            for obs, own_move in self.pending_views:
                if self.coverage_priority or not self.belief.depleted:
                    self.belief.update(obs, own_move, deadline=deadline)
                    timed_out |= self.belief.last_deadline_hit
            self.pending_views.clear()
            return timed_out

        while self.pending_views and (self.coverage_priority or not self.belief.depleted):
            if time.perf_counter() + 0.004 >= deadline:
                timed_out = True
                break
            obs, own_move = self.pending_views[0]
            self.belief.update(obs, own_move, deadline=deadline, defer_empty_timeout=True)
            timed_out |= self.belief.last_deadline_hit
            if self.belief.last_deferred:
                break
            self.pending_views.popleft()
        if self.belief.depleted:
            self.pending_views.clear()
        return timed_out

    def _risk_aware_roots(self, roots: list[chess.Move], boards, sample, sample_weights,
                          view: str, deadline: float) -> tuple[list[chess.Move], float, int]:
        """Prefer roots that avoid immediate king capture and known material drops."""
        if not boards or time.perf_counter() + 0.005 >= deadline:
            return roots, 0, 0

        started = time.perf_counter()
        weights = self.belief.weights
        king_risks = {move: 0.0 for move in roots}
        possible_king_risks = [
            move for move in roots
            if king_safety(apply_move(view, move, self.side), self.side).exposed
        ]
        for board, weight in zip(boards, weights):
            if time.perf_counter() - started >= 0.02:
                return roots, 0, 0
            for move in possible_king_risks:
                if king_capture_after_move(board, move, self.side):
                    king_risks[move] += weight

        minimum_king_risk = min(king_risks.values())
        roots = [move for move in roots
                 if math.isclose(king_risks[move], minimum_king_risk, abs_tol=1e-12)]
        if not sample:
            return roots, minimum_king_risk, 0

        hanging = {}
        for move in roots:
            if time.perf_counter() + 0.002 >= deadline:
                return roots, minimum_king_risk, 0
            cells = apply_move(view, move, self.side)
            known_attackers, _ = attackers_of(cells, move.to_square, self.side)
            if not known_attackers or material_score(view, cells, move, self.side) > 0:
                continue
            losses = [immediate_capture_loss(board, move, self.side) for board in sample]
            loss_probability = sum(weight for weight, loss in zip(sample_weights, losses) if loss > 0)
            expected_loss = sum(weight * loss for weight, loss in zip(sample_weights, losses))
            if loss_probability >= 0.9 and expected_loss > 0:
                hanging[move] = expected_loss

        pruned = 0
        if hanging:
            alternatives = [move for move in roots if move not in hanging]
            if alternatives:
                pruned = len(roots) - len(alternatives)
                roots = alternatives
            else:
                least_loss = min(hanging.values())
                safer = [move for move in roots if hanging[move] == least_loss]
                pruned = len(roots) - len(safer)
                roots = safer
        return roots, minimum_king_risk, pruned

    def _select(self, remaining: float) -> chess.Move:
        """Keep a legal observation-only fallback available throughout the turn."""
        started = time.perf_counter()
        moves = self.tracker.legal_moves()
        if not moves:
            raise NoLegalMoves()
        view = self.tracker.current
        assert view is not None
        ranked = []
        for move in moves:
            cells = apply_move(view, move, self.side)
            safety = king_safety(cells, self.side)
            material = material_score(view, cells, move, self.side)
            ranked.append((safety.known_loss, bool(safety.exposed), len(safety.exposed),
                           -material, self._tie_key(move), move))
        ranked.sort()
        roots = [item[-1] for item in ranked if not item[0]] or [ranked[0][-1]]
        roots = self._filter_roots(view, moves, roots)
        king_attacked = king_safety(list(view), self.side).known_loss
        phase = game_phase(view, self.side, self.ply)
        clock_priority = "fixed" if self.fixed_seconds is not None else "legacy"
        belief_fraction = 0.65 if self.coverage_priority else 0.35
        if self.clock is None:
            threatened = king_attacked or len(roots) < len(moves)
            budget = self._budget(remaining, threatened, phase)
        else:
            tactical = king_attacked or len(roots) <= 0.65 * len(moves) or ranked[0][3] <= -30
            previous = self.last_decision or {}
            uncertain = (len(self.pending_views) > 2 or previous.get("belief_worlds", 0) >= 64
                         or previous.get("belief_timed_out", False))
            plan = self.clock.allocate(remaining, phase, self.ply, tactical=tactical, uncertain=uncertain,
                                       forced=len(roots) == 1, depleted=self.belief.depleted)
            budget = plan.seconds
            belief_fraction = plan.belief_fraction
            clock_priority = plan.priority
        deadline = started + budget
        belief_budget = min(0.45, belief_fraction * budget)
        belief_started = time.perf_counter()
        belief_timed_out = self._update_belief(started + belief_budget)
        belief_seconds = time.perf_counter() - belief_started

        belief_fresh = not self.pending_views
        boards = self.belief.boards if belief_fresh else ()
        sample, world_weights = self._weighted_world_sample(list(boards))
        roots, king_capture_risk, visible_hangs_pruned = self._risk_aware_roots(
            roots, boards, sample, world_weights, view, deadline)
        result = None
        move = roots[0]
        search_seconds = 0.0
        if len(roots) > 1 and boards and time.perf_counter() < deadline:
            search_started = time.perf_counter()
            result = self._run_search(sample, roots, deadline, world_weights=world_weights)
            move = self._final_move(result, roots)
            search_seconds = time.perf_counter() - search_started
        move = self._override_move(move, result, roots, boards)

        self.last_decision = {
            "move": move,
            "legal_moves": len(moves),
            "search_roots": len(roots),
            "remaining": remaining,
            "budget_seconds": budget,
            "clock_phase": phase,
            "clock_priority": clock_priority,
            "clock_credit_seconds": self.clock.credit if self.clock else None,
            "belief_budget_seconds": belief_budget,
            "belief_worlds": len(boards),
            "belief_fresh": belief_fresh,
            "belief_backlog": len(self.pending_views),
            "belief_timed_out": belief_timed_out,
            "belief_truncated": self.belief.truncated,
            "belief_depleted": self.belief.depleted,
            "belief_recoveries": self.belief.reserve_recoveries,
            "belief_seconds": belief_seconds,
            "king_capture_risk_probability": king_capture_risk,
            "visible_hangs_pruned": visible_hangs_pruned,
            "search_worlds": result.worlds if result else 0,
            "search_expansions": result.expansions if result else 0,
            "search_depth": result.max_depth if result else 0,
            "search_nodes": result.nodes if result else 0,
            "search_iterations": result.iterations if result else 0,
            "search_root_replies": result.root_replies if result else 0,
            "search_root_continuations": result.root_continuations if result else 0,
            "search_root_counter_replies": result.root_counter_replies if result else 0,
            "search_timed_out": result.timed_out if result else False,
            "search_expansion_cap": result.expansions >= self.max_expansions if result else False,
            "search_seconds": search_seconds,
            "scout_profile": self.profile.source if self.profile else None,
            "scout_infosets": result.profile_infosets if result else 0,
            "decision_seconds": time.perf_counter() - started,
        }
        self.last_decision.update(self._extra_record())
        return move

    # Hooks for the experimental hybrid (bot/agents/hybrid_misty_agent.py). The
    # defaults keep MistyAgent's behavior and RNG calls exactly unchanged.
    def _filter_roots(self, view: str, moves: list[chess.Move],
                      roots: list[chess.Move]) -> list[chess.Move]:
        """Return the non-empty, ordered subset of ``roots`` to search (default: all)."""
        return roots

    def _run_search(self, boards, roots: list[chess.Move], deadline: float, *,
                    world_weights: Sequence[float] | None = None):
        """Search the sampled boards (default: Misty's PCFR+ search, unchanged)."""
        return search(boards, roots, self.side, self.search_rng, deadline=deadline,
                      max_expansions=self.max_expansions,
                      opponent_profile=self.profile.weights if self.profile else None,
                      world_weights=world_weights, depth_priority=self.depth_priority)

    def _final_move(self, result, roots: list[chess.Move]) -> chess.Move:
        """Pick the move from a completed search (default: the search's choice)."""
        return result.move

    def _override_move(self, move: chess.Move, result, roots: list[chess.Move], boards) -> chess.Move:
        """Last chance to replace the chosen move (default: keep it). ``result`` may be None."""
        return move

    def _extra_record(self) -> dict:
        """Extra decision-record fields (default: none)."""
        return {}

    def _tie_key(self, move: chess.Move):
        """Last sort key before the move itself when ranking roots (default: UCI text)."""
        return move.uci()

    def _budget(self, remaining: float, threatened: bool, phase) -> float:
        """Seconds for this move when no MistyClock is set (default: ``move_budget``)."""
        return move_budget(remaining, self.increment, self.ply, threatened=threatened,
                           cap=self.max_seconds, fixed=self.fixed_seconds)
