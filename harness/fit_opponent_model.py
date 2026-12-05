"""Step 4 Part D: fit ``FeatureModel`` weights to arena replays by maximum likelihood.

``python -m harness.fit_opponent_model --data data/arena --out DIR [--workers 20]
[--max-positions 100000] [--l2 1.0] [--seed 0] [--features a,b,...]``

The model is a softmax over each position's ``fow_moves``: p(move) is
proportional to ``exp(w . f(board, move))`` (``bot.opponent_model.features``).
The fit uses only the *fitting* split (oldest 80%, no NeuMan games; ADR 0022).
Positions are subsampled deterministically to at most ``--max-positions``.
Optimization is Newton's method on the L2-penalized log-likelihood, which is
concave, so the optimum is unique.

Writes ``weights.json``, ``fit.json`` (iterations, train nll, settings) and
``held_out.txt`` (the Part C score of the fitted weights), and prints the
weights as a dict literal to paste into ``V2_WEIGHTS``. Requires numpy
(dev-only, ``requirements-dev.txt``).
"""
from __future__ import annotations

import argparse
import json
from multiprocessing import Pool
from pathlib import Path
import random

import numpy as np

from bot.opponent_model import FEATURES, features
from harness.arena_data import Game, iter_positions, load_replays, split_by_time
from harness.opponent_score import format_result, score
from referee import fow_moves


def _extract(args) -> tuple[list[list[float]], list[int], list[int]]:
    """Feature rows, moves per position, and actual-move index for sampled positions of ``games``."""
    games, rate, seed = args
    rows, sizes, actual = [], [], []
    for game in games:
        rng = random.Random(f"{seed}:{game.id}")
        for board, move, _ in iter_positions(game):
            if rng.random() >= rate:
                continue
            moves = fow_moves(board)
            if move not in moves:
                continue
            rows.extend(features(board, m) for m in moves)
            sizes.append(len(moves))
            actual.append(moves.index(move))
    return rows, sizes, actual


def extract(games: list[Game], max_positions: int, seed: int, workers: int):
    """(X, offsets, actual_rows): the design matrix, start row per position, and actual-move rows."""
    total = sum(len(g.moves) for g in games)
    rate = min(1.0, max_positions / max(total, 1))
    chunks = [games[i::workers] for i in range(workers)]
    if workers > 1:
        with Pool(workers) as pool:
            parts = pool.map(_extract, [(c, rate, seed) for c in chunks])
    else:
        parts = [_extract((games, rate, seed))]
    rows, sizes, actual = [], [], []
    for r, s, a in parts:
        rows += r
        sizes += s
        actual += a
    X = np.asarray(rows, dtype=np.float64)
    offsets = np.concatenate([[0], np.cumsum(sizes)[:-1]]).astype(np.int64)
    return X, offsets, offsets + np.asarray(actual, dtype=np.int64)


def fit(X: np.ndarray, offsets: np.ndarray, actual_rows: np.ndarray, l2: float,
        max_iter: int = 50, tol: float = 1e-7) -> tuple[np.ndarray, list[dict]]:
    """Newton's method for the L2-penalized softmax log-likelihood; returns (w, history)."""
    n_pos, n_feat = len(offsets), X.shape[1]
    group = np.repeat(np.arange(n_pos), np.diff(np.append(offsets, len(X))))
    target = X[actual_rows].sum(axis=0)

    def objective(w):
        """(penalized negative log-likelihood, per-move probabilities, mean train nll)."""
        s = X @ w
        smax = np.maximum.reduceat(s, offsets)
        e = np.exp(s - smax[group])
        z = np.add.reduceat(e, offsets)
        nll_sum = -(s[actual_rows].sum() - (np.log(z) + smax).sum())
        return nll_sum + 0.5 * l2 * w @ w, e / z[group], nll_sum / n_pos

    w = np.zeros(n_feat)
    value, p, nll = objective(w)
    history = []
    for it in range(max_iter):
        mu = np.add.reduceat(p[:, None] * X, offsets)                    # per-position E[x]
        grad = target - mu.sum(axis=0) - l2 * w                          # ascent direction
        hess = (X * p[:, None]).T @ X - mu.T @ mu + l2 * np.eye(n_feat)  # negative Hessian
        step = np.linalg.solve(hess, grad)
        t = 1.0
        while True:  # backtracking: accept only steps that decrease the objective
            new_value, new_p, new_nll = objective(w + t * step)
            if new_value <= value - 1e-4 * t * (grad @ step) or t < 1e-8:
                break
            t *= 0.5
        w, value, p, nll = w + t * step, new_value, new_p, new_nll
        history.append({"iter": it, "train_nll": float(nll), "step": float(t * np.linalg.norm(step)), "t": t})
        if t * np.linalg.norm(step) < tol:
            break
    return w, history


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--data", type=Path, default=Path("data/arena"))
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--workers", type=int, default=1)
    parser.add_argument("--max-positions", type=int, default=100_000)
    parser.add_argument("--l2", type=float, default=1.0)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--features", help="comma-separated subset of FEATURES to fit (others stay 0)")
    args = parser.parse_args()
    games, skipped = load_replays(args.data)
    fit_games, held_out = split_by_time(games)
    X, offsets, actual_rows = extract(fit_games, args.max_positions, args.seed, args.workers)
    names = list(FEATURES) if not args.features else args.features.split(",")
    unknown = set(names) - set(FEATURES)
    if unknown:
        parser.error(f"unknown features: {sorted(unknown)}")
    cols = [FEATURES.index(n) for n in names]
    w, history = fit(X[:, cols], offsets, actual_rows, args.l2)
    weights = {n: round(float(v), 4) for n, v in zip(names, w)}
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "weights.json").write_text(json.dumps(weights, indent=1))
    info = {"games_loaded": len(games), "skipped": len(skipped), "fit_games": len(fit_games),
            "held_out_games": len(held_out), "positions": int(len(offsets)), "rows": int(len(X)),
            "l2": args.l2, "seed": args.seed, "max_positions": args.max_positions,
            "fit_cutoff": fit_games[-1].created_at if fit_games else None, "history": history}
    (args.out / "fit.json").write_text(json.dumps(info, indent=1))
    print(f"fit on {len(offsets)} positions from {len(fit_games)} games; "
          f"train nll -> {history[-1]['train_nll']:.4f} "
          f"in {len(history)} iterations")
    print("V2_WEIGHTS = " + json.dumps(weights, indent=4))
    result = score(held_out, "features", weights, args.workers)
    report = format_result(result)
    (args.out / "held_out.txt").write_text(report + "\n")
    print(report)


if __name__ == "__main__":
    main()
