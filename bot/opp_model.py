"""Learned opponent-position model (ADR 0058): scores a candidate full board from our belief P.

The belief P (Misty's exact list of boards consistent with every observation) treats all its boards
as equally likely. This module gives each board a log-weight ``w . phi(board)`` learned from arena
replays, where ``phi`` describes only the enemy pieces we cannot see (all boards in P agree on what we
can see) and how they relate to what we saw earlier in the game. Fit by conditional logit: at each
replayed position, the true board against boards drawn uniformly from P (scripts/opp_model/).

Invariants:
- Inputs are a candidate board, our current observation string, and a ``SquareMemory`` fed only with
  our own observation strings (no information leakage: nothing here reads true boards).
- Standard library only (the weights file is JSON); deterministic (no randomness at all).
- ``features`` returns a sparse list of (index, value) pairs with indices < ``N_FEATURES``. The layout
  is fixed by the constants below; changing it invalidates trained weights (``VERSION``).
"""
from __future__ import annotations

import json
from pathlib import Path

import chess

VERSION = 1

# Phase buckets by ply (ply = half-moves played so far).
PHASE_EDGES = (16, 50)          # phase 0: ply < 16, 1: < 50, 2: >= 50
N_PHASE = 3
# Age buckets (plies since a square was last visible to us).
AGE_EDGES = (2, 6, 14)          # bucket 0: <= 2, 1: <= 6, 2: <= 14, 3: older
N_AGE = 4
# Last-seen status of the square a hidden enemy piece stands on.
#   0: never seen; 1+age: seen holding the same enemy piece type; 5+age: seen empty;
#   9+age: seen holding another enemy piece type; 13+age: seen holding one of our pieces.
N_STATUS = 17

OFF_PST = 0                                          # phase x type x square (enemy-relative)
OFF_STATUS = OFF_PST + N_PHASE * 6 * 64              # phase x type x status
OFF_VACATED = OFF_STATUS + N_PHASE * 6 * N_STATUS    # type x age: last-seen enemy piece gone from its square
OFF_THREAT = OFF_VACATED + 6 * N_AGE                 # phase x threat feature
N_THREAT = 10
OFF_DEV = OFF_THREAT + N_PHASE * N_THREAT            # phase x development feature
N_DEV = 6
N_FEATURES = OFF_DEV + N_PHASE * N_DEV

PIECE_VALUE = {chess.PAWN: 1, chess.KNIGHT: 3, chess.BISHOP: 3, chess.ROOK: 5, chess.QUEEN: 9, chess.KING: 0}


def phase_of(ply: int) -> int:
    """Phase bucket of a ply index."""
    return 0 if ply < PHASE_EDGES[0] else (1 if ply < PHASE_EDGES[1] else 2)


def age_of(age: int) -> int:
    """Age bucket of a number of plies."""
    for i, edge in enumerate(AGE_EDGES):
        if age <= edge:
            return i
    return N_AGE - 1


class SquareMemory:
    """What each square last looked like to us, and when.

    ``update(view, ply)`` must be called with every observation string, in order, with its ply index.
    ``last[sq]`` is the last visible character on ``sq`` ('-' empty, a piece letter) or None if never
    visible; ``seen[sq]`` is the ply of that observation.
    """

    def __init__(self) -> None:
        self.last: list[str | None] = [None] * 64
        self.seen: list[int] = [-1] * 64

    def update(self, view: str, ply: int) -> None:
        for sq, c in enumerate(view):
            if c != "?":
                self.last[sq] = c
                self.seen[sq] = ply


