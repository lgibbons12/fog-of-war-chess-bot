"""Summarize matched true-state replay runs and select development finalists."""
from __future__ import annotations

import argparse
from collections import defaultdict
import gzip
import json
from pathlib import Path
from random import Random
from statistics import mean, median


def rows(path: Path) -> list[dict]:
    """Read compressed per-game replay traces."""
    with gzip.open(path, "rt") as stream:
        return [json.loads(line) for line in stream]


def game_metrics(row: dict, horizon: int) -> dict:
    """Score own decisions equally within a game, including turns after collapse."""
    end = min(horizon, row["plies"] - 1)
    start = 2 if row["side"] == "white" else 1
    turns = list(range(start, end + 1, 2))
    states = {state["ply"]: state for state in row["states"]}
    ranks = [states.get(p, {}).get("rank") for p in turns]
    history = [states.get(p, {}).get("history_rank") for p in turns]
    found = [r for r in ranks if r is not None]
    pruning = next((s for s in row["states"] if s["rank"] is None), None)
    return dict(
        turns=len(turns), top6=sum(r <= 6 for r in found)/len(turns),
        top1=sum(r == 1 for r in found)/len(turns), coverage=len(found)/len(turns),
        exact_history=sum(r is not None for r in history)/len(turns),
        reciprocal_rank=sum(1/r for r in found)/len(turns),
        board_mass=sum(states.get(p, {}).get("mass",0) for p in turns)/len(turns),
        first_loss=pruning["ply"] if pruning else None,
        first_loss_from_pruning=pruning["pre_rank"] is not None if pruning else None,
        empty=any(s["size"] == 0 for s in row["states"]),
        regained_after_first_loss=any(s["rank"] is not None and s["ply"] > pruning["ply"]
                                      for s in row["states"]) if pruning else False,
        duplicate_fraction=mean(1-s["unique"]/s["size"] for s in row["states"] if s["size"]),
    )


def interval(values: list[float]) -> list[float]:
    """Resample matched games and return a percentile interval for the mean."""
    rng = Random(211)
    draws = sorted(mean(rng.choices(values, k=len(values))) for _ in range(5000))
    return [draws[125], draws[4874]]


def summarize(data: list[dict], horizon: int) -> list[dict]:
    """Compare each method with expanded top-weight pruning at the same width."""
    grouped = defaultdict(dict)
    for row in data:
        key = row["fold"], row["width"], row["config"]
        assert row["id"] not in grouped[key]
        grouped[key][row["id"]] = (row, game_metrics(row,horizon))
    averages = ("top6","top1","coverage","exact_history","reciprocal_rank","board_mass","duplicate_fraction")
    results = []
    for (fold,width,config), games in sorted(grouped.items()):
        metrics = [m for _,m in games.values()]
        base = grouped[fold,width,"expanded-top"]
        assert base.keys() == games.keys()
        differences = [m["top6"]-base[key][1]["top6"] for key,(_,m) in games.items()]
        loss = [m for m in metrics if m["first_loss"] is not None]
        results.append(dict(
            fold=fold,width=width,config=config,games=len(games),
            **{k:mean(m[k] for m in metrics) for k in averages},
            top6_delta_ci95=interval(differences),
            first_loss_games=len(loss),
            median_first_loss_ply=median(m["first_loss"] for m in loss) if loss else None,
            pruning_first_losses=sum(m["first_loss_from_pruning"] for m in loss),
            games_with_regain=sum(m["regained_after_first_loss"] for m in loss),
            empty_games=sum(m["empty"] for m in metrics),
            median_game_seconds=median(row["seconds"] for row,_ in games.values()),
        ))
    return results


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("trace", type=Path)
    parser.add_argument("--horizon", type=int, default=32)
    parser.add_argument("--finalists", action="store_true")
    args = parser.parse_args()
    result = summarize(rows(args.trace),args.horizon)
    if args.finalists:
        assert all(r["fold"]=="development" for r in result)
        scores = defaultdict(list)
        for row in result:
            if row["config"] not in ("capture-top","original-top","expanded-top"):
                scores[row["config"]].append(row["top6"])
        for name in sorted(scores,key=lambda name: (-mean(scores[name]), name))[:2]:
            print(name)
    else:
        print(json.dumps(result,indent=2))


if __name__ == "__main__":
    main()
