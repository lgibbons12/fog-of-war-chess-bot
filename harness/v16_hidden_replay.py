"""Replay v16 prefixes and compare its move with the unchanged-view safety pass."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import time
import zlib

import chess

from bot.agents import REGISTRY
from bot.agents.hidden_safety_agent import HiddenSafetyAgent
from referee import FowBoard


def cases(root):
    for game in json.loads((root / "manifest.json").read_text()):
        replay = json.loads((root / (game["id"] + ".json")).read_text())
        side = game["white"] == "NeuMan"
        key = "white" if side else "black"
        frames = replay["frames"]
        result = game["result"]
        if result == "1/2-1/2":
            continue
        won = result == ("1-0" if side else "0-1")
        own_plies = [p for p in range(2, len(frames) - 1)
                    if (p % 2 == 0) == side and frames[p][key] == frames[p-1][key]]
        if won and own_plies:
            yield replay, side, own_plies[-1], "win_control"
        elif own_plies and own_plies[-1] == len(frames) - 2:
            yield replay, side, own_plies[-1], "loss"


def score(board, move):
    side = board.turn
    board.push(move)
    try:
        return board.is_attacked_by(not side, board.king(side))
    finally:
        board.pop()


def evaluate(replay, side, target, group, *, wide=False):
    key = "white" if side else "black"
    clock = int(not side)
    frames = replay["frames"]
    tc = replay["timeControl"]
    seed = zlib.crc32(replay["id"].encode())
    agent = HiddenSafetyAgent(side, tc["baseSeconds"], tc["incrementSeconds"],
                              seed, **REGISTRY["msf_om2tg"].keywords)
    assert agent.enum._use_rust_state
    if wide:
        agent.score_margin = float("inf")
        agent.max_alternatives = None
    agent.diag = False
    truth = FowBoard()
    for ply, frame in enumerate(frames[:target + 1]):
        if ply:
            truth.push(chess.Move.from_uci(frame["move"]))
        if ply:
            # Previous own decision's post-move clock, as known during observe.
            own_ply = ply if (ply % 2 == 1) == side else ply - 1
            agent._clock_left = frames[own_ply]["clocks"][clock]
        agent.observe(frame[key])
        agent._observe_seconds = 0.0
        if ply < target and truth.turn == side:
            move = chess.Move.from_uci(frames[ply + 1]["move"])
            agent.record(move)
            if agent.book is not None:
                agent.book.played_move(move)

    started = time.perf_counter()
    move = agent._select(frames[target]["clocks"][clock])
    elapsed = time.perf_counter() - started
    stats = agent.stats.copy()
    baseline = chess.Move.from_uci(stats.get("hidden_baseline", move.uci()))
    played = chess.Move.from_uci(frames[target + 1]["move"])
    true_in_belief = truth in agent.enum
    return {
        "id": replay["id"], "group": group, "ply": target, "seed": seed,
        "belief_size": agent.enum.size, "true_in_belief": true_in_belief,
        "recorded": played.uci(), "recorded_loses": score(truth, played),
        "baseline": baseline.uci(), "baseline_loses": score(truth, baseline),
        "variant": move.uci(), "variant_loses": score(truth, move),
        "pick_seconds": elapsed, "clock": frames[target]["clocks"][clock],
        "engine": agent.engine is not None, "stats": stats,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("replays", type=Path)
    parser.add_argument("--group", choices=["loss", "win_control"])
    parser.add_argument("--ids", nargs="+")
    parser.add_argument("--wide", action="store_true", help="Check all scored alternatives")
    args = parser.parse_args()
    for replay, side, target, group in cases(args.replays):
        if (args.group and group != args.group) or (args.ids and replay["id"] not in args.ids):
            continue
        started = time.perf_counter()
        row = evaluate(replay, side, target, group, wide=args.wide)
        row["replay_seconds"] = time.perf_counter() - started
        print(json.dumps(row), flush=True)


if __name__ == "__main__":
    main()
