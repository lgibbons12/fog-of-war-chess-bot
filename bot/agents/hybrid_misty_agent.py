"""Experimental hybrid: Misty's search behind our worst-case king filter (Dec 7 overnight test).

Not a step deliverable; registered only for local experiments (see the hybrid
design plan and the Proposed ADR). Three switches on top of ``MistyAgent``:

- ``guard`` (always on here): before Misty searches, keep only the moves our
  ``PossibilityTracker`` says leave the king with no possible attacker
  (``king_safety(...).exposed`` empty), when at least one exists. Otherwise
  keep Misty's own roots. This is JJ's "conservative" filter
  (``harness/misty_guard_test.py::defend``) moved before the search, so it
  also covers Misty's no-belief fallback (which plays ``roots[0]``).
- ``prefilter``: if more than ``keep`` roots remain, always keep captures,
  king moves, and moves of a piece that a visible or possible enemy piece
  attacks; fill the rest with the ``keep`` best other roots by the β=10
  feature prior. Order follows Misty's original root order.
- ``refill``: when Misty's board list has fewer than ``refill_below`` worlds
  (including empty), top it up with up to ``refill_max`` distinct particle
  boards, so Misty never drops to its observation-only fallback while the
  particle tracker has boards.
- ``rerank``: after search, take Misty's top ``top_k`` roots by its own
  score whose one-ply mean is within ``margin`` of the best and whose score
  is within ``margin`` too; choose the one minimizing
  ``lam * p_loss - beta * prior`` (``p_loss`` from a 64-particle tracker;
  material units of 10 x piece value). Ties keep Misty's order.

Invariants: sees only observations and its clock; the extra trackers have
their own ``random.Random`` seeded once from ``self.rng`` after MistyAgent's
own draws, and draw nothing from ``self.rng`` afterwards; any exception in the
extra components (outside strict mode) switches that component off for the
rest of the game and Misty plays on.
"""
from __future__ import annotations

from collections import Counter
import random
import sys
import time
import traceback

import chess

from bot.agents.misty_agent import MistyAgent
from bot.misty_belief import _World
from bot.move_prior import FeaturePrior
from bot.particles import MODELS, ParticleTracker
from bot.possibility import PossibilityTracker
from bot.safety import apply_move, attackers_of, king_safety
from referee import position_key

# Below this many seconds the particle tracker is switched off (same as ParticleAgent).
TIME_GUARD_SECONDS = 20.0


