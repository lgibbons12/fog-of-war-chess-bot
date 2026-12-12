"""Experimental: a particle tracker that can rewind past its newest snapshot (Dec 7 replay study).

On collapse, ``ParticleTracker`` with ``recovery="reexpand"`` replays from the
full set saved at the last resampling only. ``RewindTracker`` keeps the last
``k`` such snapshots and, if replaying from the newest one also collapses,
tries older ones (newest first) within ``budget`` seconds, before falling back
to the usual rebuild from the possibility tracker's supports.

Invariants: same as ``ParticleTracker``; the extra replays draw randomness only
through ``_systematic`` (the tracker's own ``rng``); the time check runs before
each replayed ply, so one ply's expansion can overrun ``budget``.
"""
from __future__ import annotations

import time

from bot.particles import Particle, ParticleTracker


class RewindTracker(ParticleTracker):
    """ParticleTracker that replays from up to ``k`` past snapshots before rebuilding."""

    def __init__(self, *args, k: int = 10, budget: float = 1.0, **kwargs):
        super().__init__(*args, **kwargs)
        if self.recovery != "reexpand":
            raise ValueError("RewindTracker needs recovery='reexpand'")
        self.k = k
        self.budget = budget
        self._segments: list[tuple[list[Particle], str, list]] = []
        self.rewinds = 0

    def _resample(self, obs: str) -> None:
        before = self.resamples
        super()._resample(obs)
        if self.resamples != before and self._checkpoint is not None:
            self._segments.append((self._checkpoint[0], self._checkpoint[1], self._history))
            self._segments = self._segments[-self.k:]

    def _reexpand(self) -> bool:
        """Replay from the newest snapshot, then older ones while time remains. True iff boards survive."""
        if not self._segments:
            self.reexpansion_failures += 1
            return False
        cap = self.REEXPAND_FACTOR * self.n
        started = time.perf_counter()
        for depth in range(1, len(self._segments) + 1):
            if depth > 1 and time.perf_counter() - started > self.budget:
                break
            saved, prev_obs, _ = self._segments[-depth]
            history = [step for segment in self._segments[-depth:] for step in segment[2]]
            self._particles = [Particle(p.board.copy(stack=False), p.weight) for p in saved]
            survived = True
            for obs, ply, move in history:
                if depth > 1 and time.perf_counter() - started > self.budget:
                    survived = False
                    break
                self._advance(obs, ply, move, prev_obs)
                if not self._particles:
                    survived = False
                    break
                if len(self._particles) > cap:
                    self._particles = self._systematic(self._particles, cap)
                prev_obs = obs
            if survived:
                self.reexpansions += 1
                self.rewinds += depth > 1
                return True
        self._particles = []
        self.reexpansion_failures += 1
        return False
