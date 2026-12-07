"""Offline replay tendencies used only at hypothetical opponent decisions."""
from __future__ import annotations

from dataclasses import dataclass
import json
import math
from pathlib import Path
from typing import Sequence

import chess

from bot.safety import apply_move, king_safety, material_score
from referee import FowBoard, observation

BUNDLED_PROFILE = Path(__file__).with_suffix(".json")


def reply_buckets(board: FowBoard, moves: Sequence[chess.Move]) -> tuple[tuple[bool, bool], ...]:
    """Classify visible king safety and profitable captures from the mover's view."""
    side = board.turn
    view = observation(board, side)
    labels = []
    for move in moves:
        cells = apply_move(view, move, side)
        safe = not king_safety(cells, side).known_loss
        capture = view[move.to_square] != "-" or board.is_en_passant(move)
        profitable = safe and capture and material_score(view, cells, move, side) >= 30
        labels.append((safe, profitable))
    return tuple(labels)


@dataclass(frozen=True)
class ScoutProfile:
    """Probability of taking a visibly safe reply when both types are available."""

    reply_safety: float
    positions: int
    capture_take: float
    capture_positions: int
    source: str

    def weights(self, board: FowBoard, moves: Sequence[chess.Move]) -> dict[chess.Move, float]:
        """Distribute probability within each observable class and abstain on forced choices."""
        if len(moves) < 2:
            return {}
        labels = reply_buckets(board, moves)
        safe_count = sum(safe for safe, _ in labels)
        capture_count = sum(capture for _, capture in labels)
        mixed_safety = self.positions > 0 and 0 < safe_count < len(moves)
        mixed_capture = self.capture_positions > 0 and 0 < capture_count < safe_count
        if not (mixed_safety or mixed_capture):
            return {}
        safe_mass = self.reply_safety if mixed_safety else safe_count / len(moves)
        if mixed_capture:
            capture_weight = safe_mass * self.capture_take / capture_count
            quiet_weight = safe_mass * (1.0 - self.capture_take) / (safe_count - capture_count)
        else:
            quiet_weight = capture_weight = safe_mass / safe_count
        unsafe_weight = (1.0 - safe_mass) / max(1, len(moves) - safe_count)
        weights = {}
        for move, (safe, capture) in zip(moves, labels):
            weights[move] = (capture_weight if capture else quiet_weight) if safe else unsafe_weight
        return weights


def load_profile(path: Path | None = None, team: str | None = None,
                 version: str | None = None) -> ScoutProfile | None:
    """Load the pooled or explicitly selected version's pre-match statistics."""
    if version is not None and team is None:
        raise ValueError("an opponent version requires an opponent team ID")
    if path is None and not BUNDLED_PROFILE.is_file():
        return None
    data = json.loads((path or BUNDLED_PROFILE).read_text(encoding="utf-8"))
    if data["schema_version"] != 1:
        raise ValueError("unsupported scout profile schema")
    pooled = data["pooled"]
    source, safety_stats, capture_stats = "pooled", pooled, pooled
    if team is not None and version is not None:
        team_stats = data["teams"].get(team, {})
        version_stats = team_stats.get("versions", {}).get(version, {})
        if version_stats.get("positions", 0) > 0:
            safety_stats = version_stats
        if version_stats.get("capture_positions", 0) > 0:
            capture_stats = version_stats
        if safety_stats is version_stats or capture_stats is version_stats:
            source = f"{team}/{version}"
    safety, positions = safety_stats["reply_safety"], safety_stats["positions"]
    capture = capture_stats.get("capture_take", 0.5)
    capture_positions = capture_stats.get("capture_positions", 0)
    for probability, count in ((safety, positions), (capture, capture_positions)):
        if not math.isfinite(probability) or not 0 <= probability <= 1 or type(count) is not int or count < 0:
            raise ValueError("invalid scout profile statistics")
    if positions or capture_positions:
        return ScoutProfile(float(safety), positions, float(capture), capture_positions, source)
    return None
