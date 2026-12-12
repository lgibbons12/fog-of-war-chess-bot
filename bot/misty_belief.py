# SPDX-License-Identifier: GPL-3.0-or-later
"""Misty's observation-consistent belief enumeration under MIT referee rules.

The enumeration and set cap are adapted from Brian H. Liou's Misty at
db06fc7b1e2fd37956af3ecdd1ec0fc59aa11334, src/fow_chess/p_enum/enumerator.py.
https://github.com/brianhliou/misty
"""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
import heapq
import math
import random
import time

import chess

from bot.opponent_model import FEATURES, V2_WEIGHTS, features
from referee import FowBoard, fow_moves, observation, outcome, position_key

_MOVE_WEIGHTS = tuple(V2_WEIGHTS[name] for name in FEATURES)


@dataclass
class _World:
    board: FowBoard
    repetitions: Counter
    prior: float = 0.0
    probability: float = 1.0


def _view_masks(view: str) -> tuple[int, ...]:
    """Encode the visible cells to reject mismatches before generating a view."""
    visible = white = 0
    pieces = [0] * (len(chess.PIECE_TYPES) + 1)
    for square, symbol in enumerate(view):
        if symbol == "?":
            continue
        bit = chess.BB_SQUARES[square]
        visible |= bit
        if symbol != "-":
            piece = chess.Piece.from_symbol(symbol)
            if piece.color:
                white |= bit
            pieces[piece.piece_type] |= bit
    return visible, white, *pieces[1:]


def _matches_visible_pieces(board: FowBoard, masks: tuple[int, ...]) -> bool:
    """Check contents of observed cells, leaving visibility to the referee."""
    visible, white, pawns, knights, bishops, rooks, queens, kings = masks
    return (board.occupied_co[chess.WHITE] & visible == white
            and board.pawns & visible == pawns and board.knights & visible == knights
            and board.bishops & visible == bishops and board.rooks & visible == rooks
            and board.queens & visible == queens and board.kings & visible == kings)


def _changed_visible_pieces(board: FowBoard, masks: tuple[int, ...]) -> int:
    """Return the observed squares whose contents must change this ply."""
    visible, white, pawns, knights, bishops, rooks, queens, kings = masks
    changes = ((board.occupied_co[chess.WHITE] ^ white) | (board.pawns ^ pawns)
               | (board.knights ^ knights) | (board.bishops ^ bishops)
               | (board.rooks ^ rooks) | (board.queens ^ queens) | (board.kings ^ kings))
    return changes & visible


def _can_match(board: FowBoard, move: chess.Move, view: str, changes: int) -> bool:
    """Reject moves that cannot account for changes in observed piece placement."""
    if view[move.from_square] not in "?-":
        return False
    target = view[move.to_square]
    if target != "?" and target != chess.Piece(
            move.promotion or board.piece_type_at(move.from_square), board.turn).symbol():
        return False
    moved = chess.BB_SQUARES[move.from_square] | chess.BB_SQUARES[move.to_square]
    return not (changes & ~moved) or board.is_castling(move) or board.is_en_passant(move)


def opponent_move_probabilities(board: FowBoard, moves: Sequence[chess.Move],
                                *, temperature: float = 1.0,
                                k: int = 8) -> tuple[list[chess.Move], list[float]]:
    """Rank opponent moves by fitted log-priors and a material EV softmax.

    Board value is from the side to move: positive means a materially favorable
    child.  The existing fitted feature model supplies move logits; softmax over
    that logit plus the child value keeps probabilities finite and reproducible.
    """
    if k < 1:
        raise ValueError("k must be positive")
    if not moves:
        return [], []
    if not math.isfinite(temperature) or temperature <= 0:
        raise ValueError("temperature must be finite and positive")

    piece_values = {chess.PAWN: 1.0, chess.KNIGHT: 3.0, chess.BISHOP: 3.0,
                    chess.ROOK: 5.0, chess.QUEEN: 9.0, chess.KING: 0.0}
    mover = board.turn
    logits = []
    for move in moves:
        child = board.copy(stack=False)
        child.push(move)
        score = sum(piece_values[piece] * (child.pieces_mask(piece, mover).bit_count()
                                           - child.pieces_mask(piece, not mover).bit_count())
                    for piece in piece_values)
        feature_score = sum(weight * value
                            for weight, value in zip(_MOVE_WEIGHTS, features(board, move)))
        logits.append(feature_score + 0.35 * score / temperature)

    maximum = max(logits)
    exps = [math.exp(logit - maximum) for logit in logits]
    total = sum(exps)
    ranked = sorted(zip(moves, [value / total for value in exps]),
                    key=lambda item: (-item[1], item[0].uci()))
    top = ranked[:min(k, len(ranked))]
    top_total = sum(probability for _, probability in top)
    renormalized = [(move, probability / top_total) for move, probability in top]
    return [move for move, _ in renormalized], [probability for _, probability in renormalized]


