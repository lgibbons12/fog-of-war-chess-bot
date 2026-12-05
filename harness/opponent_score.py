"""Step 4 Part C: how well does an opponent model predict real arena moves?

``python -m harness.opponent_score --model features [--weights W.json] --data data/arena
[--workers 20] [--out DIR]``

For every held-out move (the newest 20% of games, plus all NeuMan games;
ADR 0022), the board before the move is rebuilt from the replay and the model
gives a weight to each of ``fow_moves(board)``. Reports, for the model and for
``uniform`` on the same moves:

- ``nll``: mean -log p(actual move) per move (lower is better);
- ``top1``: fraction of moves where the actual move had the largest weight,
  with ties broken at random (so uniform scores 1/len(moves) per move);
- 95% CIs from a bootstrap over games (moves in one game aren't independent),
  and a paired bootstrap of ``nll(model) - nll(uniform)``.

Moves missing from ``fow_moves`` are counted and skipped (expected: 0).
"""
from __future__ import annotations

import argparse
import json
import math
from multiprocessing import Pool
from pathlib import Path
import random

from bot.opponent_model import FeatureModel
from bot.particles import MODELS
from harness.arena_data import Game, iter_positions, load_replays, split_by_time
from referee import fow_moves

BOOTSTRAP = 1000


def make_model(name: str, weights: dict[str, float] | None = None):
    """A model from ``bot.particles.MODELS``; ``weights`` overrides a FeatureModel's weights."""
    if weights is not None:
        if name != "features":
            raise ValueError("--weights only applies to the features model")
        return FeatureModel(weights)
    return MODELS[name]()


def score_game(game: Game, model) -> dict:
    """Per-game sums for ``model`` and uniform: nll, top-1 hits, moves, and skipped moves."""
    nll = uni = top1 = uni_top1 = 0.0
    n = missing = 0
    for board, move, _ in iter_positions(game):
        moves = fow_moves(board)
        if move not in moves:
            missing += 1
            continue
        weights = model.weights(board, moves)
        i = moves.index(move)
        nll -= math.log(weights[i] / sum(weights))
        uni += math.log(len(moves))
        best = max(weights)
        if weights[i] == best:  # expected top-1 with ties broken at random
            top1 += 1.0 / sum(w == best for w in weights)
        uni_top1 += 1.0 / len(moves)  # expected top-1 of uniform tie-breaking
        n += 1
    return {"id": game.id, "nll": nll, "uniform_nll": uni, "top1": top1, "uniform_top1": uni_top1,
            "moves": n, "missing": missing}


def _worker(args):
    games, name, weights = args
    model = make_model(name, weights)
    return [score_game(g, model) for g in games]


def bootstrap(per_game: list[dict], key, seed: int = 0) -> tuple[float, float, float]:
    """(point, lo, hi): mean of ``key(game)`` per move, with a 95% bootstrap CI over games."""
    rng = random.Random(seed)
    total = lambda gs: sum(key(g) for g in gs) / max(sum(g["moves"] for g in gs), 1)
    draws = sorted(total([per_game[rng.randrange(len(per_game))] for _ in per_game]) for _ in range(BOOTSTRAP))
    return total(per_game), draws[int(0.025 * BOOTSTRAP)], draws[int(0.975 * BOOTSTRAP) - 1]


def score(games: list[Game], name: str, weights: dict[str, float] | None = None, workers: int = 1) -> dict:
    """Score model ``name`` on ``games`` (see module docstring). Deterministic for fixed input."""
    chunks = [games[i::workers] for i in range(workers)]
    if workers > 1:
        with Pool(workers) as pool:
            parts = pool.map(_worker, [(c, name, weights) for c in chunks])
    else:
        parts = [_worker((games, name, weights))]
    per_game = sorted((g for part in parts for g in part), key=lambda g: g["id"])
    return {
        "model": name, "weights": weights,
        "games": len(per_game), "moves": sum(g["moves"] for g in per_game),
        "missing": sum(g["missing"] for g in per_game),
        "nll": bootstrap(per_game, lambda g: g["nll"]),
        "uniform_nll": bootstrap(per_game, lambda g: g["uniform_nll"]),
        "nll_minus_uniform": bootstrap(per_game, lambda g: g["nll"] - g["uniform_nll"]),
        "top1": bootstrap(per_game, lambda g: g["top1"]),
        "uniform_top1": bootstrap(per_game, lambda g: g["uniform_top1"]),
        "per_game": per_game,
    }


def format_result(r: dict) -> str:
    """One readable block for a ``score`` result."""
    ci = lambda t: f"{t[0]:.4f} [{t[1]:.4f}, {t[2]:.4f}]"
    return (f"model={r['model']}  games={r['games']}  moves={r['moves']}  missing={r['missing']}\n"
            f"  nll      {ci(r['nll'])}   uniform {ci(r['uniform_nll'])}\n"
            f"  nll - uniform  {ci(r['nll_minus_uniform'])}\n"
            f"  top1     {ci(r['top1'])}   uniform {ci(r['uniform_top1'])}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--model", required=True, choices=sorted(MODELS))
    parser.add_argument("--weights", type=Path, help="JSON {feature: weight} for the features model")
    parser.add_argument("--data", type=Path, default=Path("data/arena"))
    parser.add_argument("--workers", type=int, default=1)
    parser.add_argument("--out", type=Path, help="write score.json here")
    args = parser.parse_args()
    weights = json.loads(args.weights.read_text()) if args.weights else None
    games, skipped = load_replays(args.data)
    _, held_out = split_by_time(games)
    result = score(held_out, args.model, weights, args.workers)
    print(f"{len(games)} games loaded ({len(skipped)} skipped); scoring {len(held_out)} held-out games")
    print(format_result(result))
    if args.out:
        args.out.mkdir(parents=True, exist_ok=True)
        (args.out / f"score_{args.model}.json").write_text(json.dumps(result, indent=1))


if __name__ == "__main__":
    main()