def features(board: chess.Board, view: str, memory: SquareMemory, side: chess.Color,
             ply: int) -> list[tuple[int, float]]:
    """Sparse feature vector of ``board`` (a candidate full board) seen by ``side`` at ``ply``.

    Only enemy pieces on hidden squares ('?' in ``view``) contribute piece features: every board in P
    agrees on the visible squares. Squares are enemy-relative (mirrored for a Black enemy).
    """
    enemy = not side
    ph = phase_of(ply)
    out: list[tuple[int, float]] = []
    enemy_upper = enemy == chess.WHITE
    hidden_attacks = 0          # union of attacks by hidden enemy pieces
    king = board.king(side)
    zone = (chess.BB_KING_ATTACKS[king] | chess.BB_SQUARES[king]) if king is not None else 0
    checkers = 0
    zone_hits = 0
    ours = board.occupied_co[side]
    for sq in chess.SquareSet(board.occupied_co[enemy]):
        if view[sq] != "?":
            continue
        pt = board.piece_type_at(sq)
        t = pt - 1
        rel = sq if enemy == chess.WHITE else chess.square_mirror(sq)
        out.append((OFF_PST + (ph * 6 + t) * 64 + rel, 1.0))
        last = memory.last[sq]
        if last is None:
            status = 0
        else:
            a = age_of(ply - memory.seen[sq])
            if last == "-":
                status = 5 + a
            elif last.isupper() == enemy_upper:
                status = (1 if chess.Piece.from_symbol(last).piece_type == pt else 9) + a
            else:
                status = 13 + a
        out.append((OFF_STATUS + (ph * 6 + t) * N_STATUS + status, 1.0))
        att = int(board.attacks(sq))
        hidden_attacks |= att
        if king is not None and att & chess.BB_SQUARES[king]:
            checkers += 1
        zone_hits += chess.popcount(att & zone)
    # Squares where we last saw an enemy piece, now hidden: is that piece gone on this board?
    vac = [0.0] * (6 * N_AGE)
    for sq in range(64):
        if view[sq] != "?":
            continue
        last = memory.last[sq]
        if last is None or last == "-" or last.isupper() != enemy_upper:
            continue
        pt = chess.Piece.from_symbol(last).piece_type
        piece = board.piece_at(sq)
        if piece is None or piece.color != enemy or piece.piece_type != pt:
            vac[(pt - 1) * N_AGE + age_of(ply - memory.seen[sq])] += 1.0
    for i, v in enumerate(vac):
        if v:
            out.append((OFF_VACATED + i, v))
    # Threats to us from hidden pieces.
    thr = [0.0] * N_THREAT
    thr[0] = 1.0 if checkers else 0.0
    thr[1] = float(checkers)
    thr[2] = float(zone_hits)
    attacked = hidden_attacks & ours
    for sq in chess.SquareSet(attacked):
        pt = board.piece_type_at(sq)
        if pt == chess.QUEEN:
            thr[3] += 1
        elif pt == chess.ROOK:
            thr[4] += 1
        elif pt in (chess.BISHOP, chess.KNIGHT):
            thr[5] += 1
        elif pt == chess.PAWN:
            thr[6] += 1
        if not board.attackers(side, sq):
            thr[7] += PIECE_VALUE[pt] / 9.0          # undefended value under hidden attack
    thr[8] = chess.popcount(hidden_attacks & ~board.occupied) / 16.0   # hidden mobility
    # hidden enemy pieces we attack (they would be hanging to us)
    thr[9] = float(sum(1 for sq in chess.SquareSet(board.occupied_co[enemy])
                       if view[sq] == "?" and board.is_attacked_by(side, sq)))
    for i, v in enumerate(thr):
        if v:
            out.append((OFF_THREAT + ph * N_THREAT + i, v))
    # Enemy development.
    dev = [0.0] * N_DEV
    back = 0 if enemy == chess.WHITE else 7
    ek = board.king(enemy)
    if ek is not None:
        f, r = chess.square_file(ek), chess.square_rank(ek)
        dev[0] = 1.0 if r == back and f in (6, 7) else 0.0       # short-castled shape
        dev[1] = 1.0 if r == back and f in (1, 2) else 0.0       # long-castled shape
        dev[2] = 1.0 if ek != chess.square(4, back) and not dev[0] and not dev[1] else 0.0
    starts = {chess.KNIGHT: (1, 6), chess.BISHOP: (2, 5), chess.QUEEN: (3,), chess.ROOK: (0, 7)}
    home = 0
    for pt, files in starts.items():
        for f in files:
            sq = chess.square(f, back)
            if view[sq] == "?" and board.piece_type_at(sq) == pt and board.color_at(sq) == enemy:
                home += 1
    dev[3] = home / 4.0
    adv = 0
    for sq in board.pieces(chess.PAWN, enemy):
        if view[sq] == "?":
            r = chess.square_rank(sq)
            adv += (r - 1) if enemy == chess.WHITE else (6 - r)
    dev[4] = adv / 8.0
    hidden_mask = 0
    for sq in range(64):
        if view[sq] == "?":
            hidden_mask |= chess.BB_SQUARES[sq]
    dev[5] = 1.0 if (board.queens & board.occupied_co[enemy] & hidden_mask
                     & ~chess.BB_SQUARES[chess.square(3, back)]) else 0.0  # hidden queen off home
    for i, v in enumerate(dev):
        if v:
            out.append((OFF_DEV + ph * N_DEV + i, v))
    return out


