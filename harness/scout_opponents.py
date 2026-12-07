"""Build and evaluate a visible king-safety profile from completed arena replays."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from dataclasses import dataclass
import json
import math
from pathlib import Path
import random
from typing import Sequence

import chess

from bot.misty_scout import reply_buckets
from bot.safety import king_safety
from harness.arena_data import Game, iter_positions, load_replays, split_by_time
from referee import fow_moves, observation

TEAM_PRIOR_POSITIONS = 24
MODELS = ("uniform_moves", "pooled", "team_version")
VALUABLE_TARGETS = {chess.KNIGHT, chess.BISHOP, chess.ROOK, chess.QUEEN}


@dataclass(frozen=True)
class Decision:
    """One played move, with visible alternatives and referee-only diagnostics."""

    game_id: str
    team_id: str | None
    name: str
    version: int | None
    move_count: int
    visible_safe_count: int
    visible_capture_count: int
    visibly_safe_reply: bool
    visibly_profitable_capture: bool
    threat_at_start: str
    unrecognized_loss: bool
    safe_alternative: bool
    free_capture: bool
    took_free_capture: bool

    @property
    def has_choice(self) -> bool:
        return 0 < self.visible_safe_count < self.move_count

    @property
    def has_capture_choice(self) -> bool:
        return self.visibly_safe_reply and 0 < self.visible_capture_count < self.visible_safe_count


def decisions(game: Game) -> list[Decision]:
    """Extract replay positions without changing any board retained by the iterator."""
    rows = []
    for board, actual, _ in iter_positions(game):
        us = board.turn
        team_id, name, version = ((game.white_id, game.white, game.white_version) if us
                                  else (game.black_id, game.black, game.black_version))
        moves = fow_moves(board)
        if actual not in moves:
            raise ValueError(f"illegal replay move {actual.uci()} at ply {board.ply()}")
        actual_index = moves.index(actual)
        buckets = reply_buckets(board, moves)
        visible, captured = buckets[actual_index]
        threat = "none"
        if board.is_attacked_by(not us, board.king(us)):
            view = observation(board, us)
            threat = "visible" if king_safety(list(view), us).known_loss else "unrecognized"

        safe_moves, free_captures = set(), set()
        for move in moves:
            valuable_target = board.piece_type_at(move.to_square) in VALUABLE_TARGETS
            board.push(move)
            try:
                if not board.is_attacked_by(board.turn, board.king(us)):
                    safe_moves.add(move)
                    if valuable_target and not board.is_attacked_by(board.turn, move.to_square):
                        free_captures.add(move)
            finally:
                board.pop()
        rows.append(Decision(
            game.id, team_id, name, version, len(moves), sum(safe for safe, _ in buckets),
            sum(safe and capture for safe, capture in buckets), visible, captured,
            threat, visible and actual not in safe_moves,
            bool(safe_moves), bool(free_captures), actual in free_captures,
        ))
    return rows


def summarize(rows: Sequence[Decision]) -> dict:
    """Keep denominators explicit for every reported opportunity."""
    choices = [row for row in rows if row.has_choice]
    capture_choices = [row for row in rows if row.has_capture_choice]
    threat_summary: dict[str, Counter] = defaultdict(Counter)
    for row in choices:
        threat_summary[row.threat_at_start]["positions"] += 1
        threat_summary[row.threat_at_start]["visibly_unsafe_replies"] += not row.visibly_safe_reply
    return {
        "games": len({row.game_id for row in rows}),
        "moves": len(rows),
        "positions": len(choices),
        "visibly_unsafe_replies": sum(not row.visibly_safe_reply for row in choices),
        "capture_positions": len(capture_choices),
        "visible_capture_takes": sum(row.visibly_profitable_capture for row in capture_choices),
        "choices_by_initial_king_threat": dict(threat_summary),
        "unrecognized_king_exposures": sum(row.unrecognized_loss for row in rows),
        "avoidable_unrecognized_king_exposures": sum(
            row.unrecognized_loss and row.safe_alternative for row in rows
        ),
        "free_capture_opportunities": sum(row.free_capture for row in rows),
        "free_captures_passed": sum(row.free_capture and not row.took_free_capture for row in rows),
    }


def fit_profile(rows: Sequence[Decision]) -> dict:
    """Fit the pooled rate, then shrink each played version toward that rate."""
    aggregate = summarize(rows)
    successes = aggregate["positions"] - aggregate["visibly_unsafe_replies"]
    pooled = (successes + 1) / (aggregate["positions"] + 2)
    pooled_capture = (aggregate["visible_capture_takes"] + 1) / (aggregate["capture_positions"] + 2)
    by_version: dict[tuple[str, int], list[Decision]] = defaultdict(list)
    for row in rows:
        if row.team_id is not None and row.version is not None:
            by_version[row.team_id, row.version].append(row)
    teams: dict[str, dict] = {}
    for (team_id, version), played in by_version.items():
        team = teams.setdefault(team_id, {"name": played[-1].name, "versions": {}})
        summary = summarize(played)
        n = summary["positions"]
        successes = n - summary["visibly_unsafe_replies"]
        capture_n = summary["capture_positions"]
        team["versions"][str(version)] = {
            "positions": n,
            "reply_safety": (successes + TEAM_PRIOR_POSITIONS * pooled) / (n + TEAM_PRIOR_POSITIONS),
            "capture_positions": capture_n,
            "capture_take": (summary["visible_capture_takes"] + TEAM_PRIOR_POSITIONS * pooled_capture)
            / (capture_n + TEAM_PRIOR_POSITIONS),
        }
    return {
        "schema_version": 1,
        "pooled": {
            "positions": aggregate["positions"], "reply_safety": pooled,
            "capture_positions": aggregate["capture_positions"], "capture_take": pooled_capture,
        },
        "teams": teams,
    }


def evaluate(rows: Sequence[Decision], profile: dict, *, capture: bool = False) -> dict:
    """Evaluate every model on the same binary choices in the unseen games."""
    totals: dict[str, Counter] = {model: Counter() for model in MODELS}
    game_deltas: dict[str, list[float]] = defaultdict(list)
    n = known = distinct = 0
    rate_key, support_key = ("capture_take", "capture_positions") if capture else ("reply_safety", "positions")
    pooled = profile["pooled"][rate_key]
    for row in rows:
        if capture:
            if not row.has_capture_choice:
                continue
            actual = row.visibly_profitable_capture
            uniform = row.visible_capture_count / row.visible_safe_count
        else:
            if not row.has_choice:
                continue
            actual = row.visibly_safe_reply
            uniform = row.visible_safe_count / row.move_count
        n += 1
        versions = profile["teams"].get(row.team_id, {}).get("versions", {})
        version = versions.get(str(row.version))
        known += bool(version and version[support_key])
        personal = version[rate_key] if version and version[support_key] else pooled
        distinct += personal != pooled
        probabilities = (uniform, pooled, personal)
        for model, probability in zip(MODELS, probabilities):
            success_probability = probability if actual else 1 - probability
            totals[model]["log_loss"] -= math.log(success_probability)
            totals[model]["brier"] += (probability - actual) ** 2
        game_deltas[row.game_id].append((personal - actual) ** 2 - (pooled - actual) ** 2)
    ci = None
    if len(game_deltas) >= 2:
        rng = random.Random(0)
        games = [(sum(deltas), len(deltas)) for deltas in game_deltas.values()]
        replicates = []
        for _ in range(1000):
            selected = rng.choices(games, k=len(games))
            replicates.append(sum(delta for delta, _ in selected) / sum(size for _, size in selected))
        replicates.sort()
        ci = [replicates[25], replicates[974]]
    return {
        "positions": n,
        "games_with_choices": len(game_deltas),
        "positions_with_version_support": known,
        "positions_with_distinct_version_rate": distinct,
        "scores": {model: {k: v / n for k, v in totals[model].items()} for model in MODELS} if n else {},
        "team_minus_pooled_brier_95_percent_game_bootstrap": ci,
    }


def main() -> None:
    """Write a compact runtime profile and a diagnostic report from cached files."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, action="append", required=True,
                        help="cached replay directory, repeatable")
    parser.add_argument("--out", type=Path, required=True, help="runtime profile JSON")
    parser.add_argument("--report", type=Path, required=True, help="diagnostic JSON")
    args = parser.parse_args()
    by_id: dict[str, Game] = {}
    skipped = {}
    for directory in args.data:
        games, errors = load_replays(directory)
        by_id.update((game.id, game) for game in games)
        skipped.update((str(directory / name), error) for name, error in errors.items()
                       if name != "manifest.json")
    accepted, rows = [], {}
    for game in by_id.values():
        try:
            rows[game.id] = decisions(game)
        except ValueError as error:
            skipped[game.id] = str(error)
        else:
            accepted.append(game)
    train, held_out = split_by_time(accepted)
    train_rows = [row for game in train for row in rows[game.id]]
    if not any(row.has_choice for row in train_rows):
        parser.error("no mixed visible-safety reply choices in the training replays")
    test_rows = [row for game in held_out for row in rows[game.id]]
    profile = fit_profile(train_rows)
    all_rows = train_rows + test_rows
    grouped = defaultdict(list)
    for row in all_rows:
        grouped[row.team_id, row.version].append(row)
    report = {
        "train_game_ids": [game.id for game in train],
        "held_out_game_ids": [game.id for game in held_out],
        "train_cutoff": train[-1].created_at,
        "skipped": skipped,
        "all_replays": summarize(all_rows),
        "by_team_version": [
            {"team_id": key[0], "name": team_rows[-1].name, "version": key[1], **summarize(team_rows)}
            for key, team_rows in grouped.items()
        ],
        "holdout": {"reply_safety": evaluate(test_rows, profile),
                    "capture_take": evaluate(test_rows, profile, capture=True)},
    }
    for output, value in ((args.out, profile), (args.report, report)):
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n")
    print(f"{len(train)} training games, {len(held_out)} held-out games, {len(skipped)} skipped")
    print(f"Pooled reply safety {profile['pooled']['reply_safety']:.4f} "
          f"on {profile['pooled']['positions']} eligible replies")
    print(f"Pooled capture take {profile['pooled']['capture_take']:.4f} "
          f"on {profile['pooled']['capture_positions']} eligible replies")
    print(json.dumps(report["holdout"], indent=2))


if __name__ == "__main__":
    main()
