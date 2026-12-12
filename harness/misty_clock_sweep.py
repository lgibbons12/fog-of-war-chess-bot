"""Profile Misty by observation phase and replay matched turns at several clocks."""
from __future__ import annotations

import argparse
from collections import defaultdict
from copy import deepcopy
import gzip
import json
from pathlib import Path
from statistics import median
import time

import chess

from bot.agents.misty_agent import MistyAgent
from harness.arena_data import parse_replay
from harness.arena_diagnose import loses
from referee import FowBoard, observation, position_key

PIECE_VALUES = {"n": 3, "b": 3, "r": 5, "q": 9}
TURN_CAPS = (0.10, 0.20, 0.35, 0.55)
PHASES = ("opening", "middlegame", "low_material")
DECISION_FIELDS = (
    "remaining", "budget_seconds", "belief_seconds", "belief_depleted", "belief_worlds",
    "search_depth", "search_expansions", "search_root_replies", "search_root_continuations",
    "search_root_counter_replies", "decision_seconds",
)


def phase(ply: int, view: str, side: str) -> tuple[str, int]:
    """Classify from elapsed plies and the mover's observed non-pawn material."""
    white = side == "white"
    material = sum(PIECE_VALUES.get(cell.lower(), 0) for cell in view if cell.isupper() == white)
    if ply < 12:
        return "opening", material
    return ("low_material" if material <= 13 else "middlegame"), material


def phase_row(game: str, ply: int, side: str, view: str, variant: str,
              decision: dict) -> dict:
    """Retain only replay metadata and decision telemetry for phase summaries."""
    stage, material = phase(ply, view, side)
    return {"game": game, "ply": ply, "side": side, "phase": stage,
            "own_nonpawn_material": material, "visible_squares": 64 - view.count("?"),
            "variant": variant, **{field: decision.get(field) for field in DECISION_FIELDS}}


def read_public(game: str, directories: list[Path]) -> dict:
    """Read a cached completed replay, with official views indexed by ply."""
    for directory in directories:
        path = directory / f"{game}.json"
        if path.is_file():
            replay = json.loads(path.read_text())
            if parse_replay(replay).id != game:
                raise ValueError(f"replay ID does not match {path}")
            return replay
    raise ValueError(f"missing public replay {game}")


def stored_rows(replay_log: Path, public_directories: list[Path], local_root: Path) -> list[dict]:
    """Join logged turns to their mover's pre-move observation and exclude self-play."""
    rows = []
    public = {}
    with gzip.open(replay_log, "rt") as replay_file:
        for line in replay_file:
            record = json.loads(line)
            game, ply, side = (record[key] for key in ("game", "ply", "side"))
            if game not in public:
                public[game] = read_public(game, public_directories)
            row = phase_row(game, ply, side, public[game]["frames"][ply][side],
                            record["variant"], record)
            rows.append({"source": "held-out", "truth_retained": record["truth_retained"], **row})

    paths = sorted((local_root / "misty-tuning").glob("*-*/seed*/*.json"))
    paths += sorted(local_root.glob("misty-*-gate/seed*/*.json"))
    for path in paths:
        replay = json.loads(path.read_text())
        frames = replay["frames"]
        source = "tuning matches" if path.is_relative_to(local_root / "misty-tuning") else "original matches"
        for previous, frame in zip(frames, frames[1:]):
            decision = frame.get("decision") or {}
            if "search_depth" not in decision:
                continue
            ply = previous["ply"]
            side = "white" if ply % 2 == 0 else "black"
            row = phase_row(str(path.relative_to(local_root)), ply, side, previous[side],
                            replay[side], decision)
            rows.append({"source": source, **row})
    return rows


