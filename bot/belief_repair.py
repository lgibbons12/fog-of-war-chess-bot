"""Rebuild a belief set that emptied (shared by the Misty-based agents).

With a cap on |P| the true board can be dropped; a later observation then matches no
board and Misty's enumerator raises. ``repair_boards`` makes a new, approximate belief
from a sample of the old one, forced to agree with the current view. The logic is
``MistySfAgent._repair`` from branch ``misty-sf-dec8`` (ADR 0050), moved here as a
pure function so the obscuro agent can use it too.
"""
from __future__ import annotations

import random

import chess

# Old-belief boards sampled before each update, kept in case the update empties P.
REPAIR_POOL = 512
# Repaired belief size target, reached by jittering hidden enemy pieces.
REPAIR_TARGET = 400


def repair_boards(prev: list[str], view: str, side: chess.Color, last_move: chess.Move | None,
                  after_own: bool, rng: random.Random, target: int = REPAIR_TARGET) -> list[str]:
    """Boards from ``prev`` (FENs before the failed update) made to agree with ``view``.

    Each old board: our move is applied (after our ply), then every visible square is set
    exactly as observed. Enemy pieces displaced from now-visible squares move to a random
    hidden empty square (material is kept); a missing enemy king is put on one. Then
    variants with hidden enemy pieces moved to other hidden empty squares are added until
    about ``target`` boards. Returns sorted belief FENs (side to move set); raises
    RuntimeError if no board can be built. Approximate, not exact.
    """
    from fow_chess.p_enum.fen import belief_fen

    enemy = not side
    hidden = [sq for sq, c in enumerate(view) if c == "?"]
    fens: set[str] = set()
    for fen in prev:
        board = chess.Board(fen)
        if after_own:
            if last_move is not None and board.is_pseudo_legal(last_move):
                board.push(last_move)
            else:
                board.turn = enemy
        else:
            board.turn = side
        displaced = []
        for sq, c in enumerate(view):
            if c == "?":
                continue
            old = board.piece_at(sq)
            if old is not None and old.color == enemy and (c == "-" or chess.Piece.from_symbol(c) != old):
                displaced.append(old)
            new = None if c == "-" else chess.Piece.from_symbol(c)
            if new is not None and new.color == enemy and new != old:
                # The seen piece came from a hidden square: take one such piece from there.
                for src in board.pieces(new.piece_type, enemy):
                    if view[src] == "?":
                        board.remove_piece_at(src)
                        break
            board.set_piece_at(sq, new)
        for sq in chess.SQUARES:  # our own pieces are exactly the visible ones
            piece = board.piece_at(sq)
            if piece is not None and piece.color == side and view[sq] == "?":
                board.remove_piece_at(sq)
        free = [sq for sq in hidden if board.piece_at(sq) is None]
        rng.shuffle(free)
        if board.king(enemy) is None and not any(p.piece_type == chess.KING for p in displaced):
            displaced.append(chess.Piece(chess.KING, enemy))
        ok = True
        for piece in sorted(displaced, key=lambda p: p.piece_type != chess.KING):
            spots = [sq for sq in free if not (piece.piece_type == chess.PAWN
                                               and chess.square_rank(sq) in (0, 7))]
            if not spots:
                ok = ok and piece.piece_type != chess.KING
                continue
            board.set_piece_at(spots[0], piece)
            free.remove(spots[0])
        if not ok or board.king(enemy) is None or board.king(side) is None:
            continue
        board.castling_rights = board.clean_castling_rights()
        board.ep_square = None
        fens.add(belief_fen(board))
    if not fens:
        raise RuntimeError("repair produced no boards")
    base = sorted(fens)
    per = max(0, -(-target // len(base)) - 1) if target else 0
    for fen in base:
        for _ in range(per):
            board = chess.Board(fen)
            movable = [sq for sq in chess.SQUARES if view[sq] == "?" and board.color_at(sq) == enemy]
            free = [sq for sq in hidden if board.piece_at(sq) is None]
            for sq in movable:
                if not free or rng.random() > 0.35:
                    continue
                piece = board.piece_at(sq)
                spots = [t for t in free if not (piece.piece_type == chess.PAWN and (
                    chess.square_rank(t) in (0, 7) or chess.square_file(t) != chess.square_file(sq)))]
                if not spots:
                    continue
                to = rng.choice(spots)
                board.remove_piece_at(sq)
                board.set_piece_at(to, piece)
                free.remove(to)
                free.append(sq)
            board.castling_rights = board.clean_castling_rights()
            board.ep_square = None
            if board.king(enemy) is not None:
                fens.add(belief_fen(board))
    return sorted(fens)
