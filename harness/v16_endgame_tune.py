"""Fit endgame search settings on game-disjoint replay positions and evaluate the winner."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from time import perf_counter
from zlib import crc32

import chess

from bot.agents import REGISTRY
from bot.agents.fog_endgame_agent import (
    EndgameSettings, FogEndgameSearch, diverse_worlds, terminal, material, WIN,
)
from referee import FowBoard, fow_moves

SETTINGS = {
    "narrow": EndgameSettings(worlds=2, roots=4, replies=3, margin=25),
    "balanced": EndgameSettings(worlds=4, roots=5, replies=4, margin=25),
    "wide": EndgameSettings(worlds=6, roots=6, replies=5, margin=50),
}


def position(game):
    """Select the first sparse, nonterminal own turn with enough clock for an extension."""
    side = game["white"] == "NeuMan"
    for ply, frame in enumerate(game["frames"][:-1]):
        if (ply % 2 == 0) != side or frame["clocks"][int(not side)] < 90:
            continue
        pieces = [c for c in frame["board"] if c.isalpha()]
        if sum(c.isupper() for c in pieces) <= 8 and sum(c.islower() for c in pieces) <= 8:
            return side, ply
    return None


def truth_value(board, move, side):
    """Worst actual-board outcome or heuristic score after the opponent's next reply."""
    board.push(move)
    try:
        end = terminal(board, side)
        if end is not None:
            return end
        values = []
        for reply in fow_moves(board):
            board.push(reply)
            try:
                end = terminal(board, side)
                values.append(material(board, side) if end is None else end)
            finally:
                board.pop()
        return min(values, default=WIN)
    finally:
        board.pop()


def replay(game, side, target, configurations, compare_deeper, guard):
    frames = game["frames"]
    seat = int(not side)
    seed = crc32(game["id"].encode())
    agent = REGISTRY["msf_om2tg_hidden"](side, 180.0, 2.0, seed)
    assert agent.enum._use_rust_state and agent._om_w is not None
    agent.strict = True
    agent.diag = False
    truth = FowBoard()
    for ply, frame in enumerate(frames[:target + 1]):
        if ply:
            truth.push(chess.Move.from_uci(frame["move"]))
            own_ply = ply if (ply % 2 == 1) == side else ply - 1
            agent._clock_left = frames[own_ply]["clocks"][seat]
        agent.observe(frame["white" if side else "black"])
        agent._observe_seconds = 0
        if ply < target and truth.turn == side:
            own_move = chess.Move.from_uci(frames[ply + 1]["move"])
            agent.record(own_move)
            if agent.book is not None:
                agent.book.played_move(own_move)

    sampling_state = agent.sample_rng.getstate()
    baseline = agent._select(frames[target]["clocks"][seat])
    assert agent.engine is not None
    moves = agent.tracker.legal_moves()
    pool = [FowBoard(b.fen(en_passant="fen")) for b in agent._boards(48)]
    safety_boards = agent._boards(2048) if guard else []
    variants = {}
    for name, settings in configurations.items():
        worlds = diverse_worlds(pool, side, settings.worlds)
        repeats = {move: agent._repeats(worlds[0], move) for move in moves}
        start = perf_counter()
        search = FogEndgameSearch(side, settings, start + settings.seconds)
        move, info = search.choose(worlds, moves, baseline, repeats)
        if safety_boards and move != baseline:
            risk = agent._risk_many(safety_boards, [baseline, move])
            if risk[move][0] > risk[baseline][0]:
                move = baseline
        seconds = perf_counter() - start
        variants[name] = dict(move=move.uci(), value=truth_value(truth, move, side),
                              seconds=seconds, completed=info["completed"])
    if compare_deeper:
        agent.sample_rng.setstate(sampling_state)
        agent.sf_nodes *= 3
        agent.max_move_s += 3
        start = perf_counter()
        deeper = agent._scored_move(moves, start + 7.5, agent.enum.size)
        if deeper is not None:
            variants["stockfish_deeper"] = dict(
                move=deeper.uci(), value=truth_value(truth, deeper, side),
                seconds=perf_counter() - start,
            )
    return dict(id=game["id"], ply=target, seed=seed, split="holdout" if seed % 3 == 0 else "train",
                belief=agent.enum.size, baseline=baseline.uci(),
                baseline_value=truth_value(truth, baseline, side), variants=variants)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--split", choices=("train", "holdout"), required=True)
    parser.add_argument("--config", choices=tuple(SETTINGS))
    parser.add_argument("--ids", nargs="+")
    parser.add_argument("--guard", action="store_true")
    args = parser.parse_args()
    configurations = {args.config: SETTINGS[args.config]} if args.config else SETTINGS
    manifest = json.loads((args.directory / "manifest.json").read_text())
    for summary in manifest:
        game_id = summary["id"]
        partition = "holdout" if crc32(game_id.encode()) % 3 == 0 else "train"
        if args.split != partition or (args.ids and game_id not in args.ids):
            continue
        game = json.loads((args.directory / (game_id + ".json")).read_text())
        item = position(game)
        if item is not None:
            print(json.dumps(replay(game, *item, configurations, args.split == "holdout" and not args.guard, args.guard)), flush=True)


if __name__ == "__main__":
    main()
