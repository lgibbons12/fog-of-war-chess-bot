"""Hidden-danger estimate: expected material we could lose to *possible* hidden enemy pieces.

Extends the king's worst-case possibility filter (``bot.safety.king_safety``) to every one
of our pieces, but soft: instead of "could any hidden piece attack it", it estimates how
likely such an attacker is and how much we would lose.

For a candidate move we apply it to our observation (``apply_move``), then for each of our
non-king pieces ask ``attackers_of`` (with the ``PossibilityTracker``) which '?' squares could
hold an attacker of that piece. Each such square gets a probability from the possibility
hypotheses alone (no particles, since the particle boards are exactly what missed these
attackers): every hypothesis whose support contains the square and whose types include an
attacking type contributes ``1 / |support|``, times ``boost`` (support sizes overstate the
spread: real pieces sit on a few likely squares), capped at 1. The piece is attacked with
probability ``1 - prod(1 - p)``, and we lose its value (minus the cheapest possible
attacker's value if one of our visible pieces defends it).

Pure function of the observation, the move and the possibility tracker; no randomness.
Visible attackers are ignored here: the search already sees them on every board.
"""
from __future__ import annotations

import chess

from bot.safety import VALUES, apply_move, attackers_of

KIND_VALUE = {"P": 1, "N": 3, "B": 3, "R": 5, "Q": 9, "K": 0}


def _attacking_kinds(source: int, target: int, enemy: chess.Color) -> frozenset[str]:
    """Enemy piece types that, standing on ``source``, attack ``target`` along a clear line."""
    df = chess.square_file(target) - chess.square_file(source)
    dr = chess.square_rank(target) - chess.square_rank(source)
    adf, adr = abs(df), abs(dr)
    kinds: set[str] = set()
    if (adf, adr) in ((1, 2), (2, 1)):
        kinds.add("N")
    elif adf == adr and adf > 0:
        kinds.update(("B", "Q"))
        if adf == 1:
            kinds.add("K")
            # An enemy pawn attacks one rank forward (towards us).
            if dr == (1 if enemy == chess.WHITE else -1):
                kinds.add("P")
    elif (adf == 0) != (adr == 0):
        kinds.update(("R", "Q"))
        if max(adf, adr) == 1:
            kinds.add("K")
    return frozenset(kinds)


def square_probabilities(tracker, boost: float = 1.0) -> list[list[tuple[frozenset[str], float]]]:
    """Per square: one ``(types, boost / |support|)`` entry per hypothesis that may be there.

    Kept per hypothesis (not summed per type) so that a piece that may be several attacking
    types (bishop or queen, say) counts once, not once per type.
    """
    table: list[list[tuple[frozenset[str], float]]] = [[] for _ in range(64)]
    for hyp in tracker.pieces():
        size = bin(hyp.squares).count("1")
        if size == 0:
            continue
        share = min(1.0, boost / size)
        types = frozenset(hyp.types)
        bits = hyp.squares
        while bits:
            low = bits & -bits
            square = low.bit_length() - 1
            bits ^= low
            table[square].append((types, share))
    return table


def _our_board(cells: list[str], side: chess.Color) -> chess.Board:
    """Board holding only our visible pieces (hidden squares treated as empty)."""
    board = chess.Board(None)
    for sq, char in enumerate(cells):
        if char not in "-?" and char.isupper() == side:
            board.set_piece_at(sq, chess.Piece.from_symbol(char))
    return board


