"""Learned placement weights for the particle tracker's full rebuild (experimental, off by default).

When every particle is ruled out and stepping back fails, ``ParticleTracker._regenerate``
rebuilds boards by placing each enemy-piece hypothesis on a square of its support. The
default draw is uniform. ``RebuildPrior`` instead draws (square, type) for each hypothesis
in proportion to how often, in public arena games, a piece of that starting type stood
on that square with that type at that stage of the game while hidden from its opponent.

The table (``bot/data/rebuild_prior.json``) holds raw counts
``counts[bucket][origin][type][square]``: bucket = ply bucket (``edges`` are the upper
bounds, the last bucket is open), origin and type index ``PNBRQK``, square mirrored so
the counted piece's owner is White. It was fit on the oldest 80% of public games only.

Invariants:
- Only the support and types the possibility tracker allows are ever drawn, so the
  rebuild stays sound; the referee filter in ``_regenerate`` is unchanged.
- Every allowed hidden option keeps at least ``eps / options`` of the hypothesis's mass.
- All randomness comes from the tracker's ``rng``; iteration orders are fixed.
"""
from __future__ import annotations

import bisect
import json
from pathlib import Path

import chess

TYPES = "PNBRQK"
ALL_TYPES = frozenset(TYPES)
SYMBOL_TYPES = {"P": chess.PAWN, "N": chess.KNIGHT, "B": chess.BISHOP,
                "R": chess.ROOK, "Q": chess.QUEEN, "K": chess.KING}
DEFAULT_TABLE = Path(__file__).with_name("data") / "rebuild_prior.json"


def _origins(types: frozenset[str]) -> list[int]:
    """Starting types a hypothesis with ``types`` can have come from.

    All six after a tracker reset; a pawn if a pawn is still possible (promotions only
    widen a pawn's types); otherwise exactly the listed types.
    """
    if types == ALL_TYPES:
        return list(range(6))
    if "P" in types:
        return [0]
    return sorted(TYPES.index(t) for t in types)


class RebuildPrior:
    """Placement weights for rebuilds; ``draw`` replaces ``ParticleTracker._draw``."""

    def __init__(self, path: Path | str = DEFAULT_TABLE, eps: float = 0.05,
                 visible_weight: float = 1.0, smooth: float = 0.5):
        data = json.loads(Path(path).read_text())
        self.edges: list[int] = list(data["edges"])
        self.eps = eps
        self.visible_weight = visible_weight
        # p[bucket][origin][type][square]: per-piece distribution over (type, square).
        self.p: list[list[list[list[float]]]] = []
        for bucket in data["counts"]:
            per_bucket = []
            for origin in bucket:
                total = sum(sum(row) for row in origin) + smooth * 64 * 6
                per_bucket.append([[(x + smooth) / total for x in row] for row in origin])
            self.p.append(per_bucket)

    def bucket(self, ply: int) -> int:
        """Index of the ply bucket for ``ply``."""
        return bisect.bisect_right(self.edges, ply)

    def tables(self, hyps, visible_enemy: dict[int, str], enemy: chess.Color, ply: int) -> list:
        """Per hypothesis: (options [(square, type)], cumulative weights). Built once per rebuild."""
        probs = self.p[self.bucket(ply)]
        out = []
        for h in hyps:
            options: list[tuple[int, str]] = []
            weights: list[float | None] = []
            types = sorted(h.types)
            origins = _origins(h.types)
            for square in chess.scan_forward(h.squares):
                if square in visible_enemy:
                    kind = visible_enemy[square].upper()
                    if kind in h.types:
                        options.append((square, kind))
                        weights.append(None)
                    continue
                rel = square if enemy == chess.WHITE else chess.square_mirror(square)
                for t in types:
                    ti = TYPES.index(t)
                    options.append((square, t))
                    weights.append(sum(probs[o][ti][rel] for o in origins))
            hidden = [w for w in weights if w is not None]
            mass = sum(hidden) or 1.0
            n_hidden = len(hidden) or 1
            n_visible = max(1, len(weights) - len(hidden))
            cum: list[float] = []
            acc = 0.0
            for w in weights:
                acc += (self.visible_weight / n_visible if w is None
                        else (1.0 - self.eps) * w / mass + self.eps / n_hidden)
                cum.append(acc)
            out.append((options, cum))
        return out

    def draw(self, rng, base, tables, visible_enemy: dict[int, str], enemy: chess.Color):
        """One weighted assignment of hypotheses to (square, type), or None if it fails.

        Same acceptance rules as ``ParticleTracker._draw``: squares distinct, exactly one
        enemy king, every visible enemy piece covered.
        """
        board = base.copy(stack=False)
        taken: set[int] = set()
        kings = 0
        for options, cum in tables:
            if not options:
                return None
            pick = None
            for _ in range(8):
                i = min(bisect.bisect_left(cum, rng.random() * cum[-1]), len(options) - 1)
                if options[i][0] not in taken:
                    pick = options[i]
                    break
            if pick is None:
                free = [(o, cum[j] - (cum[j - 1] if j else 0.0))
                        for j, o in enumerate(options) if o[0] not in taken]
                if not free:
                    return None
                r = rng.random() * sum(w for _, w in free)
                pick = free[-1][0]
                for o, w in free:
                    r -= w
                    if r <= 0:
                        pick = o
                        break
            square, kind = pick
            taken.add(square)
            kings += kind == "K"
            board.set_piece_at(square, chess.Piece(SYMBOL_TYPES[kind], enemy))
        if kings != 1 or not set(visible_enemy) <= taken:
            return None
        return board
