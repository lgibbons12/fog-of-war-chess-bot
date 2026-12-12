"""Fit and evaluate a conditional legal-move softmax on public arena replays."""
from __future__ import annotations

import argparse
from collections import Counter
from collections.abc import Iterable, Iterator
import gzip
import json
from pathlib import Path
from random import Random

import chess
import numpy as np
from scipy.optimize import minimize
from scipy.sparse import csr_matrix

from bot.observation_policy import ObservationPolicy, move_features, move_key
from bot.particles import CaptureModel, FeatureModel
from referee import FowBoard, fow_moves, observation


def replay_games(directory: Path) -> dict[str, dict]:
    """Read unique arena games while ignoring manifests and derived data."""
    games = {}
    for path in sorted(directory.rglob("*.json")):
        game = json.loads(path.read_text())
        if not isinstance(game, dict) or not {"id", "frames", "white", "black"} <= game.keys():
            continue
        if game.get("reason") not in {"King capturable", "Threefold repetition", "50-move rule",
                                      "No legal moves", "Move limit reached"}:
            continue
        if game.get("white") == game.get("black"):
            continue
        games[game["id"]] = game
    return games


def examples(games: Iterable[dict], *, opponent_only: bool = False) -> Iterator[tuple]:
    """Yield mover-visible inputs, the available move menu, and the choice."""
    for game in games:
        board = FowBoard()
        recent = {chess.WHITE: [], chess.BLACK: []}
        frames = game["frames"]
        for ply, frame in enumerate(frames[1:]):
            side = board.turn
            color = "white" if side else "black"
            move = chess.Move.from_uci(frame["move"])
            menu = fow_moves(board)
            if move not in menu:
                raise ValueError(f"{game['id']} ply {ply}: recorded move outside legal menu")
            view = frames[ply][color]
            if view != observation(board, side):
                raise ValueError(f"{game['id']} ply {ply}: recorded view disagrees with referee")
            if not opponent_only or game[color] != "NeuMan":
                previous_view = frames[max(0, ply - 1)][color]
                yield board, view, previous_view, side, ply, tuple(recent[side]), menu, menu.index(move)
            recent[side] = [*recent[side][-1:], move_key(move, side)]
            board.push(move)


def fit(games: Iterable[dict], iterations: int, l2: float) -> tuple[ObservationPolicy, dict]:
    """Fit grouped cross-entropy with L2 regularization over legal moves."""
    vocabulary = {}
    columns, rows, starts, choices = [], [0], [], []
    for board, view, previous_view, side, ply, recent, menu, actual in examples(games):
        starts.append(len(rows) - 1)
        choices.append(starts[-1] + actual)
        for move in menu:
            columns.extend(vocabulary.setdefault(key, len(vocabulary))
                           for key in move_features(view, previous_view, side, ply, recent, move, board))
            rows.append(len(columns))
    if not choices:
        raise ValueError("Training set has no moves")
    matrix = csr_matrix((np.ones(len(columns)), columns, rows),
                        shape=(len(rows) - 1, len(vocabulary)))
    starts, choices = np.asarray(starts), np.asarray(choices)
    lengths = np.diff(starts, append=matrix.shape[0])
    selected_counts = np.asarray(matrix[choices].sum(axis=0)).ravel()
    active = {key: index for key, index in vocabulary.items()
              if not key.startswith(("last_move:", "last_two:")) or selected_counts[index] >= 2}
    matrix = matrix[:, list(active.values())]

    def loss_gradient(weights):
        logits = matrix @ weights
        offset = np.maximum.reduceat(logits, starts)
        logits -= np.repeat(offset, lengths)
        exponents = np.exp(logits)
        denominators = np.add.reduceat(exponents, starts)
        loss = (np.log(denominators) - logits[choices]).sum() + l2 * np.dot(weights, weights) / 2
        residual = exponents / np.repeat(denominators, lengths)
        residual[choices] -= 1
        return loss, matrix.T @ residual + l2 * weights

    result = minimize(loss_gradient, np.zeros(len(active)), method="L-BFGS-B", jac=True,
                      options={"maxiter": iterations})
    if not np.isfinite(result.fun):
        raise RuntimeError(result.message)
    return ObservationPolicy({key: round(float(weight), 6) for key, weight in zip(active, result.x)}), dict(
        examples=len(choices), features=len(active), iterations=result.nit, converged=bool(result.success),
        optimizer_message=str(result.message), objective=float(result.fun))


