"""Allocate Misty turn time from the player's clock and observable position."""
from __future__ import annotations

from dataclasses import dataclass

import chess

from bot.safety import VALUES


def game_phase(view: str, side: chess.Color, ply: int) -> str:
    """Use ply and own non-pawn material as a phase estimate under fog."""
    if ply < 12:
        return "opening"
    own_pieces = "NBRQ" if side else "nbrq"
    material = sum(VALUES[piece.lower()] for piece in view if piece in own_pieces)
    return "endgame" if ply >= 32 and material <= 13 else "middlegame"


@dataclass(frozen=True, slots=True)
class ClockPlan:
    seconds: float
    belief_fraction: float
    priority: str


class MistyClock:
    """Carry unused budget across turns while respecting the actual game clock."""

    def __init__(self, base: float, increment: float, target: float):
        self.reserve = min(3.0, 0.30 * base)
        self.increment = increment
        self.target = target
        self.credit = 0.0

    def allocate(self, remaining: float, phase: str, ply: int, *, tactical: bool,
                 uncertain: bool, forced: bool, depleted: bool) -> ClockPlan:
        """Charge the full allocation and protect time for later turns and protocol output."""
        priority = "quiet"
        belief_fraction = 0.65
        if phase == "opening":
            multiplier = 0.60 if ply < 6 else 0.90
        else:
            multiplier = 0.80 if phase == "endgame" else 1.05
        if depleted:
            # A depleted belief needs a recovery attempt. Giving it no budget
            # permanently commits the agent to the observation-only fallback.
            multiplier, belief_fraction, priority = 1.35, 0.90, "recovery"
        elif forced:
            multiplier, belief_fraction, priority = 0.55, 1.0, "forced"
        elif tactical:
            multiplier, priority = 1.65, "tactical"
            belief_fraction = 0.65 if uncertain else 0.50
        elif uncertain:
            multiplier, belief_fraction, priority = 1.25, 0.73, "belief"

        paced = 0.60 * self.increment + max(remaining - self.reserve, 0.0) / 48.0
        usable = max(remaining - 0.05, 0.0)
        available = self.target + self.credit
        seconds = min(self.target * multiplier, available, paced, usable)
        self.credit = min(1.5 * self.target, available - seconds)
        return ClockPlan(seconds, belief_fraction, priority)
