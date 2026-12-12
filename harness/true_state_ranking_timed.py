"""Check ranking finalists using the production tree preflight deadline."""
from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor
import json
from pathlib import Path
from random import Random

from bot.agents import opponent_tree_agent
from bot.opponent_belief_tree import advance, check_time
from harness.tree_prior_timed import replay
from harness.true_state_ranking import CONFIGS, load_prior, select


def evaluate(job: tuple) -> list[dict]:
    """Replay one game's candidates on one worker, restoring the original hook."""
    path, configs, original, expanded, limit = job
    results = []
    for config in configs:
        prior_name, method = CONFIGS[config]
        prior = load_prior(prior_name, original, expanded)

        def experimental_advance(worlds, view, side, width, deadline, *, keep_history, prior):
            children = advance(worlds, view, side, 2**63-1, deadline,
                               keep_history=keep_history, prior=prior)
            rng = Random(f"21:{path.stem}:{worlds[0].board.ply()+1}")
            chosen = select(children, width, method, side, rng)
            check_time(deadline)
            return chosen

        if method != "top":
            opponent_tree_agent.advance = experimental_advance
        try:
            results.append(dict(config=config, **replay(path, prior, limit)))
        finally:
            opponent_tree_agent.advance = advance
    return results


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("replays", type=Path)
    parser.add_argument("original", type=Path)
    parser.add_argument("expanded", type=Path)
    parser.add_argument("--configs", nargs="+", required=True, choices=CONFIGS)
    parser.add_argument("--plies", type=int, default=40)
    parser.add_argument("--workers", type=int, default=4)
    args = parser.parse_args()
    manifest = json.loads((args.replays/"manifest.json").read_text())
    ids = sorted(r["id"] for r in manifest)
    development = set(Random(211).sample(ids, 40))
    validation = [key for key in ids if key not in development]
    jobs = []
    for index, key in enumerate(validation):
        shift = index % len(args.configs)
        configs = args.configs[shift:] + args.configs[:shift]
        jobs.append((args.replays/(key+".json"), configs, args.original, args.expanded, args.plies))
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        for game in pool.map(evaluate, jobs):
            for row in game:
                print(json.dumps(row,separators=(",",":")),flush=True)


if __name__ == "__main__":
    main()