class MistyBelief:
    """Track unique playable worlds consistent with successive referee views.

    Enumerate all successors until the deadline, with uniform reservoir sampling
    over distinct states if the size cap binds. States keep half-move clocks and
    distinguish histories that could yield different repetition results.
    """

    def __init__(self, side: chess.Color, rng: random.Random, *, max_boards: int = 256,
                 start: FowBoard | None = None, coverage: bool = False,
                 opponent_move_limit: int = 8, move_temperature: float = 1.0):
        if max_boards < 1:
            raise ValueError("max_boards must be positive")
        if opponent_move_limit < 1:
            raise ValueError("opponent_move_limit must be positive")
        if not math.isfinite(move_temperature) or move_temperature <= 0:
            raise ValueError("move_temperature must be finite and positive")
        self.side = side
        self.rng = rng
        self.max_boards = max_boards
        self.coverage = coverage
        self.opponent_move_limit = opponent_move_limit
        self.move_temperature = move_temperature
        self._reserve: list[_World] = []
        board = FowBoard() if start is None else start.copy(stack=False)
        self._worlds = [_World(board, Counter({position_key(board): 1}))]
        self._observed = False
        self.truncated = False
        self.last_cap_hit = False
        self.last_deadline_hit = False
        self.last_candidates = 0
        self.reserve_recoveries = 0
        self.last_deferred = False

    @property
    def boards(self) -> tuple[FowBoard, ...]:
        """The retained worlds. Callers copy them before pushing."""
        return tuple(world.board for world in self._worlds)

    @property
    def weights(self) -> tuple[float, ...]:
        """Retained board probabilities, normalized to sum to one."""
        total = sum(world.probability for world in self._worlds)
        if not total:
            return tuple(1.0 / len(self._worlds) for _ in self._worlds) if self._worlds else ()
        return tuple(world.probability / total for world in self._worlds)

    @property
    def depleted(self) -> bool:
        """Whether subsequent turns must rely on the observation-based fallback."""
        return not self._worlds

    def update(self, view: str, own_move: chess.Move | None, *, deadline: float,
               defer_empty_timeout: bool = False) -> bool:
        """Commit worlds at the new observation and report whether it advanced with survivors.

        The first call checks the starting board. Later calls do one ply. Pass
        the known move after a ply of our own, and None after an opponent ply.
        The deadline is absolute on perf_counter. A truncated update retains
        any compatible worlds it found and never exposes outdated boards.
        With deferral enabled, an unfinished scan with no survivors keeps the
        old checkpoint for retry. That checkpoint must not be used for search.
        """
        self.last_cap_hit = False
        self.last_deadline_hit = False
        self.last_candidates = 0
        self.last_deferred = False
        if not self._observed:
            self._observed = True
            if observation(self._worlds[0].board, self.side) != view:
                self._worlds = []
            self.last_candidates = len(self._worlds)
        elif self._worlds:
            reserve = self._reserve
            if self.coverage:
                worlds = self._advance_coverage(view, own_move, deadline)
            else:
                worlds = self._advance(view, own_move, deadline)
            if defer_empty_timeout and not worlds and self.last_deadline_hit:
                self._reserve = reserve
                self.last_deferred = True
                return False
            self._worlds = worlds
        self.truncated |= self.last_cap_hit or self.last_deadline_hit
        return not self.depleted

    def _advance(self, view: str, own_move: chess.Move | None, deadline: float) -> list[_World]:
        """Filter successors by the referee view, then prune by posterior probability."""
        masks = _view_masks(view)
        candidates: dict[tuple, tuple[FowBoard, Counter, float, float]] = {}
        seen: set[tuple] = set()
        for world in self._worlds:
            if time.perf_counter() >= deadline:
                self.last_deadline_hit = True
                break
            board = world.board
            moves = fow_moves(board)
            our_turn = board.turn == self.side
            if our_turn:
                moves = [own_move] if own_move in moves else []
            elif self.opponent_move_limit:
                moves, move_probabilities = opponent_move_probabilities(
                    board, moves, temperature=self.move_temperature,
                    k=self.opponent_move_limit)
            else:
                move_probabilities = [1.0 / len(moves)] * len(moves) if moves else []
            move_weights = {} if our_turn else dict(zip(moves, move_probabilities))
            rights = board.clean_castling_rights()
            for move in moves:
                if time.perf_counter() >= deadline:
                    self.last_deadline_hit = True
                    break
                board.push(move)
                try:
                    if not _matches_visible_pieces(board, masks) or observation(board, self.side) != view:
                        continue
                    key = position_key(board)
                    # Pawn moves, captures and lost castling rights preclude
                    # all positions from before the move from recurring.
                    reset = board.halfmove_clock == 0 or rights != key[2]
                    repetitions = Counter() if reset else world.repetitions.copy()
                    repetitions[key] += 1
                    identity = (key, board.halfmove_clock, frozenset(repetitions.items()))
                    if identity in seen or outcome(board, repetitions) is not None:
                        continue
                    seen.add(identity)
                    move_probability = 1.0 if our_turn else move_weights[move]
                    probability = world.probability * move_probability
                    previous = candidates.get(identity)
                    if previous is None:
                        candidates[identity] = (
                            board.copy(stack=not reset), repetitions, world.prior, probability)
                    else:
                        # Distinct hidden move paths can converge to the same
                        # referee state. Their posterior mass must be pooled.
                        candidates[identity] = (
                            previous[0], previous[1], previous[2], previous[3] + probability)
                finally:
                    board.pop()
            if self.last_deadline_hit:
                break
        self.last_candidates = len(seen)
        ranked = sorted(candidates.values(),
                        key=lambda candidate: (-candidate[3], candidate[0].fen(en_passant="fen")))
        worlds = [_World(child, repetitions, prior, probability)
                  for child, repetitions, prior, probability in ranked[:self.max_boards]]
        self.last_cap_hit = len(ranked) > self.max_boards
        return worlds

    def _advance_coverage(self, view: str, own_move: chess.Move | None,
                          deadline: float) -> list[_World]:
        """Filter one ply, spending slots on distinct positions and retaining a spare beam."""
        masks = _view_masks(view)
        seen: set[tuple] = set()
        heap: list[tuple[float, int, _World]] = []
        limit = max(16, 2 * self.max_boards)
        active_found = False
        for index, world in enumerate(self._worlds + self._reserve):
            if time.perf_counter() >= deadline:
                self.last_deadline_hit = True
                break
            board = world.board
            moves = fow_moves(board)
            our_turn = board.turn == self.side
            if our_turn:
                moves = [own_move] if own_move in moves else []
            else:
                moves, move_probabilities = opponent_move_probabilities(
                    board, moves, temperature=self.move_temperature,
                    k=len(moves))
            move_weights = dict(zip(moves, move_probabilities)) if not our_turn else {}
            rights = board.clean_castling_rights()
            changes = _changed_visible_pieces(board, masks)
            for move in moves:
                if time.perf_counter() >= deadline:
                    self.last_deadline_hit = True
                    break
                if not our_turn and not _can_match(board, move, view, changes):
                    continue
                board.push(move)
                try:
                    if not _matches_visible_pieces(board, masks):
                        continue
                    key = position_key(board)
                    identity = (key, board.halfmove_clock)
                    if identity in seen or observation(board, self.side) != view:
                        continue
                    reset = board.halfmove_clock == 0 or rights != key[2]
                    repetitions = Counter() if reset else world.repetitions.copy()
                    repetitions[key] += 1
                    if outcome(board, repetitions) is not None:
                        continue
                    seen.add(identity)
                    active_found |= index < len(self._worlds)
                    child = board.copy(stack=not reset)
                finally:
                    board.pop()
                # Discount old move evidence. The exploratory term keeps low-prior
                # positions eligible when the sampled opponent plays unusually.
                prior = world.prior
                if not our_turn:
                    score = sum(w * x for w, x in zip(_MOVE_WEIGHTS, features(board, move)) if x)
                    prior = 0.85 * prior + score
                move_probability = 1.0 if our_turn else move_weights[move]
                probability = world.probability * move_probability
                rank = (1.4 * prior + 0.01 * math.log(max(probability, 1e-300))
                        - math.log(-math.log(max(self.rng.random(), 1e-15))))
                entry = (rank, len(seen), _World(child, repetitions, prior, probability))
                if len(heap) < limit:
                    heapq.heappush(heap, entry)
                elif rank > heap[0][0]:
                    heapq.heapreplace(heap, entry)
            if self.last_deadline_hit:
                break
        worlds = [entry[2] for entry in sorted(heap, reverse=True)]
        self.last_candidates = len(seen)
        self.last_cap_hit = len(seen) > self.max_boards
        self.reserve_recoveries += bool(worlds) and not active_found
        if len(worlds) > self.max_boards and self.max_boards == 1:
            active_index = 1
            active = worlds[active_index:active_index + self.max_boards]
            self._reserve = [world for index, world in enumerate(worlds) if index != active_index]
        else:
            active = worlds[:self.max_boards]
            self._reserve = worlds[self.max_boards:]
        return active
