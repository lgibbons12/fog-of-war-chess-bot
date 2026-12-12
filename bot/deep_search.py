"""Deeper, faster root search over guessed boards (experimental, Dec 7 2026; ADR 0032).

Replaces Misty's growing-tree PCFR+ inside the hybrid agent with a determinized
alpha-beta search: each guessed board is searched as a full-information position,
and the per-board results are combined per root move.

Per board and root move ``m`` (values are from our side's point of view):

- depth 1: play ``m``, then a capture-only quiescence search for the opponent.
- depth >= 2: play ``m``, then score *every* opponent reply ``r`` with an
  alpha-beta search of depth ``d - 2`` (plus quiescence). The replies are combined
  by the **reply blend** below rather than by a plain minimum or a plain average.

Reply blend (AJ, Dec 7: "average the best few so we don't get too paranoid"):

- Any reply that captures our king makes the board a loss (``-1``).
- Otherwise ``blend = TOP_WEIGHT * mean(best TOP_K replies for them)
  + (1 - TOP_WEIGHT) * prior-weighted mean of all replies``, with the learned
  arena opponent model (``FeatureModel(V2_WEIGHTS)``) as the prior.
- Captures are always visible to the side that can make them (every capture
  square is one of its move destinations), so the board value is also capped by
  the best capture reply: ``value = min(blend, best capture)``.

Values use Misty's scale: ``tanh(centipawns / 500)`` with king capture at +-1,
so the hybrid's post-search rerank margins keep their meaning.

Root score = mean over boards - ``LOSS_PENALTY`` x (fraction of boards where the
move loses the king), as in Misty.

Iterative deepening: depth 1 and 2 for every root (after a cheap static-exchange
prune), then deeper only for the best few roots (``NARROW``). The answer of the
last *completed* depth is returned, so the search can stop at any time.

Invariants: uses only the boards it is given and python-chess move generation
(``FowBoard.generate_pseudo_legal_moves``, the referee's own rules: no check,
castling through attack allowed); draws no randomness; never modifies the
caller's boards (works on copies); deterministic for a given input when it is
not cut short by the deadline.
"""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
import math
import time
from typing import Sequence

import chess

from bot.opponent_model import FEATURES, V2_WEIGHTS, features
from referee import FowBoard, outcome, position_key

VALUES = (0, 100, 320, 330, 500, 900, 0)  # by piece type; Misty's material scale
KING_VALUE = 20000
WIN = 30000
TOP_K = 3
TOP_WEIGHT = 0.7
LOSS_PENALTY = 0.12
QS_MAX = 8  # quiescence plies
CHECK_EVERY = 256  # nodes between deadline checks
# Roots kept per depth after depth 2 (depth 3 -> 6 roots, 4 -> 4, deeper -> 3).
NARROW = {3: 6, 4: 4}
NARROW_DEEP = 3
MAX_DEPTH = 8
# Static-exchange prune: drop a root that loses at least SEE_DROP centipawns on its
# destination square on at least SEE_SHARE of the boards (never below SEE_KEEP roots).
SEE_DROP = 200
SEE_SHARE = 0.75
SEE_KEEP = 4


class Timeout(Exception):
    pass


def to_scale(cp: int) -> float:
    """Centipawns -> Misty's value scale; king captures map to +-1."""
    if cp >= WIN - 100:
        return 1.0
    if cp <= -(WIN - 100):
        return -1.0
    return max(-0.99, min(0.99, math.tanh(cp / 500.0)))


def material(board: chess.Board, color: chess.Color) -> int:
    """Material of ``color`` minus the other side, in centipawns (no king)."""
    ours, theirs = board.occupied_co[color], board.occupied_co[not color]
    total = 0
    for bb, value in ((board.pawns, 100), (board.knights, 320), (board.bishops, 330),
                      (board.rooks, 500), (board.queens, 900)):
        total += value * ((bb & ours).bit_count() - (bb & theirs).bit_count())
    return total