def sweep(replay: dict, seed: int) -> list[dict]:
    """Advance recorded observations and clone identical pre-turn state per cap."""
    agents = {side: MistyAgent(side, 180, 2, seed, strict=True, use_profile=False,
                              coverage_priority=True, depth_priority=True) for side in chess.COLORS}
    board = FowBoard()
    rows = []
    stages = set()
    frames = replay["frames"]
    for ply, frame in enumerate(frames[:-1]):
        for color in chess.COLORS:
            label = "white" if color else "black"
            view = frame[label]
            if view != observation(board, color):
                raise ValueError(f"{replay['id']} ply {ply}: replay visibility disagrees with referee")
            agents[color].observe(view)

        side = "white" if board.turn else "black"
        agent = agents[board.turn]
        view = frame[side]
        stage, _ = phase(ply, view, side)
        played = chess.Move.from_uci(frames[ply + 1]["move"])
        first_candidate = (stage == "opening" and ply >= 6 or stage == "middlegame" and ply >= 22
                           or stage == "low_material" and ply >= 24)
        if first_candidate and stage not in stages:
            stages.add(stage)
            clock = float(frame["clocks"][0 if board.turn else 1])
            # Reverse alternating runs to avoid giving the longest cap a fixed run-order advantage.
            caps = TURN_CAPS if (seed + ply) % 2 == 0 else reversed(TURN_CAPS)
            for cap in caps:
                trial = deepcopy(agent)
                trial.fixed_seconds = cap
                chosen = trial.choose_move(clock)
                row = phase_row(replay["id"], ply, side, view, "misty_combined", trial.last_decision)
                row.update({"cap_seconds": cap, "selected": chosen.uci(),
                            "unsafe": loses(board, chosen),
                            "truth_retained": any(position_key(world) == position_key(board)
                                                  for world in trial.belief.boards)})
                rows.append(row)
            if len(stages) == len(PHASES):
                break

        # Feed historical own actions. Preparation omits search and advances the belief
        # with the combined variant's 130 ms belief allowance at a 200 ms turn cap.
        deadline = time.perf_counter() + 0.13
        for earlier_view, own_move in agent.pending_views:
            agent.belief.update(earlier_view, own_move, deadline=deadline)
        agent.pending_views.clear()
        agent.record(played)
        board.push(played)
    return rows


def summarize(rows: list[dict]) -> list[dict]:
    """Summarize phases and report tree depth only where search ran."""
    groups = defaultdict(list)
    for row in rows:
        groups[row.get("source", "sweep"), row["variant"], row["phase"], row.get("cap_seconds", 0)].append(row)
    summary = []
    for (source, variant, stage, cap), records in sorted(groups.items()):
        searched = [row for row in records if row["search_depth"] > 0]
        data = {"source": source, "variant": variant, "phase": stage, "cap_seconds": cap,
                "decisions": len(records), "games": len({row["game"] for row in records}),
                "searched": len(searched), "empty_beliefs": sum(row["belief_depleted"] for row in records),
                "min_clock_seconds": min(row["remaining"] for row in records)}
        for key in ("belief_seconds", "decision_seconds", "search_depth", "search_expansions",
                    "search_root_replies", "search_root_continuations", "search_root_counter_replies"):
            cohort = searched if key.startswith("search_") else records
            values = [row[key] for row in cohort if row[key] is not None]
            if values:
                data[f"median_{key}"] = median(values)
        for key in ("truth_retained", "unsafe"):
            if key in records[0]:
                data[key] = sum(row[key] for row in records)
        summary.append(data)
    return summary


def main() -> None:
    """Save raw rows and reproducible phase summaries for the supplied caches."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, required=True, action="append")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--game", action="append", default=[])
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--public-telemetry", type=Path)
    parser.add_argument("--local-replays", type=Path, default=Path("replays"))
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    rows = []
    if args.public_telemetry:
        rows.extend(stored_rows(args.public_telemetry, args.data, args.local_replays))
    for game in args.game:
        rows.extend(sweep(read_public(game, args.data), args.seed))
    with gzip.open(args.output / "positions.jsonl.gz", "wt") as output:
        for row in rows:
            output.write(json.dumps(row, separators=(",", ":")) + "\n")
    (args.output / "summary.json").write_text(json.dumps(summarize(rows), indent=2) + "\n")


if __name__ == "__main__":
    main()
