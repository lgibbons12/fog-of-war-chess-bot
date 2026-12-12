"""Bounded four-ply endgame search over observation-consistent worlds."""
from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass
from time import perf_counter

import chess

from bot.agents.hidden_safety_agent import HiddenSafetyAgent
from referee import FowBoard, fow_moves, observation, outcome

VALUES = (0, 100, 320, 330, 500, 900, 0)
WIN = 20_000


@dataclass(frozen=True)
class EndgameSettings:
    worlds: int = 4
    roots: int = 5
    replies: int = 4
    margin: int = 25
    seconds: float = 3.0


def material(board: FowBoard, side: chess.Color) -> int:
    return sum(VALUES[t] * (len(board.pieces(t, side)) - len(board.pieces(t, not side)))
               for t in chess.PIECE_TYPES)


def score(board: FowBoard, side: chess.Color) -> int:
    """Score material, safe pawn progress and king confinement on a hypothetical board."""
    value = material(board, side)
    for color, sign in ((side, 1), (not side, -1)):
        for sq in board.pieces(chess.PAWN, color):
            advance = chess.square_rank(sq) if color else 7 - chess.square_rank(sq)
            value += sign * 4 * advance * advance
        king = board.king(color)
        if king is not None:
            exits = sum(not board.is_attacked_by(not color, sq)
                        for sq in chess.SquareSet(chess.BB_KING_ATTACKS[king]
                                                  & ~board.occupied_co[color]))
            value += sign * exits * (7 if sign * value < 0 else 3)
    return value


def terminal(board: FowBoard, side: chess.Color) -> int | None:
    result = outcome(board, Counter())
    if result is None:
        return None
    if result[0] == "1/2-1/2":
        return 0
    return WIN if (result[0] == "1-0") == side else -WIN


def diverse_worlds(boards: list[FowBoard], side: chess.Color, limit: int) -> list[FowBoard]:
    """Keep distinct enemy king and heavy-piece placements before filling with other boards."""
    buckets = {}
    for board in boards:
        enemy = board.occupied_co[not side]
        key = (board.king(not side), (board.rooks | board.queens) & enemy,
               int(board.attackers(not side, board.king(side))), enemy & board.pawns)
        previous = buckets.get(key)
        if previous is None or material(board, side) < material(previous, side):
            buckets[key] = board
    chosen = list(buckets.values())[:limit]
    if len(chosen) < limit:
        extra = [b for b in boards if b not in chosen]
        chosen.extend(extra[:limit - len(chosen)])
    return chosen


class SearchExpired(Exception):
    pass


