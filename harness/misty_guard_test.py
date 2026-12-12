"""Paired replay test of two observation-only defensive filters on Misty's proposed move."""
import gzip
import json
from multiprocessing import Pool
from pathlib import Path
import subprocess
import time

import chess

from bot.agents import REGISTRY
from bot.misty_clock import game_phase
from bot.possibility import PossibilityTracker
from bot.safety import apply_move, king_safety, material_score
from harness.arena_data import NEUMAN_ID, iter_positions, parse_replay
from harness.arena_diagnose import loses
from referee import fow_moves, observation

FIELD = Path("docs/results/2026-12-06-arena-field")
OUT = Path("docs/results/2026-12-06-misty-defense")
CACHE = Path("data/arena-field-dec06")
# Next three unused current-version king-capturable games in each color per opponent.
# The field snapshot has no additional Knight Vision games.
HELD = "oc98bh8k 982mxb97 bu9gvrlo ct3szhm8 u6c8mbm7 v6csgc3v 6wwo1hj7 5g322enj 1dm0zy54 bpj41kf9 z6nb8buo iflpl9g8".split()


def defend(view, side, moves, proposed, tracker):
    """Return conservative and minimum-exposure choices, retaining Misty's move on a risk tie."""
    ranked = []
    for move in moves:
        cells = apply_move(view, move, side)
        report = king_safety(cells, side, tracker)
        risk = (report.known_loss, len(report.exposed))
        ranked.append((risk, move != proposed, -material_score(view, cells, move, side), move.uci(), move))
    risk, _, _, _, best = min(ranked)
    return (best if risk == (False, 0) else proposed), best


def evaluate(task):
    """Score counterfactual moves, advancing the trackers only along the recorded game."""
    game_id, frozen = task
    replay = json.loads((CACHE / f"{game_id}.json").read_text())
    g = parse_replay(replay)
    assert g.id == game_id and NEUMAN_ID in (g.white_id, g.black_id)
    side = g.white_id == NEUMAN_ID
    agent = REGISTRY["misty_clock"](side, 180, 2, 31, strict=True)
    tracker = PossibilityTracker(side)
    rows = []
    for ply, (board, played, _) in enumerate(iter_positions(g)):
        frame = replay["frames"][ply]
        view = observation(board, side)
        assert view == frame["white" if side else "black"]
        agent.observe(view)
        tracker.on_observation(view, ply, agent.last_move, agent.tracker.previous)
        if side != board.turn:
            continue
        if frozen:
            base = chess.Move.from_uci(frozen[ply]["selected"])
        else:
            base = agent._select(frame["clocks"][0 if side else 1])
        phase = game_phase(view, side, ply)
        safe, minimum = (base, base) if phase == "opening" else defend(
            view, side, agent.tracker.legal_moves(), base, tracker)
        legal = fow_moves(board)
        row = dict(game=g.id, ply=ply, team=g.black if side else g.white,
                   phase=phase, sample="original" if frozen else "holdout",
                   safe_exists=any(not loses(board, m) for m in legal))
        for name, move in (("played", played), ("base", base), ("conservative", safe), ("minimum", minimum)):
            assert move in legal
            row[name] = move.uci()
            row[name + "_loss"] = loses(board, move)
        if frozen:
            assert row["base_loss"] == frozen[ply]["misty_loss"]
            assert row["played_loss"] == frozen[ply]["historical_loss"]
        rows.append(row)
        agent.record(played)
    return rows


def main():
    """Read the frozen choices, fetch missing replays, and save scored moves for audit."""
    original = {}
    for row in json.loads((FIELD / "decisions.json").read_text()):
        original.setdefault(row["game"], {})[row["ply"]] = row
    assert not set(original).intersection(HELD)
    tasks = list(original.items()) + [(game, {}) for game in HELD]
    CACHE.mkdir(exist_ok=True, parents=True)
    for game_id, _ in tasks:
        path = CACHE / f"{game_id}.json"
        if not path.exists():
            time.sleep(1.1)
            data = subprocess.check_output(["curl", "-fsSL", "--max-time", "30", "--retry", "4",
                                            f"https://6s890.lids.mit.edu/api/games/{game_id}"])
            assert json.loads(data)["id"] == game_id
            path.write_bytes(data)
    OUT.mkdir(exist_ok=True, parents=True)
    with Pool(3) as pool, gzip.open(OUT / "decisions.jsonl.gz", "wt") as file:
        for rows in pool.imap(evaluate, tasks):
            for row in rows:
                file.write(json.dumps(row) + "\n")


if __name__ == "__main__":
    main()
