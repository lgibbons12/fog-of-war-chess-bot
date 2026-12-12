"""Play both treatments forward from one recorded held-out endgame."""
import argparse
from collections import Counter
import json
from pathlib import Path
from time import perf_counter
from zlib import crc32

import chess

from bot.agents import REGISTRY
from bot.agents.fog_endgame_agent import material
from harness.v16_endgame_tune import position
from referee import FowBoard, fow_moves, observation, outcome, position_key


def play(game, treatment, plies):
    side, target = position(game)
    seed = crc32(game["id"].encode())
    agents = {}
    for color in (chess.WHITE, chess.BLACK):
        name = treatment if color == side else "msf_om2tg_hidden"
        agent = REGISTRY[name](color, 180.0, 2.0, seed, strict=True)
        if agent._engine_thread is not None:
            agent._engine_thread.join()
        assert agent._engine_ready is not None and agent.enum._use_rust_state
        agent.diag = False
        agents[color] = agent
    board = FowBoard()
    counts = Counter({position_key(board): 1})
    frames = game["frames"]
    for ply, frame in enumerate(frames[:target + 1]):
        if ply:
            board.push(chess.Move.from_uci(frame["move"]))
            counts[position_key(board)] += 1
        for color, agent in agents.items():
            last_own = ply if (ply % 2 == 1) == color else max(0, ply - 1)
            agent._clock_left = frames[last_own]["clocks"][int(not color)]
            agent.observe(frame["white" if color else "black"])
            agent._observe_seconds = 0.0
        if ply < target:
            agent = agents[board.turn]
            move = chess.Move.from_uci(frames[ply + 1]["move"])
            agent.record(move)
            if agent.book is not None:
                agent.book.played_move(move)
    initial = material(board, side)
    clocks = list(frames[target]["clocks"])
    decisions = []
    for _ in range(plies):
        end = outcome(board, counts)
        if end:
            break
        mover = board.turn
        agent = agents[mover]
        clock = int(not mover)
        observation_seconds = agent._observe_seconds
        start = perf_counter()
        move = agent.choose_move(clocks[clock])
        elapsed = perf_counter() - start + observation_seconds
        if elapsed >= clocks[clock]:
            break
        assert move in fow_moves(board)
        clocks[clock] += 2 - elapsed
        board.push(move)
        counts[position_key(board)] += 1
        decisions.append(dict(move=move.uci(), us=mover == side, seconds=elapsed,
                              material=material(board, side), depth=agent.stats.get("fog_endgame")))
        if outcome(board, counts):
            break
        for color, observing in agents.items():
            observing.observe(observation(board, color))
    return dict(id=game["id"], treatment=treatment, target=target, initial_material=initial,
                final_material=material(board, side), terminal=outcome(board, counts),
                clocks=clocks, decisions=decisions)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("replay", type=Path)
    parser.add_argument("agent", choices=("msf_om2tg_hidden", "msf_om2tg_endgame"))
    parser.add_argument("--plies", type=int, default=12)
    args = parser.parse_args()
    print(json.dumps(play(json.loads(args.replay.read_text()), args.agent, args.plies)))
