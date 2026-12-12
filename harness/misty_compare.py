"""Compare Misty variants on paired public replay views and shared search snapshots."""
from __future__ import annotations

import argparse
from collections import defaultdict
from dataclasses import asdict, dataclass
from functools import partial
import gzip
import hashlib
import json
from multiprocessing import Pool
from pathlib import Path
import random
from statistics import median
import time
from typing import Mapping, Sequence
from unittest.mock import patch

import chess

from bot.agents import REGISTRY, misty_agent
from bot.misty_search import search
from harness.arena_data import parse_replay
from harness.arena_diagnose import loses
from referee import FowBoard, fow_moves, observation, position_key

CONTROL = "misty_fixed"
VARIANTS = (CONTROL, "misty_coverage", "misty_deep", "misty_combined")
SNAPSHOT_PLIES = frozenset((5, 8, 13, 16, 21, 22))


@dataclass
class Snapshot:
    """Observation-derived inputs captured immediately before a control search."""

    game: str
    ply: int
    boards: tuple[FowBoard, ...]
    roots: tuple[chess.Move, ...]
    side: chess.Color
    rng_state: tuple
    max_expansions: int

    def digest(self) -> str:
        """Hash the ordered worlds and their repetition-relevant history."""
        key = [(board.fen(en_passant="fen"), board.root().fen(en_passant="fen"),
                [move.uci() for move in board.move_stack]) for board in self.boards]
        return hashlib.sha256(json.dumps(key).encode("utf-8")).hexdigest()


def load_sample(report: Path, directories: Sequence[Path], offset: int, limit: int) -> list[dict]:
    """Use a fixed range of chronological holdout games from the scout split."""
    held_out = json.loads(report.read_text())["held_out_game_ids"]
    if len(held_out) < offset + limit:
        raise ValueError(f"requested {limit} held-out replays at offset {offset}, found {len(held_out)} total")
    selected = []
    for game in held_out[offset:offset + limit]:
        path = next((directory / f"{game}.json" for directory in directories
                     if (directory / f"{game}.json").is_file()), None)
        if path is None:
            raise ValueError(f"missing held-out replay: {game}")
        replay = json.loads(path.read_text())
        if parse_replay(replay).id != game:
            raise ValueError(f"replay ID does not match {path}")
        selected.append(replay)
    return selected


def compare_replay(replay: dict, names: Sequence[str], *, budget: float | None, max_plies: int,
                   seed: int, collect_snapshots: bool,
                   fixed_budgets: Mapping[str, float] | None = None) -> tuple[list[dict], list[Snapshot]]:
    """Reconstruct referee history while the agents receive views and forced own moves."""
    agents = {}
    control = replay.get("timeControl") or {}
    for name in names:
        seconds = (fixed_budgets or {}).get(name, budget)
        options = {"fixed_seconds": seconds} if seconds is not None else {}
        for side in (chess.WHITE, chess.BLACK):
            agents[name, side] = REGISTRY[name](
                side, control.get("baseSeconds", 180.0), control.get("incrementSeconds", 2.0),
                seed, strict=True, **options,
            )
    board = FowBoard()
    rows = []
    snapshots = []
    frames = replay["frames"]
    for ply, frame in enumerate(frames[:min(max_plies, len(frames) - 1)]):
        game = replay["id"]
        side = board.turn
        actual = chess.Move.from_uci(frames[ply + 1]["move"])
        views = {chess.WHITE: observation(board, chess.WHITE), chess.BLACK: observation(board, chess.BLACK)}
        if views[chess.WHITE] != frame["white"] or views[chess.BLACK] != frame["black"]:
            raise ValueError(f"{game} ply {ply}: replay view disagrees with referee")
        for (_, color), agent in agents.items():
            agent.observe(views[color])
        real_moves = set(fow_moves(board))
        truth = position_key(board)
        true_safe = {move for move in real_moves if not loses(board, move)}
        order = names if (ply + seed) % 2 == 0 else tuple(reversed(names))
        for name in order:
            agent = agents[name, side]
            seen = set(agent.tracker.legal_moves())
            if actual not in seen or actual not in real_moves:
                raise ValueError(f"{game} ply {ply}: {actual.uci()} missing from legal moves")
            sampled = ()
            snapshot_needed = collect_snapshots and name == CONTROL and ply in SNAPSHOT_PLIES
            recoveries_before = getattr(agent.belief, "reserve_recoveries", 0)

            def capture(boards, roots, mover, rng, **kwargs):
                """Observe the exact ordered hypotheses passed to search without modifying them."""
                nonlocal sampled
                sampled = tuple(boards)
                if snapshot_needed and len(sampled) > 1:
                    snapshots.append(Snapshot(game, ply, sampled, tuple(roots), mover,
                                              rng.getstate(), kwargs["max_expansions"]))
                return search(boards, roots, mover, rng, **kwargs)

            with patch.object(misty_agent, "search", capture):
                chosen = agent._select(float(frame["clocks"][0 if side else 1]))
            stats = dict(agent.last_decision)
            del stats["move"]
            fresh = stats.get("belief_fresh", True)
            rows.append({
                "game": game, "ply": ply, "side": "white" if side else "black", "variant": name,
                "played": actual.uci(), "selected": chosen.uci(),
                "true_legal_choices": len(real_moves), "legal_set_diff": len(real_moves ^ seen),
                "legal_selection": chosen in real_moves, "true_safe_choices": len(true_safe),
                "avoidable_king_exposure": bool(true_safe and chosen in real_moves and chosen not in true_safe),
                "truth_retained": fresh and any(position_key(world) == truth for world in agent.belief.boards),
                "truth_sampled": any(position_key(world) == truth for world in sampled),
                "belief_recovery_events": getattr(agent.belief, "reserve_recoveries", 0) - recoveries_before,
                "worlds_submitted": len(sampled), **stats,
            })
            agent.record(actual)
        board.push(actual)
    return rows, snapshots


