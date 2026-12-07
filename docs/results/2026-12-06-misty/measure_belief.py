"""Evaluate position coverage on early plies of eight completed public games."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import random
import time

import chess

from bot.misty_belief import MistyBelief
from harness.arena_data import iter_positions, load_replays
from referee import observation, position_key

GAME_IDS = {"3e8wt28k", "3id3ssja", "6gssyt2a", "eqp13lfd", "f1kimjgx", "j375g7da",
            "rhu2309d", "vuc91zdf"}


def main(directory: Path, *, coverage: bool, belief_seconds: float | None) -> None:
    """Replay the fixed eight-game sample, measuring both sides without move search."""
    games, _ = load_replays(directory)
    sample = [game for game in games if game.id in GAME_IDS]
    missing = GAME_IDS - {game.id for game in sample}
    if missing:
        raise ValueError(f"Missing sample replays {', '.join(sorted(missing))}")
    for game in sample:
        for side in (chess.WHITE, chess.BLACK):
            belief = MistyBelief(side, random.Random(0), coverage=coverage)
            pending = []
            previous_move = None
            for ply, (board, move, _) in enumerate(iter_positions(game)):
                if ply >= 24:
                    break
                pending.append((observation(board, side), previous_move if board.turn != side else None))
                previous_move = move
                if board.turn != side:
                    continue
                started = time.perf_counter()
                cap_hits = deadline_hits = 0
                duration = belief_seconds if belief_seconds is not None else (0.378 if ply < 8 else 0.45)
                deadline = started + duration
                for view, own_move in pending:
                    if not belief.depleted:
                        belief.update(view, own_move, deadline=deadline)
                        cap_hits += belief.last_cap_hit
                        deadline_hits += belief.last_deadline_hit
                pending.clear()
                elapsed = time.perf_counter() - started
                truth_key = position_key(board)
                covered = any(position_key(world) == truth_key for world in belief.boards)
                result = {"game": game.id, "side": "white" if side else "black", "ply": ply,
                          "worlds": len(belief.boards), "cap_hits": cap_hits,
                          "deadline_hits": deadline_hits, "seconds": round(elapsed, 6), "covered": covered}
                if belief_seconds is not None:
                    result["recoveries"] = belief.reserve_recoveries
                print(json.dumps(result), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--coverage", action="store_true")
    parser.add_argument("--belief-seconds", type=float)
    args = parser.parse_args()
    main(args.directory, coverage=args.coverage, belief_seconds=args.belief_seconds)