def _victim_value(board: chess.Board, move: chess.Move) -> int:
    piece = board.piece_type_at(move.to_square)
    if piece is None:
        return 100 if board.is_en_passant(move) else 0
    return KING_VALUE if piece == chess.KING else VALUES[piece]


def see_square(board: chess.Board, square: int) -> int:
    """Gain for the side to move from the best capture sequence on ``square`` (>= 0).

    Least-valuable-attacker swap-off with real moves, so x-rays are handled; each side
    may stop at any time. Capturing a king is worth KING_VALUE.
    """
    attackers = board.attackers_mask(board.turn, square)
    if not attackers:
        return 0
    victim = board.piece_type_at(square)
    if victim is None:
        return 0
    best_from, best_value = None, 10**9
    for sq in chess.scan_forward(attackers):
        piece = board.piece_type_at(sq)
        value = KING_VALUE if piece == chess.KING else VALUES[piece]
        if value < best_value:
            best_from, best_value = sq, value
    promo = None
    if best_value == 100 and chess.square_rank(square) in (0, 7):
        promo = chess.QUEEN
    move = chess.Move(best_from, square, promo)
    gain = KING_VALUE if victim == chess.KING else VALUES[victim]
    if gain == KING_VALUE:
        return gain
    board.push(move)
    try:
        reply = see_square(board, square)
    finally:
        board.pop()
    return max(0, gain - reply)


def see_move(board: chess.Board, move: chess.Move) -> int:
    """Static exchange value of ``move`` for the mover (captured value minus what it loses back)."""
    gain = _victim_value(board, move)
    board.push(move)
    try:
        back = see_square(board, move.to_square)
    finally:
        board.pop()
    return gain - back


@dataclass(slots=True)
class _Entry:
    depth: int
    value: int
    flag: int  # 0 exact, 1 lower bound, 2 upper bound
    move: chess.Move | None