class HybridMistyAgent(MistyAgent):
    """MistyAgent with a pre-search king filter and optional prior pre-filter or post-search rerank."""

    def __init__(self, side: chess.Color, base: float, increment: float, seed: int | None,
                 strict: bool = False, *, prefilter: bool = False, rerank: bool = False,
                 refill: bool = False, refill_below: int = 8, refill_max: int = 64,
                 keep: int = 12, top_k: int = 3, margin: float = 0.2, score_margin: float = 0.5, lam: float = 100.0,
                 beta: float = 10.0, n: int = 64, **misty_kwargs):
        super().__init__(side, base, increment, seed, strict, **misty_kwargs)
        self.prefilter = prefilter
        self.rerank = rerank
        self.refill = refill
        self.refill_below = refill_below
        self.refill_max = refill_max
        self.refills = 0
        self.keep = keep
        self.top_k = top_k
        self.margin = margin
        self.score_margin = score_margin
        self.lam = lam
        self.beta = beta
        self.possibility: PossibilityTracker | None = PossibilityTracker(side, strict=strict)
        self.prior: FeaturePrior | None = FeaturePrior(side) if (prefilter or rerank) else None
        extra_rng = random.Random(self.rng.getrandbits(64))
        self.particles: ParticleTracker | None = (
            ParticleTracker(side, n, MODELS["uniform"](), extra_rng, strict=strict, recovery="reexpand")
            if (rerank or refill) else None)
        self.stats = {"guard_applied": False, "guard_dropped": 0, "prefilter_dropped": 0,
                      "rerank_changed": False, "rerank_candidates": 0, "refilled": 0}
        self.off: list[str] = []

    # ----- component bookkeeping -------------------------------------------------------------

    def _component_failed(self, name: str) -> None:
        """Switch one extra component off for the rest of the game (re-raise in strict mode)."""
        if self.strict:
            raise
        traceback.print_exc(file=sys.stderr)
        print(f"hybrid: {name} off at ply {self.ply}", file=sys.stderr, flush=True)
        setattr(self, name, None)
        self.off.append(name)

    def observe(self, obs: str) -> None:
        super().observe(obs)
        if self.possibility is not None:
            try:
                self.possibility.on_observation(obs, self.ply, self.last_move, self.tracker.previous)
            except Exception:
                self._component_failed("possibility")
        if self.prior is not None:
            try:
                self.prior.observe(obs)
            except Exception:
                self._component_failed("prior")
        if self.particles is not None:
            try:
                self.particles.on_observation(obs, self.ply, self.last_move, self.possibility,
                                              self.tracker.rights)
            except Exception:
                self._component_failed("particles")

    def _select(self, remaining: float) -> chess.Move:
        self.stats = {"guard_applied": False, "guard_dropped": 0, "prefilter_dropped": 0,
                      "rerank_changed": False, "rerank_candidates": 0, "refilled": 0}
        if self.particles is not None and remaining < TIME_GUARD_SECONDS:
            print(f"hybrid: particles off at ply {self.ply}: time_guard", file=sys.stderr, flush=True)
            self.particles = None
            self.off.append("particles")
        return super()._select(remaining)

    # ----- hooks ------------------------------------------------------------------------------

    def _update_belief(self, deadline: float) -> bool:
        """Misty's update, then (with ``refill``) top up a thin or empty board list from particles.

        Particle boards agree with the current observation (ParticleTracker invariant), so
        after Misty has processed every queued view they are valid worlds for its search
        and for its exact tracking from here on. Repetition counts restart at 1 (a refilled
        world may misjudge a threefold draw). Highest-weight particles first, deduplicated
        by ``position_key``; no extra randomness.
        """
        timed_out = super()._update_belief(deadline)
        if not self.refill or self.particles is None or self.pending_views:
            return timed_out
        worlds = self.belief._worlds
        if len(worlds) >= self.refill_below:
            return timed_out
        try:
            seen = {position_key(w.board) for w in worlds}
            added = 0
            ranked = sorted(self.particles.particles(), key=lambda p: -p.weight)
            for particle in ranked:
                if len(worlds) >= self.refill_max:
                    break
                board = particle.board
                if board.turn != self.side:
                    continue
                key = position_key(board)
                if key in seen:
                    continue
                seen.add(key)
                worlds.append(_World(board.copy(stack=False), Counter({key: 1})))
                added += 1
            self.belief._reserve = []
            if added:
                self.refills += 1
            self.stats["refilled"] = added
        except Exception:
            self._component_failed("particles")
        return timed_out

    def _prior_scores(self, moves: list[chess.Move]) -> dict[chess.Move, float]:
        """Prior score per move; zeros when the prior is off."""
        if self.prior is None:
            return {move: 0.0 for move in moves}
        try:
            return dict(zip(moves, self.prior.scores(self.tracker.rights, moves)))
        except Exception:
            self._component_failed("prior")
            return {move: 0.0 for move in moves}

    def _filter_roots(self, view: str, moves: list[chess.Move],
                      roots: list[chess.Move]) -> list[chess.Move]:
        """Guard, then (optionally) the prior pre-filter. Never returns an empty list."""
        if self.possibility is not None:
            try:
                clean = [m for m in roots
                         if not king_safety(apply_move(view, m, self.side), self.side,
                                            self.possibility).exposed]
            except Exception:
                self._component_failed("possibility")
                clean = []
            if clean:
                self.stats["guard_applied"] = len(clean) < len(roots)
                self.stats["guard_dropped"] = len(roots) - len(clean)
                roots = clean
        if self.prefilter and len(roots) > self.keep:
            forced = [m for m in roots if self._tactical(view, m)]
            others = [m for m in roots if m not in set(forced)]
            scores = self._prior_scores(others)
            best = sorted(others, key=lambda m: (-scores[m], others.index(m)))[: self.keep]
            chosen = set(forced) | set(best)
            kept = [m for m in roots if m in chosen]
            self.stats["prefilter_dropped"] = len(roots) - len(kept)
            roots = kept
        return roots

    def _tactical(self, view: str, move: chess.Move) -> bool:
        """Captures (visible enemy or en passant), king moves, and moves of a possibly attacked piece."""
        own = str.isupper if self.side else str.islower
        target = view[move.to_square]
        if target not in "-?" and not own(target):
            return True
        piece = view[move.from_square]
        if piece.lower() == "k":
            return True
        if piece.lower() == "p" and chess.square_file(move.from_square) != chess.square_file(move.to_square):
            return True  # pawn capture onto '-': en passant
        known, possible = attackers_of(list(view), move.from_square, self.side, self.possibility)
        return bool(known or possible)

    def _final_move(self, result, roots: list[chess.Move]) -> chess.Move:
        """Rerank Misty's near-best roots by lam * p_loss - beta * prior (if enabled)."""
        if not self.rerank or not result.root_scores or len(roots) < 2:
            return result.move
        scores, means = result.root_scores, result.root_means
        order = sorted(range(len(roots)), key=lambda i: (-scores[i], -means[i], i))
        best = order[0]
        candidates = [i for i in order[: self.top_k]
                      if scores[i] >= scores[best] - self.score_margin and means[i] >= means[best] - self.margin]
        if roots[best] != result.move:
            # Misty's tie-breaking differs from ours; keep its choice as the anchor.
            anchor = roots.index(result.move)
            candidates = [anchor] + [i for i in candidates if i != anchor]
        self.stats["rerank_candidates"] = len(candidates)
        if len(candidates) < 2:
            return result.move
        moves = [roots[i] for i in candidates]
        prior = self._prior_scores(moves)
        keyed = []
        for rank, move in enumerate(moves):
            p_loss = 0.0
            if self.particles is not None:
                try:
                    p_loss = self.particles.loss_probability(move) or 0.0
                except Exception:
                    self._component_failed("particles")
            keyed.append((self.lam * p_loss - self.beta * prior[move], rank, move))
        move = min(keyed)[2]
        self.stats["rerank_changed"] = move != result.move
        return move

    def _extra_record(self) -> dict:
        record = dict(self.stats)
        record["hybrid_off"] = list(self.off)
        record["refills_total"] = self.refills
        return record
