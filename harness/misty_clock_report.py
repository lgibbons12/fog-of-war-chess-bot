"""Measure phase-clock decisions in matches and paired observation replays."""
from __future__ import annotations

import argparse
from collections import defaultdict
from functools import partial
import json
import math
from multiprocessing import Pool
from pathlib import Path
from statistics import mean, median
from typing import Sequence

import chess

from harness.arena_data import NORMAL_REASONS, board_string
from harness.misty_compare import compare_replay, load_sample, write_records
from referee import FowBoard, fow_moves, observation

DECISION_FIELDS = (
    "remaining", "budget_seconds", "decision_seconds", "belief_seconds", "belief_worlds",
    "belief_depleted", "belief_truncated", "search_worlds", "search_depth", "search_expansions",
    "search_root_replies", "search_root_continuations", "search_root_counter_replies",
    "search_timed_out", "clock_phase", "clock_priority", "clock_credit_seconds",
    "belief_budget_seconds", "belief_backlog", "belief_fresh", "truth_retained",
    "truth_sampled", "avoidable_king_exposure", "legal_selection",
)


def ply_band(ply: int) -> str:
    """Set common move-number bands even when an archived bot has no phase telemetry."""
    if ply < 16:
        return "plies_0_15"
    if ply < 48:
        return "plies_16_47"
    return "plies_48_plus"


def read_matches(paths: Sequence[Path], variant: str) -> list[dict]:
    """Extract one compact row per selected mover from color-swapped harness replays."""
    rows = []
    for directory in paths:
        for path in sorted(directory.rglob("pair*.json")):
            replay = json.loads(path.read_text())
            for ply, frame in enumerate(replay["frames"][1:]):
                color = "white" if ply % 2 == 0 else "black"
                if replay[color] != variant:
                    continue
                decision = frame.get("decision") or {}
                if "budget_seconds" not in decision:
                    continue
                other = "black" if color == "white" else "white"
                rows.append({
                    "variant": variant, "opponent": replay[other], "side": color, "ply": ply,
                    "game": f"{directory.name}/{path.parent.name}/{path.stem}",
                    "termination": replay["reason"], "think_seconds": frame["thinkSeconds"],
                    **{key: decision[key] for key in DECISION_FIELDS if key in decision},
                })
    return rows


def metrics(rows: Sequence[dict]) -> dict:
    """Give every phase its own sample count, time, and search and coverage denominators."""
    time_used = sorted(row["think_seconds"] for row in rows)
    searched = [row for row in rows if row["search_depth"] > 0]
    summary = {
        "moves": len(rows), "games": len({row["game"] for row in rows}),
        "mean_budget_ms": 1000 * mean(row["budget_seconds"] for row in rows),
        "mean_think_ms": 1000 * mean(time_used),
        "median_think_ms": 1000 * median(time_used),
        "p95_think_ms": 1000 * time_used[math.ceil(0.95 * len(time_used)) - 1],
        "max_think_ms": 1000 * time_used[-1],
        "min_clock_seconds": min(row["remaining"] for row in rows),
        "mean_belief_ms": 1000 * mean(row["belief_seconds"] for row in rows),
        "median_belief_worlds": median(row["belief_worlds"] for row in rows),
        "depleted": sum(row["belief_depleted"] for row in rows),
        "searched": len(searched),
        "mean_completed_depth": mean(row["search_depth"] for row in rows),
        "mean_expansions": mean(row["search_expansions"] for row in rows),
    }
    for name in ("search_depth", "search_root_replies", "search_root_continuations",
                 "search_root_counter_replies"):
        values = [row[name] for row in searched if name in row]
        if values:
            summary[f"median_{name}_when_searched"] = median(values)
    for name in ("belief_fresh", "truth_retained", "truth_sampled", "avoidable_king_exposure"):
        values = [row[name] for row in rows if name in row]
        if values:
            summary[name] = sum(values)
    allowances = [row["belief_budget_seconds"] for row in rows if "belief_budget_seconds" in row]
    if allowances:
        summary["mean_belief_budget_ms"] = 1000 * mean(allowances)
    return summary