class BoardSearcher:
    """Alpha-beta + quiescence on full boards, with a per-search transposition table."""

    def __init__(self, deadline: float):
        self.deadline = deadline
        self.nodes = 0
        self.tt: dict = {}
        self.prior_cache: dict = {}
        self.repetition_cache: dict[tuple, int] = {}
        self.reply_model = [float(V2_WEIGHTS.get(name, 0.0)) for name in FEATURES]

    def _tick(self) -> None:
        self.nodes += 1
        if self.nodes % CHECK_EVERY == 0 and time.perf_counter() >= self.deadline:
            raise Timeout

    def _history_key(self, board: chess.Board) -> tuple:
        """Key the exact position plus complete move history and halfmove clock."""
        return (board._transposition_key(), board.halfmove_clock,
                tuple(move.uci() for move in board.move_stack))

    def _repetition_count(self, board: FowBoard) -> int:
        key = self._history_key(board)
        cached = self.repetition_cache.get(key)
        if cached is not None:
            return cached
        history = board.copy(stack=True)
        moves = list(history.move_stack)
        while history.move_stack:
            history.pop()
        counts: Counter = Counter({position_key(history): 1})
        for move in moves:
            history.push(move)
            counts[position_key(history)] += 1
        count = counts[position_key(history)]
        self.repetition_cache[key] = count
        return count

    def _drawn(self, board: FowBoard) -> bool:
        return board.halfmove_clock >= 100 or self._repetition_count(board) >= 3

    def _ordered(self, board: chess.Board, moves: list[chess.Move], first: chess.Move | None) -> list[chess.Move]:
        keyed = []
        for move in moves:
            if move == first:
                score = 10**7
            else:
                victim = _victim_value(board, move)
                score = (victim * 16 - VALUES[board.piece_type_at(move.from_square)] // 64) if victim else (
                    5000 if move.promotion else 0)
            keyed.append((score, move))
        keyed.sort(key=lambda item: -item[0])
        return [move for _, move in keyed]

    def quiesce(self, board: chess.Board, alpha: int, beta: int, ply: int, qdepth: int) -> int:
        """Captures only, with stand-pat; a side whose king is attacked searches all moves once."""
        self._tick()
        turn = board.turn
        enemy_king = board.king(not turn)
        if enemy_king is None or board.is_attacked_by(turn, enemy_king):
            return WIN - ply
        if self._drawn(board):
            return 0
        own_king = board.king(turn)
        in_danger = own_king is not None and board.is_attacked_by(not turn, own_king)
        if in_danger and qdepth == 0:
            return self.search(board, 1, alpha, beta, ply)
        stand = material(board, turn)
        if not in_danger:
            if stand >= beta:
                return stand
            if stand > alpha:
                alpha = stand
            if qdepth >= QS_MAX:
                return stand
        best = stand if not in_danger else -WIN + ply
        captures = list(board.generate_pseudo_legal_captures())
        for move in self._ordered(board, captures, None):
            board.push(move)
            try:
                value = -self.quiesce(board, -beta, -alpha, ply + 1, qdepth + 1)
            finally:
                board.pop()
            if value > best:
                best = value
                if value > alpha:
                    alpha = value
                    if alpha >= beta:
                        break
        return best

    def search(self, board: chess.Board, depth: int, alpha: int, beta: int, ply: int) -> int:
        """Negamax alpha-beta (fail-soft) from the side to move's point of view."""
        if depth <= 0:
            return self.quiesce(board, alpha, beta, ply, 0)
        self._tick()
        turn = board.turn
        enemy_king = board.king(not turn)
        if enemy_king is None or board.is_attacked_by(turn, enemy_king):
            return WIN - ply
        if self._drawn(board):
            return 0
        key = (*self._history_key(board), ply)
        entry = self.tt.get(key)
        first = None
        if entry is not None:
            first = entry.move
            if entry.depth >= depth:
                if entry.flag == 0:
                    return entry.value
                if entry.flag == 1 and entry.value >= beta:
                    return entry.value
                if entry.flag == 2 and entry.value <= alpha:
                    return entry.value
        moves = list(board.generate_pseudo_legal_moves())
        if not moves:
            return -WIN + ply
        original_alpha = alpha
        best, best_move = -WIN - 1, None
        for move in self._ordered(board, moves, first):
            board.push(move)
            try:
                value = -self.search(board, depth - 1, -beta, -alpha, ply + 1)
            finally:
                board.pop()
            if value > best:
                best, best_move = value, move
                if value > alpha:
                    alpha = value
                    if alpha >= beta:
                        break
        flag = 1 if best >= beta else (2 if best <= original_alpha else 0)
        self.tt[key] = _Entry(depth, best, flag, best_move)
        return best

    def reply_weights(self, board: chess.Board, replies: list[chess.Move], cache_key) -> list[float]:
        """Learned arena opponent model probabilities for ``replies`` (cached per root and board)."""
        cached = self.prior_cache.get(cache_key)
        if cached is not None:
            return cached
        raw = []
        for move in replies:
            score = sum(w * x for w, x in zip(self.reply_model, features(board, move)) if x)
            raw.append(math.exp(max(-50.0, min(50.0, score))))
        total = sum(raw)
        weights = [w / total for w in raw] if total > 0 else [1.0 / len(replies)] * len(replies)
        self.prior_cache[cache_key] = weights
        return weights

    def root_value(self, board: chess.Board, move: chess.Move, depth: int, cache_key) -> float:
        """Value (Misty scale, our view) of playing ``move`` on ``board`` with a ``depth``-ply search.

        ``board`` has our side to move and is restored before returning.
        """
        us = board.turn
        if _victim_value(board, move) == KING_VALUE:
            return 1.0
        board.push(move)
        try:
            if depth <= 1:
                return to_scale(-self.quiesce(board, -WIN, WIN, 1, 0))
            self._tick()
            our_king = board.king(us)
            if our_king is None or board.is_attacked_by(not us, our_king):
                return -1.0
            replies = list(board.generate_pseudo_legal_moves())
            if not replies:
                return 1.0
            weights = self.reply_weights(board, replies, cache_key)
            capture_min = 2.0
            threshold = WIN  # exact values are needed only below the TOP_K-th best (for them)
            exact: list[int] = []
            order = self._ordered(board, replies, None)
            index_of = {m: i for i, m in enumerate(replies)}
            cp_values = [0] * len(replies)
            for reply in order:
                is_capture = _victim_value(board, reply) > 0
                board.push(reply)
                try:
                    bound = WIN if (is_capture or len(exact) < TOP_K) else threshold
                    cp = self.search(board, depth - 2, -WIN, bound, 2)
                finally:
                    board.pop()
                cp_values[index_of[reply]] = cp
                if cp < bound:
                    exact.append(cp)
                    exact.sort()
                    if len(exact) >= TOP_K:
                        threshold = exact[TOP_K - 1]
                if is_capture:
                    capture_min = min(capture_min, to_scale(cp))
            values = [to_scale(cp) for cp in cp_values]
            best_for_them = sorted(values)[:TOP_K]
            top = sum(best_for_them) / len(best_for_them)
            typical = sum(w * v for w, v in zip(weights, values))
            blend = TOP_WEIGHT * top + (1.0 - TOP_WEIGHT) * typical
            return min(blend, capture_min)
        finally:
            board.pop()