class FogEndgameSearch:
    """Evaluate root moves with a shared second move for identical observation histories."""

    def __init__(self, side: chess.Color, settings: EndgameSettings, deadline: float):
        self.side = side
        self.settings = settings
        self.deadline = deadline
        self.leaves: dict[str, int] = {}

    def check_time(self) -> None:
        if perf_counter() >= self.deadline:
            raise SearchExpired

    def quick(self, board: FowBoard) -> int:
        end = terminal(board, self.side)
        return end if end is not None else score(board, self.side)

    def opponent_turn(self, board: FowBoard, retain: int | None) -> list[tuple[int, FowBoard]]:
        """Rank legal replies on the candidate board, assuming a tactically capable opponent."""
        result = []
        for move in fow_moves(board):
            self.check_time()
            board.push(move)
            try:
                value = self.quick(board)
                if value < WIN:
                    result.append((value, board.copy(stack=False)))
            finally:
                board.pop()
        return sorted(result, key=lambda row: row[0])[:retain]

    def after_response(self, board: FowBoard) -> int:
        key = board.fen(en_passant="fen")
        if key not in self.leaves:
            end = terminal(board, self.side)
            replies = self.opponent_turn(board, 1) if end is None else []
            self.leaves[key] = end if end is not None else replies[0][0] if replies else WIN
        return self.leaves[key]

    def shared_response(self, boards: list[FowBoard]) -> int:
        """Choose one legal response for all worlds with this observation history."""
        moves = set(fow_moves(boards[0]))
        for board in boards[1:]:
            moves.intersection_update(fow_moves(board))
        ranked = []
        for move in sorted(moves, key=chess.Move.uci):
            self.check_time()
            ranked.append((self.one_ply(boards, move), move))
        ranked.sort(key=lambda pair: pair[0], reverse=True)
        best = -WIN
        for estimate, move in ranked[:self.settings.roots]:
            if estimate == -WIN:
                break
            values = []
            for board in boards:
                board.push(move)
                try:
                    values.append(self.after_response(board))
                finally:
                    board.pop()
                if values[-1] <= best:
                    break
            best = max(best, min(values))
        return best

    def one_ply(self, boards: list[FowBoard], move: chess.Move) -> int:
        values = []
        for board in boards:
            if not board.is_pseudo_legal(move):
                return -WIN
            board.push(move)
            try:
                values.append(self.quick(board))
            finally:
                board.pop()
        return min(values)

    def root(self, boards: list[FowBoard], move: chess.Move) -> int:
        groups = defaultdict(list)
        bounds = []
        selected_views = set()
        for original in boards:
            if not original.is_pseudo_legal(move):
                return -WIN
            board = original.copy(stack=False)
            board.push(move)
            end = terminal(board, self.side)
            if end == -WIN:
                return -WIN
            if end is not None:
                bounds.append(end)
                continue
            seen_after_own = observation(board, self.side)
            replies = self.opponent_turn(board, None)
            if not replies:
                bounds.append(WIN)
            for index, (value, after) in enumerate(replies):
                if abs(value) == WIN or after.halfmove_clock >= 100:
                    if index < self.settings.replies:
                        bounds.append(value)
                else:
                    self.check_time()
                    key = seen_after_own, observation(after, self.side)
                    groups[key].append(after)
                    if index < self.settings.replies:
                        selected_views.add(key)
        # Every reply compatible with a searched view belongs to the same group,
        # even if that reply did not rank among its world's most dangerous moves.
        for key, group in groups.items():
            if -WIN in bounds:
                break
            if key in selected_views:
                bounds.append(self.shared_response(group))
        return min(bounds, default=-WIN)

    def choose(self, boards: list[FowBoard], moves: list[chess.Move],
               baseline: chess.Move, repeats: dict | None = None) -> tuple[chess.Move, dict]:
        settings = self.settings
        immediate = {move: self.one_ply(boards, move) for move in moves}
        ranked = sorted(moves, key=immediate.__getitem__, reverse=True)
        candidates = [baseline] + [m for m in ranked if m != baseline][:settings.roots - 1]
        scores = {}
        try:
            for move in candidates:
                self.check_time()
                value = self.root(boards, move)
                if repeats is not None and 0 < value < WIN:
                    value -= 35 * repeats.get(move, 0)
                    if repeats.get(move, 0) >= 2:
                        value = max(0, value - 100)
                scores[move] = value
        except SearchExpired:
            pass
        best = max(scores, key=lambda m: (scores[m], immediate[m])) if scores else baseline
        if (best != baseline and scores[best] < scores[baseline] + settings.margin
                and not (immediate[baseline] == -WIN and immediate[best] > -WIN)):
            best = baseline
        return best, {"completed": len(scores), "scores": {m.uci(): v for m, v in scores.items()}}


class FogEndgameAgent(HiddenSafetyAgent):
    """Extend v16's existing choice on sparse, clock-healthy endings."""

    settings = EndgameSettings(worlds=2, roots=4, replies=3)

    def _belief_move(self, view: str, moves: list[chess.Move], remaining: float,
                     deadline: float) -> tuple[chess.Move | None, str]:
        baseline, how = super()._belief_move(view, moves, remaining, deadline)
        if (baseline is None or how == "book" or remaining < 90.0 or len(moves) < 2
                or sum(c not in "?-" and c.isupper() == self.side for c in view) > 8):
            return baseline, how
        started = perf_counter()
        pool = [FowBoard(b.fen(en_passant="fen")) for b in self._boards(48)]
        if not pool or any(chess.popcount(b.occupied_co[not self.side]) > 8 for b in pool):
            return baseline, how
        worlds = diverse_worlds(pool, self.side, self.settings.worlds)
        repeats = {move: self._repeats(worlds[0], move) for move in moves}
        search = FogEndgameSearch(self.side, self.settings, started + self.settings.seconds)
        move, info = search.choose(worlds, moves, baseline, repeats)
        rejected = False
        if move != baseline:
            risk = self._risk_many(self._boards(2048), [baseline, move])
            rejected = risk[move][0] > risk[baseline][0]
            if rejected:
                move = baseline
        self.stats["fog_endgame"] = dict(info, seconds=perf_counter() - started, rejected=rejected,
                                         worlds=len(worlds), baseline=baseline.uci())
        return move, how