def snapshot_sample(batches: Sequence[list[Snapshot]], limit: int, seed: int) -> list[Snapshot]:
    """Fill the fixed-position sample evenly across games."""
    rng = random.Random(seed)
    for batch in batches:
        rng.shuffle(batch)
    return [batch[index] for index in range(len(SNAPSHOT_PLIES))
            for batch in batches if index < len(batch)][:limit]


def compare_snapshots(snapshots: Sequence[Snapshot], budget: float) -> list[dict]:
    """Isolate search by feeding each policy the same worlds, roots, and RNG state."""
    rows = []
    for index, snapshot in enumerate(snapshots):
        digest = snapshot.digest()
        policies = (False, True) if index % 2 == 0 else (True, False)
        for depth in policies:
            rng = random.Random(0)
            rng.setstate(snapshot.rng_state)
            started = time.perf_counter()
            result = search(snapshot.boards, snapshot.roots, snapshot.side, rng,
                            deadline=started + budget, max_expansions=snapshot.max_expansions,
                            depth_priority=depth)
            seconds = time.perf_counter() - started
            stats = asdict(result)
            del stats["move"]
            rows.append({
                "variant": "depth_priority" if depth else "control", "game": snapshot.game,
                "ply": snapshot.ply, "sample_sha256": digest, "roots": len(snapshot.roots),
                "budget_seconds": budget, "decision_seconds": seconds, "selected": result.move.uci(),
                "search_depth": result.max_depth, "search_expansions": result.expansions,
                "search_root_replies": getattr(result, "root_replies", None),
                "search_root_continuations": getattr(result, "root_continuations", None),
                "search_root_counter_replies": getattr(result, "root_counter_replies", None), **stats,
            })
    return rows


def summarize(rows: Sequence[dict]) -> dict:
    """Report paired denominators and timings on all turns and searched turns."""
    cohorts: dict[str, list[dict]] = defaultdict(list)
    for row in rows:
        cohorts[row["variant"]].append(row)
    summary = {}
    for name, records in cohorts.items():
        searched = [row for row in records if row["search_depth"] > 0]
        totals = {}
        for key in ("truth_retained", "truth_sampled", "belief_depleted", "belief_recovery_events",
                    "avoidable_king_exposure", "legal_set_diff"):
            if key in records[0]:
                totals[key] = sum(row[key] for row in records)
        medians = {}
        for key in ("search_depth", "search_expansions", "search_root_replies",
                    "search_root_continuations", "search_root_counter_replies"):
            values = [row[key] for row in searched if row.get(key) is not None]
            if values:
                medians[key] = median(values)
        seconds = sorted(row["decision_seconds"] for row in records)
        summary[name] = {
            "positions": len(records), "searched": len(searched), **totals,
            "median_when_searched": medians, "median_seconds": median(seconds),
            "max_seconds": seconds[-1], "illegal_selections": sum(not row.get("legal_selection", True) for row in records),
        }
    return summary


