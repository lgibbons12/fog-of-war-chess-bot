"""Particle agents (Step 3 Part B): safety_v2's ordering with a particle-estimated loss probability.

The possibility layer still decides king safety: a known loss always sorts
last (ADR 0008). Among the rest, ``p_loss`` (the weighted fraction of
particles in which the move leaves our king capturable) enters either as a
tie-break after material (``particle_v2``) or as an expected-value penalty
``material - lam * p_loss`` (``particle_ev<lam>``), in material units of
10 x piece value.

Step 4b Part B adds an optional move-choice prior (``bot/move_prior.py``): the
material term becomes ``material + beta * s(m)``, where ``s(m)`` is the
prior's log-scale score of our candidate move. ``beta = 0`` or ``prior=None``
plays exactly as v1.
"""
from __future__ import annotations

import random
import sys
import math
import time
import traceback

import chess

from bot import diag as diag_module
from bot.agent import NoLegalMoves
from bot.agents.safety_agent import MATERIAL_FIRST, SafetyAgent, material_score
from bot.move_prior import PRIORS
from bot.particles import MODELS, ParticleTracker
from bot.safety import apply_move, king_safety

# Below this many seconds on our clock, particles are switched off for the rest
# of the game and moves are ranked exactly as safety_v2 ranks them (ADR 0017).
TIME_GUARD_SECONDS = 20.0

# Default tracker configuration: ADR 0016, with n from the Part B timing run (ADR 0018).
DEFAULT_N = 64
DEFAULT_RECOVERY = "reexpand"


