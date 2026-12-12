"""Compare opponent priors and beam pruning on recorded fog-chess games."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict, deque
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace
from itertools import islice
import json
from pathlib import Path
from random import Random
from time import perf_counter

import chess

from bot.observation_policy import ObservationPolicy
from bot.opponent_belief_tree import World, advance, initial_belief
from bot.particles import CaptureModel, FeatureModel
from referee import FowBoard, fow_moves, position_key

CONFIGS = {
    "capture-top": ("capture", "top"),
    "original-top": ("original", "top"),
    "expanded-top": ("expanded", "top"),
    "tempered-top": ("tempered", "top"),
    "mixture-top": ("mixture", "top"),
    "expanded-unique": ("expanded", "unique"),
    "expanded-mass": ("expanded", "mass"),
    "expanded-mass-diverse": ("expanded", "mass-diverse"),
    "expanded-mass-systematic": ("expanded", "mass-systematic"),
    "expanded-diverse": ("expanded", "diverse"),
    "expanded-systematic": ("expanded", "systematic"),
}


class Tempered:
    """Flatten the legal-move probability weights at temperature 1.5."""

    def __init__(self, prior):
        self.prior = prior

    def weights(self, board, moves):
        return [weight ** (2 / 3) for weight in self.prior.weights(board, moves)]


class Mixture:
    """Mix separately normalized observation and fitted feature priors."""

    def __init__(self, prior):
        self.prior = prior
        self.features = FeatureModel()

    def weights(self, board, moves):
        model = self.prior.weights(board, moves)
        feature = self.features.weights(board, moves)
        total = sum(feature)
        return [0.75 * p + 0.25 * f / total for p, f in zip(model, feature)]


def load_prior(name: str, original: Path, expanded: Path):
    """Load a move prior independently of the beam selector."""
    if name == "capture":
        return CaptureModel()
    if name == "original":
        return ObservationPolicy.load(original)
    policy = ObservationPolicy.load(expanded)
    if name == "tempered":
        return Tempered(policy)
    if name == "mixture":
        return Mixture(policy)
    return policy


def board_key(board: chess.Board) -> tuple:
    """Identify a board by placement, turn, rule rights, and fifty-move clock."""
    return position_key(board), board.halfmove_clock


def group_boards(ranked: list[World], aggregate: bool) -> list[World]:
    """Keep the best history for each board, optionally transferring summed mass."""
    representatives = {}
    mass = defaultdict(float)
    for world in ranked:
        key = board_key(world.board)
        representatives.setdefault(key, world)
        if aggregate:
            mass[key] += world.weight
    if not aggregate:
        return list(representatives.values())
    grouped = [replace(world, weight=mass[key]) for key, world in representatives.items()]
    return sorted(grouped, key=lambda world: -world.weight)


def heavy_piece_key(world: World, side: chess.Color) -> tuple:
    """Group worlds by the opponent's king, queen and rook squares."""
    board = world.board
    return tuple(int(board.pieces(piece, not side))
                 for piece in (chess.KING, chess.QUEEN, chess.ROOK))


