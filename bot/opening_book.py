"""Opening book: a few short, solid, central setups mined from strong arena games (Dec 7).

Lines come from the public arena replays (``arena-replays.zip``, 10,105 games): the most
played quiet first-6-move setups of teams scoring >= 0.58 overall, ranked by their score,
early-loss rate (lost within 50 plies) and how many squares the side sees after them.
See ADR 0037 and ``/mnt/project-files/opening-book/README.md`` for the numbers.

Each line is a fixed sequence of our own moves, played in order whatever the opponent does
(we can't see their moves). The agent asks ``OpeningBook.next_move`` each turn; the book
only proposes line moves that are legal now, in line order. The *agent* decides whether it is safe
(``HybridMistyAgent._book_filter``). Once a line move is not played, the book is closed
for the rest of the game.

Invariants: no randomness except one draw from the passed-in ``random.Random`` to pick a
line at construction; pure standard library + ``chess``.
"""
from __future__ import annotations

import random

import chess

# (weight, moves). Weights reflect top-team frequency and score; see README.
WHITE_LINES: tuple[tuple[float, tuple[str, ...]], ...] = (
    # London with Bd3 + Nf3 (top teams 0.81-0.85, 0 early losses).
    (1.0, ("d2d4", "c1f4", "e2e3", "f1d3", "g1f3", "b1d2", "c2c3", "e1g1")),
    # London with Nd2 + c3 first (top teams 0.94 over 17 games, 0 early losses).
    (1.0, ("d2d4", "c1f4", "e2e3", "f1d3", "b1d2", "c2c3", "g1f3", "e1g1")),
    # Big centre: d4 + e4, Nc3, Nf3, Bd3, castle (top 0.60-0.78, all-team 0.73).
    (1.0, ("d2d4", "b1c3", "e2e4", "g1f3", "f1d3", "e1g1", "h2h3")),
)
BLACK_LINES: tuple[tuple[float, tuple[str, ...]], ...] = (
    # Slav / Schlechter: c6 + d5, fianchetto, castle (top 0.78 over 58 games, 0 early).
    (1.0, ("c7c6", "d7d5", "g7g6", "g8f6", "f8g7", "e8g8", "a7a5", "b8d7")),
    # Same setup, Nf6 before g6 (top 0.64 over 59 games, 0 early).
    (0.5, ("c7c6", "d7d5", "g8f6", "g7g6", "f8g7", "e8g8", "a7a5", "b8d7")),
    # d5 + e6 + Nf6 + Bd6, castle (top 0.61-0.71, e6 shuts the c4-f7 diagonal).
    (0.5, ("d7d5", "g8f6", "e7e6", "f8d6", "e8g8", "b7b6", "c8b7")),
)


class OpeningBook:
    """One chosen line for one side; proposes its next move until closed."""

    def __init__(self, side: chess.Color, rng: random.Random,
                 lines: tuple[tuple[float, tuple[str, ...]], ...] | None = None) -> None:
        pool = lines if lines is not None else (WHITE_LINES if side else BLACK_LINES)
        weights = [w for w, _ in pool]
        self.line = [chess.Move.from_uci(u) for u in rng.choices([m for _, m in pool], weights=weights)[0]]
        self.open = True
        self.exit_reason: str | None = None
        self.played = 0

    def candidates(self, legal: list[chess.Move]) -> list[chess.Move]:
        """Line moves not yet played that are legal now, in line order (a later one may be
        played first when an earlier one is unsafe: the setup is a set with a preferred
        order). Closes the book when the line is done or no line move is legal."""
        if not self.open:
            return []
        if not self.line:
            self.close("end")
            return []
        found = [m for m in self.line if m in legal]
        if not found:
            self.close("illegal")
        return found

    def played_move(self, move: chess.Move) -> None:
        """Record our actual move: drop it from the line, or close the book on any other move."""
        if not self.open:
            return
        if move in self.line:
            self.line.remove(move)
            self.played += 1
        else:
            self.close("left")

    def close(self, reason: str) -> None:
        if self.open:
            self.open = False
            self.exit_reason = reason