class ParticleAgent(SafetyAgent):
    """Safety agent whose ranking adds a particle-estimated ``p_loss``.

    ``lam=None`` gives ``particle_v2``: key ``(known_loss, -material, p_loss,
    exposure, rng)``. Otherwise the key is ``(known_loss, -(material - lam *
    p_loss), exposure, rng)``.

    Invariants:
    - exactly one ``self.rng.random()`` call per legal move, in tracker order
      (the particle tracker has its own ``random.Random``, seeded from
      ``self.rng`` once at construction);
    - when particles are unavailable (depleted, or switched off), ``p_loss`` is
      ``float(exposure_count > 0)`` for that decision ("unavailable" mode);
    - once the time guard fires, or (outside strict mode) the particle code
      raises, particles stay off and the key is safety_v2's ("time_guard" /
      "error" mode). In strict mode particle exceptions propagate.

    With a ``prior`` (a ``PRIORS`` name, Step 4b), ``material`` in every key
    except ``particle_v2``'s becomes ``material + beta * s(m)``. The prior sees
    every observation and draws no randomness, so the RNG invariant holds. If
    it raises (outside strict mode), ``s(m) = 0`` for the rest of the game and
    the decision record says ``prior_off``; in strict mode it propagates.

    ``last_scores`` holds ``(move, report, p_loss)`` for every legal move of
    the last decision (for tests; not part of the decision record).
    """

    def __init__(self, side: chess.Color, base: float, increment: float, seed: int | None,
                 strict: bool = False, *, lam: float | None = None, n: int = DEFAULT_N,
                 model: str = "uniform", recovery: str = DEFAULT_RECOVERY,
                 prior: str | None = None, beta: float = 0.0, diag: bool = False):
        super().__init__(side, base, increment, seed, strict, key=MATERIAL_FIRST, tracked=True)
        if prior is not None and lam is None:
            raise ValueError("a move prior needs lam (the particle_ev key)")
        self.lam = lam
        self.beta = beta
        self.prior_name = prior
        self.prior = None if prior is None else PRIORS[prior](side)
        self.prior_off = False
        self.prior_seconds = 0.0             # prior observe + scores time since the last decision
        self.particles: ParticleTracker | None = ParticleTracker(
            side, n, MODELS[model](), random.Random(self.rng.getrandbits(64)), strict=strict,
            recovery=recovery)
        self.off_reason: str | None = None   # "time_guard" or "error" once particles are off
        self.particle_seconds = 0.0          # particle update time since the last decision
        self.last_scores: list[tuple[chess.Move, object, float]] = []
        self.diag = diag                     # stderr diagnostics (bot/diag.py), read-only
        self.probe = diag_module.ObservationProbe(side) if diag else None
        if diag:
            diag_module.emit("DIAGV", [f"v={diag_module.VERSION}", f"side={'w' if side else 'b'}"])

    def observe(self, obs: str) -> None:
        super().observe(obs)
        if self.prior is not None:
            started = time.perf_counter()
            try:
                self.prior.observe(obs)
            except Exception:
                self._switch_prior_off()
            self.prior_seconds += time.perf_counter() - started
        if self.particles is None:
            return
        if self.probe is not None:
            self.probe.before(self.particles, obs, self.ply)
        try:
            self.particles.on_observation(obs, self.ply, self.last_move, self.possibility,
                                          self.tracker.rights)
            if self.probe is not None:
                self.probe.after(self.particles, obs, self.ply)
            self.particle_seconds += self.particles.last_update_seconds
        except Exception:
            self._switch_off("error")

    def _switch_off(self, reason: str) -> None:
        """Stop using particles for the rest of the game (re-raises in strict mode on errors)."""
        if reason == "error":
            if self.strict:
                raise
            traceback.print_exc(file=sys.stderr)
        print(f"particles off at ply {self.ply}: {reason}", file=sys.stderr, flush=True)
        self.particles = None
        self.off_reason = reason

    def _switch_prior_off(self) -> None:
        """Score every move 0 for the rest of the game (re-raises in strict mode). Call inside ``except``."""
        if self.strict:
            raise
        traceback.print_exc(file=sys.stderr)
        print(f"move prior off at ply {self.ply}", file=sys.stderr, flush=True)
        self.prior = None
        self.prior_off = True

    def _prior_scores(self, moves: list[chess.Move]) -> list[float]:
        """One finite prior score per move, in order; zeros when there is no prior or it is off."""
        if self.prior is None:
            return [0.0] * len(moves)
        started = time.perf_counter()
        try:
            scores = [float(s) for s in self.prior.scores(self.tracker.rights, moves)]
            if len(scores) != len(moves) or not all(math.isfinite(s) for s in scores):
                raise ValueError(f"prior returned {len(scores)} scores for {len(moves)} moves "
                                 "or a non-finite score")
        except Exception:
            self._switch_prior_off()
            scores = [0.0] * len(moves)
        self.prior_seconds += time.perf_counter() - started
        return scores

    def _select(self, remaining: float) -> chess.Move:
        started = time.perf_counter()
        obs = self.tracker.current
        moves = self.tracker.legal_moves()
        if not moves:
            raise NoLegalMoves()
        if self.particles is not None and remaining < TIME_GUARD_SECONDS:
            self._switch_off("time_guard")
        mode = self.off_reason or ("particles" if self.particles.available else "unavailable")
        prior_scores = self._prior_scores(moves)
        scored = []
        for move in moves:
            cells = apply_move(obs, move, self.side)
            report = king_safety(cells, self.side, self.possibility)
            material = material_score(obs, cells, move, self.side)
            p_loss = None
            if mode == "particles":
                try:
                    p_loss = self.particles.loss_probability(move)
                except Exception:
                    self._switch_off("error")
                    mode = "error"
            if p_loss is None:
                p_loss = float(bool(report.exposed))
            scored.append([move, report, material, p_loss])
        if mode == "error":  # an error mid-loop: rank everything as safety_v2 does
            for item in scored:
                item[3] = float(bool(item[1].exposed))
        keyed = []
        for (move, report, material, p_loss), s in zip(scored, prior_scores):
            exposure = len(report.exposed)
            if self.prior_name is not None:
                material = material + self.beta * s
            if mode in ("time_guard", "error"):
                key = (report.known_loss, -material, exposure)
            elif self.lam is None:
                key = (report.known_loss, -material, p_loss, exposure)
            else:
                key = (report.known_loss, -(material - self.lam * p_loss), exposure)
            keyed.append((key + (self.rng.random(),), move, report, p_loss, s))
        _, move, report, p_loss, prior_score = min(keyed, key=lambda item: item[0])
        self.last_scores = [(m, r, p) for _, m, r, p, _ in keyed]
        safe_exposures = [len(r.exposed) for _, _, r, _, _ in keyed if not r.known_loss]
        stats = self.particles.stats() if self.particles is not None else None
        self.last_decision = {
            "move": move,
            "report": report,
            "legal_moves": len(moves),
            "non_losing_moves": len(safe_exposures),
            "min_exposure": min(len(r.exposed) for _, _, r, _, _ in keyed),
            "min_safe_exposure": min(safe_exposures, default=None),
            "exposed_types": self._exposed_types(report),
            "tracker": self._tracker_stats(obs),
            "update_seconds": self.update_seconds,
            "particle_mode": mode,
            "p_loss": p_loss,
            "min_p_loss": min(p for _, _, _, p, _ in keyed),
            "min_safe_p_loss": min((p for _, _, r, p, _ in keyed if not r.known_loss), default=None),
            "particles": None if stats is None else {
                key: stats[key] for key in ("distinct", "ess", "depletions", "regenerations",
                                            "regeneration_failures", "reexpansions", "resamples")},
            "particle_update_seconds": self.particle_seconds,
            "decision_seconds": time.perf_counter() - started,
        }
        if self.prior_name is not None:
            self.last_decision.update({
                "prior": self.prior_name,
                "beta": self.beta,
                "prior_score": prior_score,
                "prior_off": self.prior_off,
                "prior_seconds": self.prior_seconds,
            })
        if self.diag:
            self._print_diag(remaining, keyed, scored)
        self.update_seconds = []
        self.particle_seconds = 0.0
        self.prior_seconds = 0.0
        return move

    def _print_diag(self, remaining: float, keyed: list, scored: list) -> None:
        """Write the ``DIAG`` (and, for risky moves, ``RISK``) lines; see ``bot/diag.py``. Never raises."""
        try:
            fields, risk = diag_module.decision_fields(self.ply, remaining, self.last_decision,
                                                self.particles, keyed, scored)
            diag_module.emit("DIAG", fields)
            if risk is not None:
                diag_module.emit("RISK", risk)
        except Exception:
            pass
