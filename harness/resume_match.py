"""Finish an interrupted ``harness.cli`` match from its saved replays.

    python -m harness.resume_match A B --pairs P --seed S --replays DIR/seedS [--workers N] [--out FILE.jsonl]

Plays only the (pair, color) games whose replay file ``pair#####_a<color>.json`` is
missing, with the same ``pair_seeds`` as ``harness.cli``, so the finished set is the
same set of games a single uninterrupted run would play (wall-clock cutoffs aside).
Then scores every game in DIR, prints the harness.cli-style score lines and writes
one ``GameSummary`` per game to ``--out``.
"""
from __future__ import annotations

import argparse
from dataclasses import asdict
import json
import multiprocessing
import os
from pathlib import Path

from harness.match import GameSummary, _play_task, pair_seeds
from harness.stats import reason_histogram, score_with_ci, wdl


def summary_from_replay(path: Path, agent_a: str, pair: int, a_color: str) -> GameSummary:
    replay = json.loads(path.read_text())
    assert replay[a_color] == agent_a, f"{path}: {a_color} is {replay[a_color]}, not {agent_a}"
    times = replay["thinkSeconds"][a_color]
    return GameSummary(pair, a_color, replay["result"], replay["reason"], replay["plies"],
                       sum(times), max(times, default=0.0))


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("agent_a")
    parser.add_argument("agent_b")
    parser.add_argument("--pairs", type=int, required=True)
    parser.add_argument("--seed", type=int, required=True)
    parser.add_argument("--replays", required=True)
    parser.add_argument("--workers", type=int, default=os.cpu_count())
    parser.add_argument("--max-plies", type=int, default=1000)
    parser.add_argument("--out", default=None)
    args = parser.parse_args(argv)
    root = Path(args.replays)
    root.mkdir(parents=True, exist_ok=True)
    tasks = []
    for pair in range(args.pairs):
        seed_a, seed_b = pair_seeds(args.seed, pair)
        for a_color in ("white", "black"):
            if not (root / f"pair{pair:05d}_a{a_color}.json").exists():
                tasks.append((args.agent_a, args.agent_b, pair, a_color, seed_a, seed_b,
                              args.max_plies, str(root), True))
    print(f"{args.agent_a} vs {args.agent_b}: {2 * args.pairs - len(tasks)} games on disk, "
          f"{len(tasks)} to play", flush=True)
    if tasks:
        with multiprocessing.Pool(max(1, args.workers)) as pool:
            for done, summary in enumerate(pool.imap_unordered(_play_task, tasks, chunksize=1), 1):
                print(f"  {done}/{len(tasks)} pair {summary.pair} {summary.a_color} {summary.result}",
                      flush=True)
    summaries = [summary_from_replay(root / f"pair{p:05d}_a{c}.json", args.agent_a, p, c)
                 for p in range(args.pairs) for c in ("white", "black")]
    if args.out:
        Path(args.out).write_text("".join(json.dumps(asdict(s)) + "\n" for s in summaries))
    score, low, high, n = score_with_ci(summaries)
    print(f"W/D/L (A): {'/'.join(map(str, wdl(summaries)))}  ({n} games)")
    print(f"Score (A): {score:.3f}  95% CI [{low:.3f}, {high:.3f}]")
    for color in ("white", "black"):
        c_score, c_low, c_high, c_n = score_with_ci([s for s in summaries if s.a_color == color])
        print(f"  A as {color}: {c_score:.3f}  [{c_low:.3f}, {c_high:.3f}]  n={c_n}")
    print("Reasons:")
    for reason, count in reason_histogram(summaries).most_common():
        print(f"  {count:5d}  {reason}")
    print(f"Mean plies: {sum(s.plies for s in summaries) / max(len(summaries), 1):.1f}")


if __name__ == "__main__":
    main()