def diverse(ranked: list[World], width: int, side: chess.Color) -> list[World]:
    """Reserve a quarter of slots for distinct heavy-piece placements."""
    core = ranked[:width - width // 4]
    covered = {heavy_piece_key(w, side) for w in core}
    queues = {}
    for world in ranked[len(core):]:
        queues.setdefault(heavy_piece_key(world, side), deque()).append(world)
    keys = [key for key in queues if key not in covered] + [key for key in queues if key in covered]
    selected = list(core)
    while keys and len(selected) < width:
        for key in keys:
            selected.append(queues[key].popleft())
            if len(selected) == width:
                break
        keys = [key for key in keys if queues[key]]
    return sorted(selected, key=lambda world: -world.weight)


def systematic(ranked: list[World], width: int, rng: Random) -> list[World]:
    """Keep the best 75% of slots and draw the rest systematically from tail mass."""
    if len(ranked) <= width or width < 4:
        return ranked[:width]
    size = width // 4
    core = ranked[:width-size]
    tail = ranked[len(core):]
    stride = sum(w.weight for w in tail) / size
    target = rng.random() * stride
    cursor, cumulative = 0, tail[0].weight
    indices = set()
    for _ in range(size):
        while cumulative < target and cursor + 1 < len(tail):
            cursor += 1
            cumulative += tail[cursor].weight
        indices.add(cursor)
        target += stride
    indices.update(islice((i for i in range(len(tail)) if i not in indices), size - len(indices)))
    return core + [tail[i] for i in sorted(indices)]


def mass_diverse(ranked: list[World], width: int, side: chess.Color) -> list[World]:
    """Aggregate duplicate-board mass before reserving heavy-piece diversity."""
    grouped = group_boards(ranked, True)
    return diverse(grouped, width, side)


def mass_systematic(ranked: list[World], width: int, rng: Random) -> list[World]:
    """Systematically fill tail slots after aggregating each board's mass."""
    grouped = group_boards(ranked, True)
    return systematic(grouped, width, rng)


def select(worlds: list[World], width: int, method: str, side: chess.Color, rng: Random) -> list[World]:
    """Select and normalize worlds without using the actual board."""
    if method == "unique":
        chosen = group_boards(worlds, False)[:width]
    elif method == "mass":
        chosen = group_boards(worlds, True)[:width]
    elif method == "diverse":
        chosen = diverse(group_boards(worlds, True), width, side)
    elif method == "mass-diverse":
        chosen = mass_diverse(worlds, width, side)
    elif method == "mass-systematic":
        chosen = mass_systematic(worlds, width, rng)
    elif method == "systematic":
        chosen = systematic(worlds, width, rng)
    else:
        chosen = worlds[:width]
    total = sum(world.weight for world in chosen)
    return [replace(world, weight=world.weight/total) for world in chosen]


def snapshot(worlds: list[World], truth: FowBoard) -> dict:
    """Measure board rank, exact history rank, mass, and duplicate occupancy."""
    target = board_key(truth)
    keys = [board_key(world.board) for world in worlds]
    matching = [index for index, key in enumerate(keys) if key == target]
    histories = [i+1 for i in matching if worlds[i].board.move_stack == truth.move_stack]
    return dict(size=len(worlds), unique=len(set(keys)),
                rank=matching[0]+1 if matching else None,
                history_rank=histories[0] if histories else None,
                mass=sum(worlds[i].weight for i in matching))


def run(job: tuple) -> dict:
    """Replay one configuration with separate truth used only for measurement."""
    path, config, width, limit, original, expanded, fold = job
    game = json.loads(path.read_text())
    side = game["white"] == "NeuMan"
    color = "white" if side else "black"
    prior_name, method = CONFIGS[config]
    prior = load_prior(prior_name, original, expanded)
    rng = Random(f"21:{game['id']}")
    truth = FowBoard()
    worlds = initial_belief()
    states = []
    frames = game["frames"]
    started = perf_counter()
    for frame in frames[1:min(limit, len(frames)-2)+1]:
        move = chess.Move.from_uci(frame["move"])
        assert move in fow_moves(truth)
        known = move if truth.turn == side else None
        truth.push(move)
        t = perf_counter()
        expanded_worlds = advance(worlds, (frame[color], known), side, 2**63-1, float("inf"),
                                  keep_history=True, prior=prior)
        worlds = select(expanded_worlds, width, method, side, rng)
        elapsed = perf_counter()-t
        state = snapshot(worlds, truth)
        target = board_key(truth)
        state.update(ply=frame["ply"], decision=truth.turn == side, children=len(expanded_worlds),
                     pre_rank=next((i for i,w in enumerate(expanded_worlds,1)
                                    if board_key(w.board)==target), None), seconds=elapsed)
        states.append(state)
        if not worlds:
            break
    return dict(id=game["id"], fold=fold, config=config, width=width, plies=len(frames)-1,
                side=color, states=states, seconds=perf_counter()-started)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("replays", type=Path)
    parser.add_argument("original", type=Path)
    parser.add_argument("expanded", type=Path)
    parser.add_argument("--configs", nargs="+", choices=CONFIGS, default=list(CONFIGS))
    parser.add_argument("--widths", type=int, nargs="+", default=[48,432])
    parser.add_argument("--plies", type=int, default=40)
    parser.add_argument("--workers", type=int, default=8)
    parser.add_argument("--fold", choices=("all","development","validation"), default="all")
    args = parser.parse_args()
    manifest = json.loads((args.replays/"manifest.json").read_text())
    ids = sorted(r["id"] for r in manifest)
    development = set(Random(211).sample(ids, 40))
    jobs = []
    for width in args.widths:
        for config in args.configs:
            for key in ids:
                fold = "development" if key in development else "validation"
                if args.fold in ("all", fold):
                    jobs.append((args.replays/(key+".json"), config, width, args.plies,
                                 args.original, args.expanded, fold))
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        for row in pool.map(run, jobs):
            print(json.dumps(row, separators=(",",":")), flush=True)


if __name__ == "__main__":
    main()