def evaluate(policy: ObservationPolicy, games: Iterable[dict],
             reference: ObservationPolicy | None = None) -> dict:
    """Score matching held-out moves and bootstrap the paired difference by game."""
    models = {"capture": CaptureModel(), "features": FeatureModel(), "observation": policy}
    if reference is not None:
        models["reference"] = reference
    records = []
    by_phase = {phase: Counter() for phase in ("opening", "middle", "late")}
    for game in games:
        scores = {name: Counter() for name in models}
        count = 0
        for board, _, _, _, ply, _, menu, actual in examples((game,), opponent_only=True):
            count += 1
            phase = "opening" if ply < 20 else "middle" if ply < 60 else "late"
            by_phase[phase]["moves"] += 1
            for name, model in models.items():
                weights = model.weights(board, menu)
                loss = float(-np.log(weights[actual] / sum(weights)))
                scores[name]["loss"] += loss
                scores[name]["correct"] += max(range(len(menu)), key=weights.__getitem__) == actual
                by_phase[phase][name] += loss
        if count:
            records.append(dict(id=game["id"], moves=count, scores=scores))
    total = sum(record["moves"] for record in records)
    if not total:
        raise ValueError("Holdout set has no opposing moves")
    result = dict(examples=total, models={
        name: dict(nll=sum(r["scores"][name]["loss"] for r in records) / total,
                   top1=sum(r["scores"][name]["correct"] for r in records) / total)
        for name in models
    })
    if reference is not None:
        paired = [(r["moves"], r["scores"]["observation"]["loss"] - r["scores"]["reference"]["loss"])
                  for r in records]
        rng = Random(21)
        estimates = []
        for _ in range(5000):
            draw = rng.choices(paired, k=len(paired))
            estimates.append(sum(delta for _, delta in draw) / sum(moves for moves, _ in draw))
        estimates.sort()
        result["paired_nll_delta_vs_reference"] = dict(
            mean=sum(delta for _, delta in paired) / total,
            ci95=[estimates[125], estimates[4874]],
            replicates=len(estimates),
            seed=21,
        )
        result["per_game"] = records
        result["by_phase"] = {
            phase: dict(moves=scores["moves"],
                        nll={name: scores[name] / scores["moves"] for name in models})
            for phase, scores in by_phase.items() if scores["moves"]
        }
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("training", type=Path)
    parser.add_argument("holdout", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--extra-training", type=Path, action="append", default=[])
    parser.add_argument("--reference", type=Path)
    parser.add_argument("--iterations", type=int, default=250)
    parser.add_argument("--l2", type=float, default=4.0)
    args = parser.parse_args()
    if args.iterations < 1 or args.l2 <= 0 or not np.isfinite(args.l2):
        parser.error("Iterations and finite L2 strength must be positive")
    holdout = replay_games(args.holdout)
    training = {}
    for directory in (args.training, *args.extra_training):
        training.update((key, game) for key, game in replay_games(directory).items() if key not in holdout)
    if not holdout or not training:
        parser.error("Both disjoint replay sets must contain games")
    policy, train_stats = fit(training.values(), args.iterations, args.l2)
    payload = json.dumps({"version": 2, "uniform_mass": policy.uniform_mass,
                          "coefficients": policy.coefficients}, separators=(",", ":")) + "\n"
    args.output.write_bytes(gzip.compress(payload.encode(), mtime=0))
    reference = ObservationPolicy.load(args.reference) if args.reference else None
    print(json.dumps(dict(training_ids=list(training), holdout_ids=list(holdout),
                          training=train_stats, holdout=evaluate(policy, holdout.values(), reference)), indent=2))


if __name__ == "__main__":
    main()
