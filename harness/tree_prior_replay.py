"""Measure opponent priors on full arena replays with recorded own moves."""
from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor
import json
from pathlib import Path
from time import perf_counter

import chess

from bot.opponent_belief_tree import World, advance, initial_belief
from bot.particles import CaptureModel, FeatureModel, OpponentModel
from referee import FowBoard, fow_moves, observation, position_key


def load_prior(name: str, weights: Path | None = None) -> OpponentModel:
    """Load a replay or candidate prior."""
    if name == "capture":
        return CaptureModel()
    if name == "features":
        return FeatureModel()
    if weights is None:
        raise ValueError("An observation policy path is required")
    from bot.observation_policy import ObservationPolicy
    return ObservationPolicy.load(weights)


def attackers(board: chess.Board, side: chess.Color) -> frozenset[tuple[chess.Square, chess.PieceType]]:
    """Identify pieces that can immediately capture the given side's king."""
    king = board.king(side)
    if king is None:
        return frozenset()
    return frozenset((square, board.piece_type_at(square))
                     for square in board.attackers(not side, king))


def matches_final_threat(world: World, move: chess.Move, side: chess.Color,
                         actual_attackers: frozenset[tuple[chess.Square, chess.PieceType]]) -> bool:
    """Check whether a world predicts an actual fatal attacker after the move."""
    board = world.board
    if move not in fow_moves(board):
        return False
    board.push(move)
    try:
        return bool(attackers(board, side) & actual_attackers)
    finally:
        board.pop()


def run_game(job: tuple[Path, str, int, Path | None]) -> dict:
    """Track first truth loss and beam collapse, replaying until collapse."""
    path, name, width, weights = job
    replay = json.loads(path.read_text())
    side = replay["white"] == "NeuMan"
    view_key = "white" if side else "black"
    prior = load_prior(name, weights)
    board = FowBoard()
    worlds = initial_belief()
    states = []
    lost = replay["reason"] == "King capturable" and replay["result"] == ("0-1" if side else "1-0")
    final_threat = False if lost else None
    started = perf_counter()
    for frame in replay["frames"][1:]:
        move = chess.Move.from_uci(frame["move"])
        known = move if board.turn == side else None
        assert move in fow_moves(board)
        board.push(move)
        assert frame[view_key] == observation(board, side)
        if lost and frame["ply"] == len(replay["frames"]) - 1:
            actual_attackers = attackers(board, side)
            final_threat = any(matches_final_threat(world, move, side, actual_attackers)
                               for world in worlds)
        worlds = advance(worlds, (frame[view_key], known), side, width, float("inf"),
                         keep_history=True, prior=prior)
        truth = position_key(board), board.halfmove_clock
        ranks = [rank for rank, world in enumerate(worlds, 1)
                 if (position_key(world.board), world.board.halfmove_clock) == truth]
        states.append([len(worlds), ranks[0] if ranks else None])
        if not worlds:
            break
    return dict(id=replay["id"], model=name, width=width, plies=len(replay["frames"]) - 1,
                states=states, final_threat=final_threat, seconds=perf_counter() - started)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("replays", type=Path)
    parser.add_argument("--models", nargs="+", default=["capture", "features"],
                        choices=["capture", "features", "observation"])
    parser.add_argument("--widths", type=int, nargs="+", default=[48, 144, 432])
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--weights", type=Path)
    parser.add_argument("--retained-results", type=Path, nargs="+",
                        help="Recheck final threats only on losses with a nonempty pre-move beam")
    args = parser.parse_args()
    if min(args.widths) < 1 or args.workers < 1:
        parser.error("Beam widths and worker count must be positive")
    if "observation" in args.models and args.weights is None:
        parser.error("--weights is required for the observation model")
    games = {g["id"]: g for g in json.loads((args.replays / "manifest.json").read_text())}
    if args.retained_results:
        eligible = set()
        for dataset in args.retained_results:
            for line in dataset.read_text().splitlines():
                row = json.loads(line)
                if row["model"] not in args.models or row["width"] not in args.widths:
                    continue
                pre_move = row["plies"] - 1
                game = games[row["id"]]
                loss = game["reason"] == "King capturable" and game["result"] == (
                    "0-1" if game["white"] == "NeuMan" else "1-0")
                if (loss and pre_move > 0 and len(row["states"]) >= pre_move
                        and row["states"][pre_move - 1][0]):
                    eligible.add((row["id"], row["model"], row["width"]))
    else:
        eligible = {(game_id, model, width) for game_id in games
                    for model in args.models for width in args.widths}
    jobs = [(args.replays / (game_id + ".json"), model, width, args.weights)
            for game_id, model, width in sorted(eligible)]
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        for result in pool.map(run_game, jobs):
            print(json.dumps(result), flush=True)


if __name__ == "__main__":
    main()
