"""Experimental (Dec 7): reach limits and a joint move budget for the enemy pieces.

``ReachPossibilityTracker`` is a ``PossibilityTracker`` whose supports are
exactly the same (it only adds bookkeeping). For every hypothesis and every
*window* (a past enemy-turn start ``A``) it keeps layered bitboards

    L[A][k] = squares this piece can be on now having made at most k moves since A

built with the same one-move expansion as the base tracker (same blockers,
pawn pushes, slides, castling, captures) and intersected with the support
after every filter. So ``dist_A(i, sq) = min k with sq in L[A][k]`` is a
lower bound on how many moves piece ``i`` really made since ``A`` to stand on
``sq`` (``K + 1`` when it needs more than ``K``).

Joint move budget (the new information): the enemy makes exactly one move per
turn (castling moves the rook for free here), so for every window

    sum over pieces of dist_A(i, sq_i) <= enemy turns since A        (*)

is sound: the true board always satisfies it. Visible pieces that moved use up
budget, which forces the hidden pieces to have moved less. ``budget_view``
exports what a board drawer needs; ``tight_squares`` gives per-piece squares
after (*) with every other piece at its cheapest square (for the guard).

Windows: one opened at the start of each of the last ``window_count`` enemy
turns, plus one at the first observation (whole game). ``K`` caps the levels.

Invariants: supports, ``hyps`` order and every public query of the base
tracker are unchanged; nothing here reads anything but observations and our
own moves; no randomness.
"""
from __future__ import annotations

import chess

from bot.possibility import EnemyPiece, PossibilityTracker, _bits

K_LEVELS = 8


