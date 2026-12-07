"""Compact, read-only diagnostic lines on stderr (arena logging, ADR-free experiment tooling).

Every function here only reads agent or tracker state and writes to stderr:
no randomness, no mutation, and every public entry point swallows its own
errors, so a bot plays identically with or without diagnostics. The arena
keeps only the last 16 KiB of a bot's stderr, so lines are short
``TAG key=value ...`` records:

- ``DIAG`` one per decision (see ``decision_fields``);
- ``RISK`` only when the chosen move has a nonzero loss risk: the top three
  candidates with their risk and material;
- ``COL`` when the particle set empties: which ply did it, how many boards
  were there, what the observation showed, how recovery went;
- ``CAP`` when the opponent captures one of our pieces: how likely the
  particles thought a capture there was just before (low = a surprise).

``scripts/parse_diag.py`` reads all of them. Usable by any agent that keeps a
``bot.particles.ParticleTracker`` (for example a Misty hybrid that refills
from one): call ``ObservationProbe.before``/``after`` around
``on_observation`` and ``emit`` for decision lines.
"""
from __future__ import annotations

import math
import sys

import chess

from referee import fow_moves

VERSION = 2
NAMES = {chess.PAWN: "P", chess.KNIGHT: "N", chess.BISHOP: "B", chess.ROOK: "R",
         chess.QUEEN: "Q", chess.KING: "K"}


def emit(tag: str, fields: list[str]) -> None:
    """Write one ``TAG k=v ...`` line to stderr. Never raises."""
    try:
        print(tag + " " + " ".join(fields), file=sys.stderr, flush=True)
    except Exception:
        pass


def particle_health(tracker) -> tuple[int, float, float]:
    """(count, top weight, entropy in bits) of a tracker's particles; (-1, -1, -1) if unavailable."""
    if tracker is None or not tracker.available or not tracker._particles:
        return -1, -1.0, -1.0
    weights = [p.weight for p in tracker._particles]
    entropy = -sum(w * math.log2(w) for w in weights if w > 0)
    return len(weights), max(weights), abs(entropy)


def capture_probability(tracker, square: int) -> float:
    """Weighted fraction of particles in which the opponent has a legal capture on ``square``.

    Read-only on the boards (``fow_moves`` does not push). -1 if unavailable.
    """
    if tracker is None or not tracker._particles:
        return -1.0
    total = 0.0
    for particle in tracker._particles:
        board = particle.board
        if any(move.to_square == square for move in fow_moves(board)):
            total += particle.weight
    return total


class ObservationProbe:
    """Watches one ``ParticleTracker.on_observation`` call and logs COL / CAP events.

    Usage: ``probe.before(tracker, obs, ply)``; ``tracker.on_observation(...)``;
    ``probe.after(tracker, obs, ply)``. Both halves never raise.
    """

    def __init__(self, side: chess.Color):
        self.side = side
        self._pre = None

    def before(self, tracker, obs: str, ply: int) -> None:
        self._pre = None
        try:
            if tracker is None:
                return
            prev = tracker.prev_obs
            theirs = ((ply - 1) % 2 == 0) != (self.side == chess.WHITE)
            lost = tracker._lost_square(prev, obs) if (prev is not None and theirs) else None
            lost_piece = prev[lost] if lost is not None else ""
            p_cap = capture_probability(tracker, lost) if lost is not None else None
            mine = str.isupper if self.side == chess.WHITE else str.islower
            new_vis = 0
            if prev is not None:
                for a, b in zip(prev, obs):
                    if b not in "?-" and not mine(b) and a != b:
                        new_vis += 1
            self._pre = {
                "count": len(tracker._particles), "dep": tracker.depletions,
                "rx": tracker.reexpansions, "rg": tracker.regenerations,
                "theirs": theirs, "lost": lost, "lost_piece": lost_piece, "p_cap": p_cap,
                "new_vis": new_vis,
            }
        except Exception:
            self._pre = None

    def after(self, tracker, obs: str, ply: int) -> None:
        try:
            pre = self._pre
            if pre is None or tracker is None:
                return
            if pre["lost"] is not None:
                emit("CAP", [f"p={ply}", f"sq={chess.square_name(pre['lost'])}",
                             f"pc={pre['lost_piece']}", f"pp={pre['p_cap']:.3f}",
                             f"pre={pre['count']}", f"raw={getattr(tracker, 'last_raw', -1)}"])
            if tracker.depletions > pre["dep"]:
                if tracker.reexpansions > pre["rx"]:
                    path = "x"      # step-back replay worked
                elif tracker.regenerations > pre["rg"]:
                    path = "g"      # full rebuild from the possibility supports
                else:
                    path = "f"      # both failed: blind until a later rebuild works
                emit("COL", [f"p={ply}", f"by={'them' if pre['theirs'] else 'us'}",
                             f"pre={pre['count']}", f"nv={pre['new_vis']}",
                             f"lost={'-' if pre['lost'] is None else chess.square_name(pre['lost'])}",
                             f"path={path}", f"surv={getattr(tracker, 'last_recovery_boards', -1)}",
                             f"post={len(tracker._particles)}"])
        except Exception:
            pass


def decision_fields(ply: int, remaining: float, decision: dict, tracker, keyed: list,
                    scored: list) -> tuple[list[str], list[str] | None]:
    """Fields of the ``DIAG`` line, plus ``RISK`` fields when the chosen move is risky.

    ``keyed`` items are ``(key, move, report, p_loss, prior_score)``; ``scored``
    items are ``[move, report, material, p_loss]`` (``ParticleAgent._select``).
    """
    d = decision
    p = d.get("particles") or {}
    n, top, ent = particle_health(tracker)
    msl = d["min_safe_p_loss"]
    material = {item[0]: item[2] for item in scored}
    ranked = sorted(keyed, key=lambda item: item[0])
    alt = ranked[1] if len(ranked) > 1 else None
    fields = [
        f"p={ply}", f"m={d['move'].uci()}", f"L={d['legal_moves']}",
        f"S={d['non_losing_moves']}", f"md={d['particle_mode'][0]}",
        f"n={p.get('distinct', n)}", f"e={p.get('ess', -1):.1f}", f"t={top:.3f}", f"H={ent:.2f}",
        f"d={p.get('depletions', -1)}", f"x={p.get('reexpansions', -1)}",
        f"g={p.get('regenerations', -1)}", f"raw={getattr(tracker, 'last_raw', -1)}",
        f"pl={d['p_loss']:.3f}", f"mp={-1 if msl is None else msl:.3f}",
        f"k={int(bool(d['report'].known_loss))}", f"ex={len(d['report'].exposed)}",
        f"ma={material[d['move']]:.0f}", f"pr={d.get('prior_score', 0.0):.2f}",
        f"a={'-' if alt is None else alt[1].uci()}", f"ap={-1 if alt is None else alt[3]:.3f}",
        f"dt={1000 * d['decision_seconds']:.0f}",
        f"pu={1000 * d['particle_update_seconds']:.0f}", f"c={remaining:.1f}",
    ]
    risk = None
    if d["p_loss"] > 0 or d["report"].known_loss:
        risk = [f"p={ply}"] + [f"{item[1].uci()}:{item[3]:.2f}:{material[item[1]]:.0f}"
                               for item in ranked[:3]]
    return fields, risk