def hidden_danger(view: str, move: chess.Move, side: chess.Color, tracker,
                  table: list[dict[str, float]] | None = None, boost: float = 1.0) -> float:
    """Expected material (pawns) we could lose to possible hidden attackers after ``move``.

    ``table`` is ``square_probabilities(tracker, boost)``; pass it to reuse it across moves.
    A hypothesis contributes its share once per source square, whatever number of its
    types attack the piece from there.
    """
    if table is None:
        table = square_probabilities(tracker, boost)
    cells = apply_move(view, move, side)
    enemy = not side
    own = str.isupper if side else str.islower
    total = 0.0
    ours: chess.Board | None = None
    for square, char in enumerate(cells):
        if char in "-?" or not own(char) or char.lower() == "k":
            continue
        _, possible = attackers_of(cells, square, side, tracker)
        if not possible:
            continue
        safe = 1.0
        cheapest = 9
        for source in possible:
            kinds = _attacking_kinds(source, square, enemy)
            # Each hypothesis that may be an attacking type here counts once (its share).
            matching = [(types, share) for types, share in table[source] if types & kinds]
            p = min(1.0, sum(share for _, share in matching))
            if p > 0.0:
                safe *= 1.0 - p
                cheapest = min([cheapest] + [KIND_VALUE[k] for types, _ in matching
                                             for k in types & kinds if k != "K"])
        hit = 1.0 - safe
        if hit <= 0.0:
            continue
        value = VALUES[char.lower()]
        loss = value
        if ours is None:
            ours = _our_board(cells, side)
        if ours.is_attacked_by(side, square):
            loss = max(0, value - cheapest)
        total += hit * loss
    return total


# ----- king lookahead: can a possible hidden piece check us next move? ---------------------------

def _slider_attacks(kind: str, square: int, occupied: int) -> int:
    """Attack bitboard of a slider (or N/K) of ``kind`` on ``square`` with blockers ``occupied``."""
    result = 0
    if kind in "BQ":
        result |= chess.BB_DIAG_ATTACKS[square][chess.BB_DIAG_MASKS[square] & occupied]
    if kind in "RQ":
        result |= (chess.BB_RANK_ATTACKS[square][chess.BB_RANK_MASKS[square] & occupied]
                   | chess.BB_FILE_ATTACKS[square][chess.BB_FILE_MASKS[square] & occupied])
    if kind == "N":
        result |= chess.BB_KNIGHT_ATTACKS[square]
    if kind == "K":
        result |= chess.BB_KING_ATTACKS[square]
    return result