class ReachPossibilityTracker(PossibilityTracker):
    """PossibilityTracker plus per-window move-distance layers per hypothesis."""

    def __init__(self, side: chess.Color, strict: bool = True, pieces: list[EnemyPiece] | None = None,
                 window_count: int = 8, levels: int = K_LEVELS):
        super().__init__(side, strict=strict, pieces=pieces)
        self.window_count = window_count
        self.levels = levels
        self.windows: list[int] = []          # window ids (enemy-turn index at open), oldest first
        self.turns: dict[int, int] = {}       # window id -> enemy turns since it opened
        self.enemy_turns = 0
        self._cache: dict = {}
        self._opened = False

    # ----- layer helpers ---------------------------------------------------------------

    def _open_window(self, wid: int) -> None:
        for h in self.hyps:
            layers = getattr(h, "layers", None)
            if layers is None:
                h.layers = layers = {}
            layers[wid] = [h.squares]
        self.windows.append(wid)
        self.turns[wid] = 0
        # Keep the whole-game window (the first one) plus the newest window_count.
        if len(self.windows) > self.window_count + 1:
            drop = self.windows.pop(1)
            del self.turns[drop]
            for h in self.hyps:
                h.layers.pop(drop, None)

    def _reach_one(self, square: int, types: frozenset[str], blockers: int) -> int:
        """Quiet one-move reach from ``square`` for any of ``types`` (as ``_expand_quiet``)."""
        key = (square, types)
        hit = self._cache.get(key)
        if hit is not None:
            return hit
        reach = 0
        for kind in types:
            if kind == "N":
                reach |= chess.BB_KNIGHT_ATTACKS[square] & ~blockers
            elif kind == "K":
                reach |= chess.BB_KING_ATTACKS[square] & ~blockers
            elif kind == "P":
                reach |= self._pawn_pushes(square, blockers)
            else:
                reach |= self._slide(square, kind, blockers)
        self._cache[key] = reach
        return reach

    def _step(self, bits: int, types: frozenset[str], blockers: int) -> int:
        out = 0
        for sq in _bits(bits):
            out |= self._reach_one(sq, types, blockers)
        return out

    def _ensure_layers(self) -> None:
        """Hypotheses without layers (new after a reset) get 'anywhere at 0 moves' (sound)."""
        for h in self.hyps:
            if getattr(h, "layers", None) is None:
                h.layers = {wid: [h.squares] for wid in self.windows}
            for wid in self.windows:
                if wid not in h.layers:
                    h.layers[wid] = [h.squares]

    # ----- overrides --------------------------------------------------------------------

    def on_observation(self, obs, ply, our_last_move, prev_obs) -> None:
        their_turn_done = (self.observed and not (((ply - 1) % 2 == 0) == (self.side == chess.WHITE)))
        if their_turn_done:
            self.enemy_turns += 1
            for wid in self.windows:
                self.turns[wid] += 1
        resets = self.resets
        super().on_observation(obs, ply, our_last_move, prev_obs)
        if self.resets != resets:
            # Base tracker fell back to coarse supports: forget all distances (sound).
            self.windows = []
            self.turns = {}
            for h in self.hyps:
                h.layers = {}
            self._opened = False
        if not self._opened:
            self._open_window(-1 - self.enemy_turns)   # whole-game window (never dropped)
            self._opened = True
        self._ensure_layers()
        self._clip()
        # Open a window at the start of each enemy turn (i.e. after our move's observation).
        their_turn_next = ((ply % 2 == 0) != (self.side == chess.WHITE))
        if their_turn_next:
            self._open_window(self.enemy_turns)

    def _clip(self) -> None:
        for h in self.hyps:
            for wid, layers in h.layers.items():
                h.layers[wid] = [b & h.squares for b in layers]

    def _remove_captured(self, kind: str, square: int) -> None:
        bit = chess.BB_SQUARES[square]
        candidates = [h for h in self.hyps if kind in h.types and h.squares & bit]
        merged = None
        if len(candidates) > 1:
            merged = {}
            for wid in self.windows:
                depth = max(len(getattr(h, "layers", {}).get(wid, [0])) for h in candidates)
                out = []
                for k in range(depth):
                    b = 0
                    for h in candidates:
                        lay = getattr(h, "layers", {}).get(wid, [h.squares])
                        b |= lay[min(k, len(lay) - 1)]
                    out.append(b)
                merged[wid] = out
        keep = [h for h in self.hyps if not any(h is c for c in candidates)]
        super()._remove_captured(kind, square)
        for h in self.hyps:
            if not any(h is k for k in keep):
                h.layers = {wid: list(v) for wid, v in merged.items()} if merged is not None else {}

    def _expand_quiet(self, blockers: int) -> None:
        self._cache = {}
        before = [(h.squares, h.types) for h in self.hyps]
        king_bit = chess.BB_SQUARES[self.king_start]
        castle_moves = []
        for rook_start, king_to, rook_to, between in self.castles:
            if not between & blockers:
                castle_moves.append((chess.BB_SQUARES[rook_start], chess.BB_SQUARES[king_to],
                                     chess.BB_SQUARES[rook_to]))
        super()._expand_quiet(blockers)
        for h, (_, types) in zip(self.hyps, before):
            for wid, layers in h.layers.items():
                new = [layers[0]]
                for k in range(1, min(len(layers) + 1, self.levels + 1)):
                    prev = layers[k - 1]
                    grown = (layers[k] if k < len(layers) else layers[-1]) | self._step(prev, types, blockers)
                    if "K" in types:
                        for _, king_to, _ in castle_moves:
                            if prev & king_bit:
                                grown |= king_to
                    new.append(grown)
                # Castling moves the rook without spending a turn: same level as its start.
                if "R" in types and castle_moves:
                    for rook_bit, _, rook_to in castle_moves:
                        for k in range(len(new)):
                            if new[k] & rook_bit:
                                new[k] |= rook_to
                h.layers[wid] = new

    def _expand_capture(self, target, blockers, prev_obs, our_last_move) -> None:
        before = [(h.squares, h.types) for h in self.hyps]
        super()._expand_capture(target, blockers, prev_obs, our_last_move)
        target_bit = chess.BB_SQUARES[target]
        for h, (old, types) in zip(self.hyps, before):
            added = h.squares & ~old
            if not added:
                continue
            for wid, layers in h.layers.items():
                new = [layers[0]]
                for k in range(1, min(len(layers) + 1, self.levels + 1)):
                    cur = layers[k] if k < len(layers) else layers[-1]
                    prev = layers[k - 1]
                    if added & target_bit and any(self._attacks(kind, sq, target, blockers)
                                                  for sq in _bits(prev) for kind in types):
                        cur |= target_bit
                    if added & ~target_bit and prev:   # en passant landing: coarse (sound)
                        cur |= added & ~target_bit
                    new.append(cur)
                h.layers[wid] = new

    # ----- queries ------------------------------------------------------------------------

    def distances(self, h, wid: int) -> dict[int, int]:
        """square -> lower bound on moves since window ``wid`` (levels + 1 if beyond)."""
        layers = h.layers.get(wid, [h.squares])
        out = {}
        for sq in _bits(h.squares):
            bit = chess.BB_SQUARES[sq]
            d = self.levels + 1
            for k, b in enumerate(layers):
                if b & bit:
                    d = k
                    break
            out[sq] = d
        return out

    def budget_view(self) -> list[tuple[int, list[dict[int, int]]]]:
        """[(enemy turns since window, per-hypothesis {square: min moves})] for the binding windows.

        Only windows where the cheapest assignment leaves slack below the turn count
        are useful; all are returned (callers may skip loose ones).
        """
        out = []
        for wid in self.windows:
            out.append((self.turns[wid], [self.distances(h, wid) for h in self.hyps]))
        return out

    def tight_squares(self) -> list[int]:
        """Per hypothesis: support squares allowed by (*) with every other piece at its cheapest square.

        Sound: a square removed here needs more moves than the turns left over after
        every other piece's minimum.
        """
        allowed = [h.squares for h in self.hyps]
        for turns, dists in self.budget_view():
            mins = [min(d.values()) if d else 0 for d in dists]
            total = sum(mins)
            for i, d in enumerate(dists):
                spare = turns - (total - mins[i])
                for sq, k in d.items():
                    if k > spare:
                        allowed[i] &= ~chess.BB_SQUARES[sq]
        return allowed
