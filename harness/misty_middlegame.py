"""Play paired continuations from actual middlegames using each player's historical views."""
from collections import Counter
from copy import deepcopy
import json
from multiprocessing import Pool
from pathlib import Path
import time

import chess

from bot.agents import REGISTRY
from bot.misty_clock import game_phase
from bot.possibility import PossibilityTracker
from harness.arena_data import parse_replay
from harness.misty_guard_test import defend
from referee import FowBoard, fow_moves, observation, outcome, position_key

OUT = Path("docs/results/2026-12-06-misty-middlegame")
MODES = ("base", "conservative", "minimum")


def observe(agents, board, tracker, side):
    """Only observations and recorded own moves cross the agent boundary."""
    for color, agent in agents.items():
        view = observation(board, color)
        agent.observe(view)
        if color == side:
            tracker.on_observation(view, agent.ply, agent.last_move, agent.tracker.previous)


def trial(task):
    """Fork an identical warmed position into three games, preserving clocks and repetition history."""
    path, start, opponent, seed = task
    replay = json.loads(path.read_text())
    game = parse_replay(replay)
    board = FowBoard()
    side = start % 2 == 0
    reps = Counter({position_key(board): 1})
    agents = {side: REGISTRY["misty_clock"](side, 180, 2, seed, strict=True),
              not side: REGISTRY[opponent](not side, 180, 2, seed, strict=True)}
    tracker = PossibilityTracker(side)
    for ply in range(start):
        observe(agents, board, tracker, side)
        mover = agents[board.turn]
        mover._select(replay["frames"][ply]["clocks"][int(not board.turn)])
        move = chess.Move.from_uci(game.moves[ply])
        mover.record(move)
        board.push(move)
        reps[position_key(board)] += 1
    assert game_phase(observation(board, side), side, start) == "middlegame"
    rows = []
    for i in range(3):
        mode = MODES[(i + seed) % 3]
        players, b, counts, tracking = deepcopy((agents, board, reps, tracker))
        clocks = list(replay["frames"][start]["clocks"])
        moves = []
        overrides = 0
        while not (end := outcome(b, counts)):
            if b.ply() >= 1000:
                end = ("1/2-1/2", "Move limit reached")
                break
            observe(players, b, tracking, side)
            mover = players[b.turn]
            index = int(not b.turn)
            began = time.perf_counter()
            move = mover._select(clocks[index])
            if b.turn == side and mode != "base" and mover.last_decision["clock_phase"] == "middlegame":
                options = defend(mover.tracker.current, side, mover.tracker.legal_moves(), move, tracking)
                selected = options[mode == "minimum"]
                overrides += move != selected
                move = selected
            clocks[index] -= time.perf_counter() - began
            if clocks[index] < 0:
                end = ("0-1" if b.turn else "1-0", "Clock")
                break
            assert move in fow_moves(b)
            mover.record(move)
            b.push(move)
            counts[position_key(b)] += 1
            clocks[index] += 2
            moves.append(move.uci())
        score = 0.5 if end[0] == "1/2-1/2" else float(end[0] == ("1-0" if side else "0-1"))
        rows.append(dict(game=game.id, start=start, white=side, opponent=opponent, seed=seed,
                         mode=mode, score=score, reason=end[1], moves=moves, overrides=overrides))
    return rows


def main():
    """Balance colors and local opponents using one position per source game."""
    excluded = set(json.loads(Path("docs/results/2026-12-06-arena-field/sample.json").read_text()))
    tasks = []
    files = sorted(set(Path("data/misty-troup").glob("*.json")) | set(Path("data/misty-smusebots").glob("*.json")),
                   key=lambda p: (p.name, str(p)))
    for path in files:
        n = len(tasks)
        start = (16, 23, 28, 35)[n % 4]
        replay = json.loads(path.read_text())
        if replay["id"] in excluded or len(replay["frames"]) <= start + 1:
            continue
        view = replay["frames"][start]["black" if start % 2 else "white"]
        if game_phase(view, start % 2 == 0, start) != "middlegame":
            continue
        excluded.add(replay["id"])
        opponent = ("hunter", "particle_ev100")[(n // 2 + n // 4) % 2]
        tasks.append((path, start, opponent, 101 + n))
        if len(tasks) == 16:
            break
    assert len(tasks) == 16
    OUT.mkdir(exist_ok=True, parents=True)
    with Pool(4) as pool, (OUT / "continuations.jsonl").open("w") as f:
        for batch in pool.imap(trial, tasks):
            for row in batch:
                print(json.dumps(row), file=f, flush=True)


if __name__ == "__main__":
    main()