def king_lookahead(view: str, move: chess.Move, side: chess.Color, tracker,
                   boost: float = 1.0) -> tuple[float, float]:
    """(P(check next move), P(check with no safe answer)) from possible hidden enemy pieces.

    After our ``move`` (on our observation), for every possibility hypothesis we count the
    share of its support squares from which one of its types can make a move that lands on
    a square attacking our king. Lines run through '?' squares as if empty (worst case) and
    stop at our pieces and at visible or certainly-occupied enemy pieces. A landing square
    may hold one of our pieces (a capture with check). A check counts as *forced* when our
    king has no adjacent square that is free of our pieces, off the checker's line and not
    attacked by a visible enemy piece, and none of our pieces (other than the king) can
    capture the checker or block its line (a piece that attacks a square in between, or a
    pawn push onto one), and the king can capture it only if no possible hidden piece guards
    that square. Hypotheses are independent: P = 1 - prod(1 - share). Pawns: pushes and
    captures onto a checking square. Already-checking pieces are the king filter's job.
    """
    cells = apply_move(view, move, side)
    enemy = not side
    own = str.isupper if side else str.islower
    king_char = "K" if side else "k"
    if king_char not in cells:
        return 0.0, 0.0
    king = cells.index(king_char)
    ours_bb = 0
    visible_enemy = 0
    for sq, char in enumerate(cells):
        if char in "-?":
            continue
        if own(char):
            ours_bb |= chess.BB_SQUARES[sq]
        else:
            visible_enemy |= chess.BB_SQUARES[sq]
    certain = tracker.certainly_occupied() & ~ours_bb
    occupied = ours_bb | visible_enemy | certain
    landable = ~(visible_enemy | certain) & chess.BB_ALL  # squares an enemy piece may move to
    # Checking squares per kind: the king's own attack pattern, by symmetry.
    checking = {k: _slider_attacks(k, king, occupied) for k in "NBRQ"}
    pawn_check = chess.BB_PAWN_ATTACKS[side][king]  # enemy pawns attacking our king sit here
    ours = _our_board(cells, side)
    # Our pieces other than the king that can capture on a square.
    no_king = ours.copy()
    no_king.remove_piece_at(king)
    pawn_dir = 8 if enemy == chess.WHITE else -8
    forced_cache: dict[tuple[str, int], bool] = {}
    our_pawn = "P" if side else "p"
    our_dir = 8 if side else -8

    def _can_push_to(sq: int) -> bool:
        """One of our pawns can step onto ``sq`` (a block)."""
        back = sq - our_dir
        if 0 <= back < 64 and cells[back] == our_pawn and cells[sq] in "-?":
            return True
        back2 = sq - 2 * our_dir
        start_rank = 1 if side else 6
        return (0 <= back2 < 64 and cells[back2] == our_pawn and chess.square_rank(back2) == start_rank
                and cells[back] == "-" and cells[sq] in "-?")

    def forced(kind: str, dest: int) -> bool:
        key = (kind, dest)
        if key in forced_cache:
            return forced_cache[key]
        result = True
        if no_king.is_attacked_by(side, dest):
            result = False
        elif kind in "BRQ" and any(no_king.is_attacked_by(side, sq) or _can_push_to(sq)
                                   for sq in chess.scan_forward(chess.between(dest, king))):
            result = False  # a block is available
        elif chess.square_distance(dest, king) == 1:
            _, guards = attackers_of(cells, dest, side, tracker)
            known, _ = attackers_of(cells, dest, side, None)
            if not guards and not known:
                result = False
        if result:
            occ_without_king = (occupied & ~chess.BB_SQUARES[king]) | chess.BB_SQUARES[dest]
            line = (chess.BB_PAWN_ATTACKS[enemy][dest] if kind == "P"
                    else _slider_attacks(kind, dest, occ_without_king))
            for esc in chess.scan_forward(chess.BB_KING_ATTACKS[king]):
                if ours_bb & chess.BB_SQUARES[esc] or line & chess.BB_SQUARES[esc] or esc == dest:
                    continue
                trial = cells[:]
                trial[king], trial[esc] = "-", king_char
                known, _ = attackers_of(trial, esc, side, None)
                if not known:
                    result = False
                    break
        forced_cache[key] = result
        return result

    safe_check, safe_forced = 1.0, 1.0
    for hyp in tracker.pieces():
        size = bin(hyp.squares).count("1")
        if size == 0:
            continue
        hits = forced_hits = 0
        for src in chess.scan_forward(hyp.squares):
            if src == king:
                continue
            hit = forced_hit = False
            for kind in hyp.types:
                if kind == "K":
                    continue
                if kind == "P":
                    targets = 0
                    push = src + pawn_dir
                    if 0 <= push < 64 and not occupied & chess.BB_SQUARES[push]:
                        targets |= chess.BB_SQUARES[push]
                    targets |= chess.BB_PAWN_ATTACKS[enemy][src] & ours_bb
                    targets &= pawn_check
                else:
                    reach = _slider_attacks(kind, src, occupied & ~chess.BB_SQUARES[src])
                    targets = reach & checking[kind] & landable
                targets &= ~chess.BB_SQUARES[src]
                if kind != "P" and checking[kind] & chess.BB_SQUARES[src]:
                    continue  # already checking from here: the king filter covers it
                for dest in chess.scan_forward(targets):
                    hit = True
                    if forced(kind, dest):
                        forced_hit = True
                        break
                if forced_hit:
                    break
            hits += hit
            forced_hits += forced_hit
        share = min(1.0, boost * hits / size)
        share_forced = min(1.0, boost * forced_hits / size)
        safe_check *= 1.0 - share
        safe_forced *= 1.0 - share_forced
    return 1.0 - safe_check, 1.0 - safe_forced
