"""Fit a search configuration on training games, then report it on held-out games."""
from pathlib import Path
import json
from statistics import mean, median

from bot.agents.fog_endgame_agent import WIN

ROOT = Path(__file__).parent


def read(name):
    return [json.loads(line) for line in (ROOT / name).read_text().splitlines()]


def measures(rows, config):
    choices = [r["variants"][config] for r in rows]
    deltas = [ch["value"] - r["baseline_value"] for r, ch in zip(rows, choices)]
    return dict(
        n=len(rows),
        losses=sum(ch["value"] == -WIN for ch in choices),
        baseline_losses=sum(r["baseline_value"] == -WIN for r in rows),
        changed=sum(ch["move"] != r["baseline"] for r, ch in zip(rows, choices)),
        better=sum(d > 0 for d in deltas),
        worse=sum(d < 0 for d in deltas),
        clipped_mean_delta=round(mean(max(-900, min(900, d)) for d in deltas), 2),
        seconds_median=round(median(ch["seconds"] for ch in choices), 3),
        seconds_max=round(max(ch["seconds"] for ch in choices), 3),
    )


def fit(rows):
    configurations = {key: measures(rows, key) for key in rows[0]["variants"]}
    selected = min(configurations, key=lambda key: (
        configurations[key]["losses"], -configurations[key]["clipped_mean_delta"],
        configurations[key]["seconds_median"],
    ))
    return selected, configurations


if __name__ == "__main__":
    train = read("train.final.jsonl")
    assert len(train) == 9
    selected, configurations = fit(train)
    result = {"selected": selected, "train": configurations}
    if (ROOT / "holdout.final.jsonl").exists():
        test = read("holdout.final.jsonl")
        assert not ({r["id"] for r in train} & {r["id"] for r in test})
        if len(test) == 11:
            result["holdout"] = {key: measures(test, key)
                                 for key in (selected, "stockfish_deeper")}
    guarded = ROOT / "holdout.guarded.jsonl"
    if guarded.exists():
        rows = read(guarded.name)
        if len(rows) == 11:
            result["holdout_post_fit_guard"] = measures(rows, selected)
    print(json.dumps(result, indent=2))
