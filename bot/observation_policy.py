"""A learned legal-move policy using only the mover's fog view and own actions."""
from __future__ import annotations

import gzip
import json
from math import exp
from pathlib import Path

import chess

from referee import observation


def move_key(move: chess.Move, side: chess.Color) -> str:
    """Express moves from the mover's side of the board."""
    if side == chess.WHITE:
        return move.uci()
    return chess.Move(chess.square_mirror(move.from_square), chess.square_mirror(move.to_square),
                      promotion=move.promotion).uci()


def move_features(view: str, previous_view: str, side: chess.Color, ply: int, recent: tuple[str, ...],
                  move: chess.Move, board: chess.Board | None = None) -> tuple[str, ...]:
    """Extract choice features from the mover's visible squares and recent own moves."""
    source, target = move.from_square, move.to_square
    piece, occupant = view[source].lower(), view[target].lower()
    key = move_key(move, side)
    turn = ply // 2
    phase = "opening" if turn < 10 else "middle" if turn < 30 else "late"
    capture = occupant if occupant.isalpha() else "-"
    forward = int(key[3]) - int(key[1])
    features = [
        f"move:{key}", f"to:{piece}:{key[2:4]}", f"capture:{capture}",
        f"capture_piece:{piece}:{capture}", f"phase_piece:{phase}:{piece}",
        f"phase_step:{phase}:{piece}:{forward}", f"phase_move:{phase}:{key}",
    ]
    if turn < 10:
        features.extend((f"opening_ply:{turn}:{key}", f"opening_to:{turn}:{piece}:{key[2:4]}"))
    previous_target = previous_view[target].lower()
    if previous_target != occupant:
        features.append(f"target_change:{piece}:{previous_target}:{occupant}")
    if recent:
        last_square = chess.parse_square(recent[-1][2:4])
        last_square = last_square if side == chess.WHITE else chess.square_mirror(last_square)
        if previous_view[last_square] != view[last_square]:
            features.append(f"last_destination_change:{piece}:{key[2:4]}:{view[last_square].lower()}")
        features.append(f"last_move:{recent[-1]}:{key}")
        if len(recent) == 2 and turn < 12:
            features.append(f"last_two:{recent[0]}:{recent[1]}:{key}")
    if move.promotion:
        features.append(f"promotion:{move.promotion}")
    if piece == "p" and occupant == "-" and chess.square_file(source) != chess.square_file(target):
        features.append("en_passant")
    if board is not None:
        source_name = chess.square_name(source)
        target_name = chess.square_name(target)
        features.extend((
            f"source:{piece}:{source_name}",
            f"target_square:{piece}:{target_name}",
            f"rank:{piece}:{chess.square_rank(target)}",
            f"file:{piece}:{chess.square_file(target)}",
            f"castle:{chess.square_name(source)}:{chess.square_name(target)}" if board.is_castling(move)
            else f"castle:none:{piece}:{target_name}",
            f"en_passant_move:{board.is_en_passant(move)}",
            f"capture_move:{board.is_capture(move)}",
            f"check:{board.gives_check(move)}",
        ))
        if piece in ("n", "b", "r", "q", "k"):
            center_distance = (abs(chess.square_file(target) - 3.5)
                               + abs(chess.square_rank(target) - 3.5))
            features.append(f"piece_distance_from_center:{piece}:{int(center_distance)}")
    return tuple(features)


class ObservationPolicy:
    """Conditional softmax scores with a small uniform component for unseen play."""

    def __init__(self, coefficients: dict[str, float], uniform_mass: float = 0.05):
        if not 0 <= uniform_mass <= 1:
            raise ValueError("uniform_mass must be in [0, 1]")
        self.coefficients = coefficients
        self.uniform_mass = uniform_mass

    @classmethod
    def load(cls, path: Path) -> ObservationPolicy:
        """Load the versioned model produced by the replay trainer."""
        data = json.loads(gzip.decompress(Path(path).read_bytes()))
        if data["version"] != 2:
            raise ValueError("Unsupported observation policy version")
        return cls(data["coefficients"], data["uniform_mass"])

    def probabilities(self, view: str, previous_view: str, side: chess.Color, ply: int,
                      recent: tuple[str, ...],
                      moves: list[chess.Move], board: chess.Board | None = None) -> list[float]:
        """Return probabilities in legal-menu order for one information state."""
        if not moves:
            return []
        lookup = self.coefficients.get
        logits = [sum(lookup(feature, 0.0) for feature in move_features(view, previous_view, side, ply, recent, move, board))
                  for move in moves]
        offset = max(logits)
        weights = [exp(logit - offset) for logit in logits]
        total = sum(weights)
        floor = self.uniform_mass / len(moves)
        return [(1 - self.uniform_mass) * weight / total + floor for weight in weights]

    def weights(self, board: chess.Board, moves: list[chess.Move]) -> list[float]:
        """Project a hypothetical board onto the mover's information before scoring."""
        side = board.turn
        history = board.move_stack
        recent = tuple(move_key(history[index], side) for index in (-4, -2) if len(history) >= -index)
        view = observation(board, side)
        previous_view = view
        if history:
            previous = board.copy(stack=1)
            previous.pop()
            previous_view = observation(previous, side)
        return self.probabilities(view, previous_view, side, board.ply(), recent, moves, board)
