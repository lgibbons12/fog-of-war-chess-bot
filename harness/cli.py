"""``python -m harness.cli A B --pairs 200 --seed 0 [1 2 ...] [--workers N] [--save-replays DIR]``.

With several seeds, prints one score line per seed and then the pooled report.
Replays go to DIR/seed<S>/ and summaries to one JSONL per seed.

Early stopping: ``--stop sprt`` or ``--stop ci`` ends each seed's match as soon as
the result is clear (rules in ``harness/sequential.py``); ``--pairs`` is then the
maximum and ``--min-pairs`` the minimum. Example, "is NEW better than BASE?":
``python -m harness.cli NEW BASE --pairs 100 --stop sprt --min-pairs 10 --seed 0``.
"""
from __future__ import annotations

import argparse
import os
import time

from harness.agents import ALL as REGISTRY  # bot agents plus harness-only opponents
from harness.match import run_match_pairs, write_jsonl
from harness.sequential import StopRule, status_line
from harness.stats import a_moves, reason_histogram, score_with_ci, wdl


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("agent_a", choices=sorted(REGISTRY))
    parser.add_argument("agent_b", choices=sorted(REGISTRY))
    parser.add_argument("--pairs", type=int, default=200)
    parser.add_argument("--seed", type=int, nargs="+", default=[0])
    parser.add_argument("--workers", type=int, default=os.cpu_count())
    parser.add_argument("--max-plies", type=int, default=1000)
    parser.add_argument("--save-replays", metavar="DIR", default=None)
    parser.add_argument("--summary", metavar="DIR", default="replays",
                        help="directory for <A>_vs_<B>_seed<S>.jsonl summaries")
    parser.add_argument("--stop", choices=["none", "sprt", "ci"], default="none",
                        help="end the match early once the result is clear (default: never)")
    parser.add_argument("--min-pairs", type=int, default=10, help="never stop before this many pairs")
    parser.add_argument("--s0", type=float, default=0.50, help="SPRT: score under H0 (default 0.50)")
    parser.add_argument("--s1", type=float, default=0.60, help="SPRT: score under H1 (default 0.60)")
    parser.add_argument("--alpha", type=float, default=0.05)
    parser.add_argument("--beta", type=float, default=0.05)
    parser.add_argument("--z", type=float, default=2.8, help="CI rule: z for the interval (default 2.8)")
    parser.add_argument("--precision", type=float, default=0.05,
                        help="CI rule: stop as 'about even' when the half-width is at most this")
    parser.add_argument("--progress-every", type=int, default=10, help="print a progress line every N pairs")
    parser.add_argument("--lenient", action="store_true",
                        help="arena-like error handling: an agent's component failures switch that component "
                             "off and other agent exceptions score a loss (default: strict, abort on any error)")
    args = parser.parse_args(argv)
    rule = None if args.stop == "none" else StopRule(
        args.stop, args.min_pairs, args.s0, args.s1, args.alpha, args.beta, args.z, args.precision)

    def progress(scores, reason):
        if rule is not None and (reason or len(scores) % max(args.progress_every, 1) == 0):
            print(f"    {status_line(scores, rule)}", flush=True)

    summaries, wall = [], 0.0
    print(f"{args.agent_a} vs {args.agent_b}: {args.pairs} pairs per seed, seeds {args.seed}")
    for seed in args.seed:
        replay_dir = os.path.join(args.save_replays, f"seed{seed}") if args.save_replays else None
        started = time.perf_counter()
        batch = run_match_pairs(args.agent_a, args.agent_b, args.pairs, seed,
                                args.workers, args.max_plies, replay_dir, strict=not args.lenient,
                                stop=rule, on_pair=progress)
        wall += time.perf_counter() - started
        write_jsonl(batch, os.path.join(args.summary, f"{args.agent_a}_vs_{args.agent_b}_seed{seed}.jsonl"))
        score, low, high, n = score_with_ci(batch)
        print(f"  seed {seed}: {score:.3f}  [{low:.3f}, {high:.3f}]  W/D/L {'/'.join(map(str, wdl(batch)))}")
        if rule is not None:
            stopped = batch.stop_reason or f"no decision by the maximum of {args.pairs} pairs"
            print(f"  seed {seed}: stopped after {len(batch) // 2} of {args.pairs} pairs: {stopped}", flush=True)
        summaries += batch

    wins, draws, losses = wdl(summaries)
    score, low, high, n = score_with_ci(summaries)
    label = "Pooled" if len(args.seed) > 1 else "Score"
    print(f"W/D/L (A): {wins}/{draws}/{losses}  ({n} games)")
    print(f"{label} (A): {score:.3f}  95% CI [{low:.3f}, {high:.3f}]")
    for color in ("white", "black"):
        c_score, c_low, c_high, c_n = score_with_ci([s for s in summaries if s.a_color == color])
        print(f"  A as {color}: {c_score:.3f}  [{c_low:.3f}, {c_high:.3f}]  n={c_n}")
    print("Reasons:")
    for reason, count in reason_histogram(summaries).most_common():
        print(f"  {count:5d}  {reason}")
    moves = sum(a_moves(s) for s in summaries)
    total = sum(s.a_think_total for s in summaries)
    peak = max((s.a_think_max for s in summaries), default=0.0)
    print(f"Mean plies: {sum(s.plies for s in summaries) / max(len(summaries), 1):.1f}")
    print(f"Think (A): mean {1000 * total / max(moves, 1):.3f} ms/move, max {1000 * peak:.3f} ms")
    print(f"Throughput: {len(summaries) / wall:.2f} games/s ({wall:.1f} s, {args.workers} workers)")


if __name__ == "__main__":
    main()