def summarize(rows: Sequence[dict]) -> dict:
    """Separate common ply bands from any actual clock phase labels."""
    bands, phases, priorities = defaultdict(list), defaultdict(list), defaultdict(list)
    for row in rows:
        bands[ply_band(row["ply"])].append(row)
        if "clock_phase" in row:
            phases[row["clock_phase"]].append(row)
        if "clock_priority" in row:
            priorities[row["clock_priority"]].append(row)
    return {
        "all": metrics(rows),
        "by_ply_band": {key: metrics(group) for key, group in bands.items()},
        "by_clock_phase": {key: metrics(group) for key, group in phases.items()},
        "by_clock_priority": {key: metrics(group) for key, group in priorities.items()},
    }


def run_replays(replays: list[dict], variants: Sequence[str], *, plies: int, seed: int,
                workers: int, fixed_budgets: dict[str, float] | None = None) -> list[dict]:
    """Replay both colors using archived views and clocks with no live position inputs."""
    run = partial(compare_replay, names=variants, budget=None, max_plies=plies, seed=seed,
                  collect_snapshots=False, fixed_budgets=fixed_budgets)
    if workers > 1:
        with Pool(workers) as pool:
            batches = pool.map(run, replays)
    else:
        batches = list(map(run, replays))
    return [
        {key: row[key] for key in ("game", "ply", "variant", "side", *DECISION_FIELDS) if key in row}
        | {"think_seconds": row["decision_seconds"]}
        for batch, _ in batches for row in batch
    ]


def equal_cost(args: argparse.Namespace) -> dict:
    """Estimate a constant deadline on calibration games and test its realized cost on disjoint games."""
    calibration = load_sample(args.report, args.data, args.game_offset, args.calibration_games)
    holdout = load_sample(args.report, args.data, args.game_offset + args.calibration_games, args.games)
    baseline_limit = args.reference_budget
    candidate, baseline = args.candidate, args.baseline
    probe_limits = (baseline_limit * 0.6, baseline_limit * 1.5)
    phases = run_replays(calibration, (candidate, baseline), plies=args.plies,
                         seed=args.seed, workers=args.workers, fixed_budgets={baseline: probe_limits[0]})
    later = run_replays(calibration, (baseline,), plies=args.plies, seed=args.seed,
                        workers=args.workers, fixed_budgets={baseline: probe_limits[1]})
    calibrated = [row for row in phases if row["variant"] == candidate]
    costs = [mean(row["think_seconds"] for row in group if row["variant"] == baseline)
             for group in (phases, later)]
    target = mean(row["think_seconds"] for row in calibrated)
    slope = (costs[1] - costs[0]) / (probe_limits[1] - probe_limits[0])
    if slope <= 0:
        raise ValueError("fixed-time probes did not measure a positive cost slope")
    matched_limit = min(0.9, max(0.01, probe_limits[0] + (target - costs[0]) / slope))

    print(f"Calibration mean {target*1000:.1f} ms, fixed probes {costs[0]*1000:.1f}/{costs[1]*1000:.1f} ms, "
          f"matched target {matched_limit*1000:.1f} ms", flush=True)
    held_rows = run_replays(holdout, (candidate, baseline), plies=args.plies, seed=args.seed,
                            workers=args.workers, fixed_budgets={baseline: matched_limit})
    write_records(args.out / "equal-cost-calibration.jsonl.gz", [
        {**row, "probe": f"{probe_limits[0]:.6f}" if row["variant"] == baseline else "adaptive"}
        for row in phases
    ] + [{**row, "probe": f"{probe_limits[1]:.6f}"} for row in later])
    write_records(args.out / "equal-cost-holdout.jsonl.gz", held_rows)
    by_variant = {name: summarize([row for row in held_rows if row["variant"] == name])
                  for name in (baseline, candidate)}
    measured_delta = by_variant[candidate]["all"]["mean_think_ms"] - by_variant[baseline]["all"]["mean_think_ms"]
    return {
        "calibration_games": [game["id"] for game in calibration],
        "held_out_games": [game["id"] for game in holdout],
        "calibration_candidate_mean_ms": 1000 * target,
        "calibration_reference_limits_ms": [1000 * value for value in probe_limits],
        "calibration_reference_means_ms": [1000 * value for value in costs],
        "matched_reference_limit_ms": 1000 * matched_limit,
        "holdout_replayed_mean_difference_ms": measured_delta,
        "variants": by_variant,
    }


