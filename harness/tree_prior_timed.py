"""Replay the production tree preflight under its real deadlines."""
from __future__ import annotations

import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
import json
from pathlib import Path
from random import Random
from time import perf_counter

import chess

from bot.agents import REGISTRY
from bot.observation_policy import ObservationPolicy
from referee import FowBoard, position_key


def replay(path: Path, prior: ObservationPolicy | None, limit: int | None) -> dict:
    """Feed observations and recorded own moves into the production preflight."""
    game = json.loads(path.read_text())
    side = game["white"] == "NeuMan"
    color = "white" if side else "black"
    time_control = game["timeControl"]
    agent = REGISTRY["msf_om2tg_hidden_tree"](
        side, time_control["baseSeconds"], time_control["incrementSeconds"], 0,
    )
    agent._history_prior = prior
    board = FowBoard()
    counts = Counter(ready=0, truth=0, top6=0, time_limit=0, no_belief=0, low_clock=0)
    elapsed = 0.0
    attempted = 0
    phases = {label: Counter() for label in ("1-32", "33-64", "65+")}
    frames = game["frames"]
    last_ply = len(frames) - 1
    end = last_ply if limit is None else min(limit, last_ply)
    for frame in frames[1:end + 1]:
        move = chess.Move.from_uci(frame["move"])
        known = move if board.turn == side else None
        board.push(move)
        agent.history_views.append((frame[color], known))
        ply = frame["ply"]
        if board.turn != side or ply == last_ply:
            continue
        phase = phases["1-32" if ply <= 32 else "33-64" if ply <= 64 else "65+"]
        remaining = frame["clocks"][0 if side else 1]
        if remaining < agent.tree_clock_floor:
            counts["low_clock"] += 1
            phase["low_clock"] += 1
            continue
        attempted += 1
        phase["attempted"] += 1
        start = perf_counter()
        budget = min(agent._belief_prepare_budget, max(0.0, remaining - 5.0))
        snapshot = agent._prepare_tree_belief(start + budget)
        elapsed += perf_counter() - start
        counts[agent._tree_preflight_status] += 1
        phase[agent._tree_preflight_status] += 1
        if snapshot is not None:
            actual = position_key(board), board.halfmove_clock
            rank = next((i for i, w in enumerate(snapshot.worlds, 1)
                         if (position_key(w.board), w.board.halfmove_clock) == actual), None)
            if rank is not None:
                counts["truth"] += 1
                phase["truth"] += 1
                counts["top6"] += rank <= agent.search_worlds
                phase["top6"] += rank <= agent.search_worlds
    return dict(id=game["id"], last_ply=last_ply, examined_through=end,
                attempted=attempted, seconds=elapsed, phases=phases, **counts)


def replay_pair(job: tuple[Path, Path, Path, int | None, bool]) -> list[dict]:
    """Run both policies on the same game on one worker, alternating their order."""
    game, original, expanded, limit, reverse = job
    policies = [("original", original), ("expanded", expanded)]
    if reverse:
        policies.reverse()
    return [dict(policy=name, **replay(game, ObservationPolicy.load(path), limit))
            for name, path in policies]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("replays", type=Path)
    parser.add_argument("original", type=Path)
    parser.add_argument("expanded", type=Path)
    parser.add_argument("--games", type=int, default=16)
    parser.add_argument("--workers", type=int, default=1)
    horizon = parser.add_mutually_exclusive_group()
    horizon.add_argument("--plies", type=int, default=20)
    horizon.add_argument("--full-game", action="store_true", help="Follow each replay to its recorded ending")
    args = parser.parse_args()
    manifest = json.loads((args.replays / "manifest.json").read_text())
    keys = sorted(row["id"] for row in manifest)
    if not 1 <= args.games <= len(keys) or min(args.plies, args.workers) < 1:
        parser.error("Game count must fit the manifest; plies and workers must be positive")
    chosen = Random(21).sample(keys, args.games)
    limit = None if args.full_game else args.plies
    jobs = [(args.replays / (key + ".json"), args.original, args.expanded, limit, i % 2 == 1)
            for i, key in enumerate(chosen)]
    if args.workers == 1:
        for job in jobs:
            for row in replay_pair(job):
                print(json.dumps(row), flush=True)
    else:
        with ProcessPoolExecutor(max_workers=args.workers) as pool:
            for pair in pool.map(replay_pair, jobs):
                for row in pair:
                    print(json.dumps(row), flush=True)


if __name__ == "__main__":
    main()