def evaluate_block(fens: Sequence[str], roots: Sequence[chess.Move], depth: int,
                   pairs: Sequence[tuple[int, int]], searcher: BoardSearcher,
                   boards_cache: list) -> list[float]:
    """Values for each ``(root_index, board_index)`` pair, on the boards given by FEN (raises Timeout)."""
    if not boards_cache:
        boards_cache.extend(FowBoard(fen) for fen in fens)
    return [searcher.root_value(boards_cache[b], roots[r], depth, (r, b)) for r, b in pairs]


def board_fen(board: FowBoard) -> str:
    """FEN that keeps a pseudo-legal en-passant square (FOW allows it whenever a pawn can take)."""
    return board.fen(en_passant="fen")


@dataclass(frozen=True, slots=True)
class DeepResult:
    move: chess.Move
    depth: int  # last completed depth (0: none, fallback roots[0])
    nodes: int
    boards: int
    pruned: int
    pruned_moves: tuple[chess.Move, ...]
    root_scores: tuple[float, ...]
    root_means: tuple[float, ...]
    timed_out: bool
    parallel: bool
    seconds_by_depth: tuple[float, ...]


def _repetition_draws(boards: Sequence[FowBoard], roots: Sequence[chess.Move], deadline: float) -> list[list[bool]]:
    """True where playing the root is an exact referee draw, not a king-capture terminal."""
    result = []
    for board in boards:
        history = board.copy()
        counts: Counter = Counter({position_key(history): 1})
        while history.move_stack:
            history.pop()
            counts[position_key(history)] += 1
        row = []
        for move in roots:
            if time.perf_counter() >= deadline:
                raise Timeout
            child = board.copy(stack=False)
            child.push(move)
            counts[position_key(child)] += 1
            terminal = outcome(child, counts)
            row.append(terminal is not None and terminal[0] == "1/2-1/2")
            counts[position_key(child)] -= 1
        result.append(row)
    return result