def check_short_clock(path: Path, side: str) -> dict:
    """Verify an official subprocess game and recover charged move times from its clocks."""
    replay = json.loads(path.read_text())
    board = FowBoard()
    index = 0 if side == "white" else 1
    control = replay["timeControl"]
    clocks, charges = [], []
    for ply, frame in enumerate(replay["frames"]):
        if ply:
            move = chess.Move.from_uci(frame["move"])
            if move not in fow_moves(board):
                raise ValueError(f"{path} ply {ply}: referee-illegal move {move.uci()}")
            if (ply - 1) % 2 == index:
                before = replay["frames"][ply - 1]["clocks"][index]
                clocks.append(before)
                charges.append(before + control["incrementSeconds"] - frame["clocks"][index])
            board.push(move)
        if (board_string(board) != frame["board"]
                or observation(board, chess.WHITE) != frame["white"]
                or observation(board, chess.BLACK) != frame["black"]):
            raise ValueError(f"{path} ply {ply}: referee frame does not reconstruct")
    if not clocks:
        raise ValueError(f"{path}: no completed moves for {side}")
    return {
        "path": str(path), "side": side, "plies": len(replay["frames"]) - 1,
        "moves": len(clocks), "verified_legal": True, "time_control": control,
        "result": replay["result"], "reason": replay["reason"], "failed_side": replay.get("failedSide"),
        "normal_termination": replay["reason"] in NORMAL_REASONS and "failedSide" not in replay,
        "minimum_pre_move_clock_ms": 1000 * min(clocks),
        "maximum_charged_think_ms": 1000 * max(charges),
        "final_clock_ms": 1000 * replay["frames"][-1]["clocks"][index],
    }


def main() -> None:
    """Write telemetry outside submitted code."""
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest="mode", required=True)
    matches = modes.add_parser("matches")
    matches.add_argument("variant")
    matches.add_argument("paths", type=Path, nargs="+")
    matches.add_argument("--out", type=Path, required=True)
    cost = modes.add_parser("equal-cost")
    cost.add_argument("--candidate", default="misty_clock")
    cost.add_argument("--baseline", default="misty_combined")
    cost.add_argument("--report", type=Path, required=True)
    cost.add_argument("--data", type=Path, action="append", required=True)
    cost.add_argument("--out", type=Path, required=True)
    cost.add_argument("--game-offset", type=int, default=0)
    cost.add_argument("--calibration-games", type=int, default=3)
    cost.add_argument("--games", type=int, default=6)
    cost.add_argument("--plies", type=int, default=56)
    cost.add_argument("--workers", type=int, default=4)
    cost.add_argument("--seed", type=int, default=0)
    cost.add_argument("--reference-budget", type=float, default=0.2)
    short = modes.add_parser("short-clock")
    short.add_argument("games", nargs="+", metavar="SIDE=PATH")
    short.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    passed = True
    if args.mode == "matches":
        rows = read_matches(args.paths, args.variant)
        if not rows:
            parser.error(f"no move telemetry found for {args.variant}")
        write_records(args.out / f"{args.variant}-match-rows.jsonl.gz", rows)
        summary = summarize(rows)
        summary["by_opponent"] = {
            name: summarize([row for row in rows if row["opponent"] == name])
            for name in sorted({row["opponent"] for row in rows})
        }
        filename = f"{args.variant}-match-summary.json"
    elif args.mode == "equal-cost":
        if (min(args.calibration_games, args.games, args.plies, args.workers, args.reference_budget) <= 0
                or args.game_offset < 0 or args.candidate == args.baseline):
            parser.error("provide positive limits, a nonnegative offset, and distinct variants")
        summary = equal_cost(args)
        filename = "equal-cost-summary.json"
    else:
        summary = []
        for spec in args.games:
            side, _, path = spec.partition("=")
            if side not in ("white", "black") or not path:
                parser.error("a short-clock game must use white=PATH or black=PATH")
            summary.append(check_short_clock(Path(path), side))
        filename = "short-clock-summary.json"
        passed = all(game["normal_termination"] for game in summary)
    result = json.dumps(summary, indent=2, sort_keys=True)
    (args.out / filename).write_text(result + "\n")
    print(result)
    if not passed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