def paired_replay(rows: Sequence[dict]) -> dict:
    """Bootstrap paired rate changes by whole game to keep positions together."""
    control = {(row["game"], row["ply"]): row for row in rows if row["variant"] == CONTROL}
    by_variant = defaultdict(list)
    for row in rows:
        if row["variant"] != CONTROL and (row["game"], row["ply"]) in control:
            by_variant[row["variant"]].append((row, control[row["game"], row["ply"]]))
    comparisons = {}
    for variant, pairs in by_variant.items():
        metrics = {}
        for key in ("truth_retained", "truth_sampled", "belief_depleted", "avoidable_king_exposure"):
            games = defaultdict(list)
            for candidate, baseline in pairs:
                games[candidate["game"]].append(candidate[key] - baseline[key])
            clusters = [(sum(values), len(values)) for values in games.values()]
            rng = random.Random(0)
            estimates = []
            for _ in range(1000):
                sampled = rng.choices(clusters, k=len(clusters))
                estimates.append(sum(delta for delta, _ in sampled) / sum(size for _, size in sampled))
            estimates.sort()
            metrics[key] = {
                "rate_change": sum(delta for delta, _ in clusters) / len(pairs),
                "95_percent_game_bootstrap": [estimates[25], estimates[974]],
            }
        comparisons[variant] = {"positions": len(pairs), "games": len(games), "metrics": metrics}
    return comparisons


def write_records(path: Path, rows: Sequence[dict]) -> None:
    """Write each measurement as one compact JSON line."""
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "wt", encoding="utf-8") as output:
        for row in rows:
            output.write(json.dumps(row, separators=(",", ":")) + "\n")


def main() -> None:
    """Save compact per-position measurements and summarize both comparisons."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report", type=Path, required=True, help="scouting report with held-out game IDs")
    parser.add_argument("--data", type=Path, required=True, action="append", help="cached replay directory")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--agents", nargs="+", default=VARIANTS)
    parser.add_argument("--mode", choices=("replay", "fixed", "both"), default="both")
    parser.add_argument("--games", type=int, default=12)
    parser.add_argument("--game-offset", type=int, default=0)
    parser.add_argument("--plies", type=int, default=24)
    parser.add_argument("--fixed-positions", type=int, default=12)
    parser.add_argument("--budget", type=float, default=0.20)
    parser.add_argument("--search-budget", type=float, default=0.13)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--workers", type=int, default=1)
    args = parser.parse_args()
    names = (CONTROL,) if args.mode == "fixed" else tuple(args.agents)
    if any(name not in REGISTRY for name in names):
        parser.error("requested agent has not been registered")
    if args.mode != "replay" and CONTROL not in names:
        parser.error(f"fixed-position comparison requires {CONTROL}")
    if min(args.games, args.plies, args.fixed_positions, args.budget, args.search_budget, args.workers) <= 0:
        parser.error("game, ply, position, worker and budget limits must be positive")
    if args.game_offset < 0:
        parser.error("game offset must be nonnegative")
    replays = load_sample(args.report, args.data, args.game_offset, args.games)
    args.out.mkdir(parents=True, exist_ok=True)
    job = partial(compare_replay, names=names, budget=args.budget, max_plies=args.plies,
                  seed=args.seed, collect_snapshots=args.mode != "replay")
    rows, batches = [], []

    def collect(results) -> None:
        for replay, (moves, snapshots) in zip(replays, results):
            rows.extend(moves)
            batches.append(snapshots)
            print(f"replayed {replay['id']}: {len(moves)} decisions, {len(snapshots)} snapshots", flush=True)

    if args.workers > 1:
        with Pool(args.workers) as pool:
            collect(pool.imap(job, replays))
    else:
        collect(map(job, replays))

    summary = {}
    if args.mode != "fixed":
        write_records(args.out / "replay.jsonl.gz", rows)
        summary["replay"] = summarize(rows)
        summary["paired_replay"] = paired_replay(rows)
    if args.mode != "replay":
        snapshots = snapshot_sample(batches, args.fixed_positions, args.seed)
        fixed = compare_snapshots(snapshots, args.search_budget)
        write_records(args.out / "fixed.jsonl", fixed)
        summary["fixed"] = summarize(fixed)
    result = json.dumps(summary, indent=2, sort_keys=True)
    (args.out / "summary.json").write_text(result + "\n")
    print(result)


if __name__ == "__main__":
    main()