def search(boards: Sequence[FowBoard], roots: Sequence[chess.Move], side: chess.Color, *,
           deadline: float, helper=None, max_depth: int = MAX_DEPTH, prune: bool = True) -> DeepResult:
    """Iterative-deepening root search; returns the best root of the last completed depth.

    ``boards`` must have ``side`` to move and contain every root as a pseudo-legal move
    (boards that do not are skipped). ``helper`` (optional ``SearchHelper``) evaluates
    the odd-indexed boards in a second process.
    """
    if not roots:
        raise ValueError("search requires at least one root")
    root_set = set(roots)
    usable = [b for b in boards if b.turn == side and root_set.issubset(set(b.generate_pseudo_legal_moves()))]
    n_roots = len(roots)
    scores = [0.0] * n_roots
    means = [0.0] * n_roots
    best = 0
    completed = 0
    timed_out = False
    pruned: list[int] = []
    timings: list[float] = []
    searcher = BoardSearcher(deadline)
    nodes_extra = 0
    parallel = helper is not None and helper.alive and len(usable) >= 2
    if not usable:
        return DeepResult(roots[0], 0, 0, 0, 0, (), tuple(scores), tuple(means), False, False, ())
    try:
        draws = _repetition_draws(usable, roots, deadline)
        active = list(range(n_roots))
        if prune and n_roots > SEE_KEEP:
            losing = []
            for r in active:
                bad = 0
                for board in usable:
                    if see_move(board, roots[r]) <= -SEE_DROP:
                        bad += 1
                if bad >= SEE_SHARE * len(usable):
                    losing.append(r)
            keep_max = n_roots - SEE_KEEP
            if losing:
                # Drop the worst offenders first, never below SEE_KEEP roots.
                pruned = losing[:keep_max] if len(losing) > keep_max else losing
                active = [r for r in active if r not in set(pruned)]
        fens = [board_fen(b) for b in usable]
        cache: list = []
        if parallel:
            helper.start(fens, [m.uci() for m in roots])
        prev_rank = list(active)
        n_boards = len(usable)
        for depth in range(1, max_depth + 1):
            started = time.perf_counter()
            if depth >= 3:
                keep = NARROW.get(depth, NARROW_DEEP)
                active = prev_rank[:keep]
            pairs = [(r, b) for r in active for b in range(n_boards)]
            # Alternate pairs between the two processes so the final, partial depth is balanced.
            mine_pairs = pairs[0::2] if parallel else pairs
            if parallel:
                helper.request(depth, pairs[1::2], deadline)
            mine = evaluate_block(fens, roots, depth, mine_pairs, searcher, cache)
            got = dict(zip(mine_pairs, mine))
            if parallel:
                theirs = helper.result(deadline)
                if theirs is None:
                    raise Timeout
                nodes_extra += helper.last_nodes
                got.update(zip(pairs[1::2], theirs))
            values = [[got[(r, b)] for b in range(n_boards)] for r in active]
            order = list(range(n_boards))
            new_scores, new_means = {}, {}
            for pos, r in enumerate(active):
                row = values[pos]
                adjusted = [0.0 if draws[order[i]][r] else v for i, v in enumerate(row)]
                mean = sum(adjusted) / len(adjusted)
                losses = sum(1 for v in adjusted if v <= -1.0) / len(adjusted)
                new_means[r] = mean
                new_scores[r] = mean - LOSS_PENALTY * losses
            for r in range(n_roots):
                if r in new_scores:
                    scores[r], means[r] = new_scores[r], new_means[r]
                elif depth <= 2 or r in pruned:
                    scores[r] = means[r] = -2.0
                else:
                    # Not deepened: keep below every deepened root for the final choice.
                    scores[r] = min(scores[r], -1.5)
            prev_rank = sorted(active, key=lambda r: (-new_scores[r], -new_means[r], r))
            best = prev_rank[0]
            completed = depth
            timings.append(time.perf_counter() - started)
            if len(active) == 1 or new_means[best] >= 1.0:
                break
    except Timeout:
        timed_out = True
    if completed == 0:
        best = 0
    return DeepResult(roots[best], completed, searcher.nodes + nodes_extra, len(usable), len(pruned),
                      tuple(roots[r] for r in pruned), tuple(scores), tuple(means), timed_out,
                      parallel, tuple(timings))