class OppModel:
    """Linear log-weight model over ``features``. ``score`` returns w . phi (a log-weight)."""

    def __init__(self, weights: list[float]):
        if len(weights) != N_FEATURES:
            raise ValueError(f"weights has {len(weights)} entries, expected {N_FEATURES}")
        self.w = weights

    @classmethod
    def load(cls, path: str | Path | None = None) -> "OppModel | None":
        """The model saved by scripts/opp_model/train.py, or None when missing or stale."""
        if path is None:
            path = Path(__file__).resolve().parent / "data" / "opp_model.json"
        try:
            data = json.loads(Path(path).read_text())
        except OSError:
            return None
        if data.get("version") != VERSION:
            return None
        return cls([float(x) for x in data["w"]])

    def score(self, board: chess.Board, view: str, memory: SquareMemory, side: chess.Color,
              ply: int) -> float:
        w = self.w
        return sum(w[i] * v for i, v in features(board, view, memory, side, ply))


def board_from(view: str, codes, side: chess.Color) -> chess.Board:
    """Full board from our observation plus the enemy piece types on hidden squares.

    ``codes[sq]`` is 0 or an enemy piece type (1-6) and is read only where ``view[sq] == '?'``.
    Visible squares come from ``view``. Side to move is ``side``; castling and en passant are left
    empty (no feature reads them). Used to rebuild stored training boards and in tests.
    """
    board = chess.Board(None)
    enemy = not side
    for sq, c in enumerate(view):
        if c == "?":
            t = int(codes[sq])
            if t:
                board.set_piece_at(sq, chess.Piece(t, enemy))
        elif c != "-":
            board.set_piece_at(sq, chess.Piece.from_symbol(c))
    board.turn = side
    return board


def memory_from(last: str, seen, ply: int) -> SquareMemory:
    """A ``SquareMemory`` from stored strings: ``last[sq]`` ('.' = never seen) and ``seen[sq]`` plies."""
    mem = SquareMemory()
    for sq in range(64):
        if last[sq] != ".":
            mem.last[sq] = last[sq]
            mem.seen[sq] = int(seen[sq])
    return mem


def move_table(w, view: str, memory: SquareMemory, side: chess.Color, ply: int) -> list[float]:
    """Per-move lookup table equal to the linear model without its threat inputs, for a full-list scan.

    Returns 64 x 13 floats: ``table[sq * 13 + code]`` with ``code`` as in Misty's packed boards
    (0 empty, 1-6 white P..K, 7-12 black P..K). For every board in P, sum over squares of
    ``table[sq * 13 + code(sq)]`` equals ``w . features(board)`` with the threat weights treated as 0,
    up to a constant shared by all boards of this position (so rankings and softmax weights agree).
    Exact unless the enemy has two or more hidden queens off the queen's home square (dev[5] is an
    "any queen" flag; the table counts each queen). Only hidden squares get non-zero entries.
    """
    enemy = not side
    ph = phase_of(ply)
    enemy_upper = enemy == chess.WHITE
    back = 0 if enemy == chess.WHITE else 7
    off = 0 if enemy == chess.WHITE else 6
    table = [0.0] * (64 * 13)
    dev = OFF_DEV + ph * N_DEV
    starts = {chess.KNIGHT: (1, 6), chess.BISHOP: (2, 5), chess.QUEEN: (3,), chess.ROOK: (0, 7)}
    for sq in range(64):
        if view[sq] != "?":
            continue
        rel = sq if enemy == chess.WHITE else chess.square_mirror(sq)
        last = memory.last[sq]
        a = age_of(ply - memory.seen[sq]) if last is not None else 0
        last_type = None
        if last is not None and last != "-" and last.isupper() == enemy_upper:
            last_type = chess.Piece.from_symbol(last).piece_type
        f, r = chess.square_file(sq), chess.square_rank(sq)
        for pt in range(1, 7):
            t = pt - 1
            v = w[OFF_PST + (ph * 6 + t) * 64 + rel]
            if last is None:
                status = 0
            elif last == "-":
                status = 5 + a
            elif last.isupper() == enemy_upper:
                status = (1 if last_type == pt else 9) + a
            else:
                status = 13 + a
            v += w[OFF_STATUS + (ph * 6 + t) * N_STATUS + status]
            if last_type == pt:
                v -= w[OFF_VACATED + t * N_AGE + a]   # the piece is still there: not vacated
            if pt == chess.KING:
                if r == back and f in (6, 7):
                    v += w[dev + 0]
                elif r == back and f in (1, 2):
                    v += w[dev + 1]
                elif sq != chess.square(4, back):
                    v += w[dev + 2]
            if pt in starts and r == back and f in starts[pt]:
                v += w[dev + 3] / 4.0
            if pt == chess.PAWN:
                v += w[dev + 4] * (((r - 1) if enemy == chess.WHITE else (6 - r)) / 8.0)
            if pt == chess.QUEEN and sq != chess.square(3, back):
                v += w[dev + 5]
            table[sq * 13 + off + pt] = v
    return table
