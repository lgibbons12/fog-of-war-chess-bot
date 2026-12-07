"""Color-balanced batches of in-process games, optionally in parallel."""
from __future__ import annotations

from dataclasses import asdict, dataclass
import json
import multiprocessing
import os
from pathlib import Path
import random

from harness.game import play_game


@dataclass(frozen=True)
class GameSummary:
    """One game from agent A's point of view. ``result`` is the raw PGN result."""
    pair: int
    a_color: str
    result: str
    reason: str
    plies: int
    a_think_total: float
    a_think_max: float


def pair_seeds(base_seed: int, pair: int) -> tuple[int, int]:
    """Seeds (for A, for B) of pair ``pair``; both games of a pair reuse them.

    Seeded from the pair (base_seed, pair) jointly, not ``base_seed + pair``:
    the sum would make runs with base seeds s and s+1 share all but one pair.
    String seeds are deterministic across processes (no hash randomization).
    """
    rng = random.Random(f"{base_seed}:{pair}")
    return rng.getrandbits(32), rng.getrandbits(32)


def _play_task(task: tuple) -> GameSummary:
    """Pool worker: play one game named by strings, optionally save its replay."""
    agent_a, agent_b, pair, a_color, seed_a, seed_b, max_plies, replay_dir, strict = task
    record = replay_dir is not None
    if a_color == "white":
        replay = play_game(agent_a, agent_b, seed_a, seed_b, max_plies, record, strict)
    else:
        replay = play_game(agent_b, agent_a, seed_b, seed_a, max_plies, record, strict)
    if replay_dir is not None:
        path = Path(replay_dir) / f"pair{pair:05d}_a{a_color}.json"
        path.write_text(json.dumps(replay) + "\n")
    times = replay["thinkSeconds"][a_color]
    return GameSummary(pair, a_color, replay["result"], replay["reason"], replay["plies"],
                       sum(times), max(times, default=0.0))


def run_match_pairs(agent_a: str, agent_b: str, n_pairs: int, base_seed: int,
                    workers: int = os.cpu_count(), max_plies: int = 1000,
                    replay_dir: str | None = None, strict: bool = True,
                    stop=None, on_pair=None) -> list[GameSummary]:
    """Play up to ``n_pairs`` pairs (A-White then B-White) and return summaries in task order.

    Results do not depend on ``workers``: seeds come only from
    ``base_seed + pair``, and ``imap`` preserves task order. With ``strict``
    an agent exception aborts the batch instead of scoring a loss.

    ``stop`` (a ``harness.sequential.StopRule``) ends the match early: after each
    finished pair, in pair order, ``sequential.decide`` looks at the pair scores so
    far, and on a decision the games still in flight are discarded. The stopping
    pair therefore also does not depend on ``workers``. ``on_pair(scores, reason)``
    is called after every pair (for progress lines). The stop reason, if any, is
    stored on the returned list's ``stop_reason`` attribute.
    """
    from harness.sequential import decide
    from harness.stats import a_points

    if replay_dir is not None:
        Path(replay_dir).mkdir(parents=True, exist_ok=True)
    tasks = []
    for pair in range(n_pairs):
        seed_a, seed_b = pair_seeds(base_seed, pair)
        for a_color in ("white", "black"):
            tasks.append((agent_a, agent_b, pair, a_color, seed_a, seed_b, max_plies, replay_dir, strict))
    results = _Summaries()
    scores: list[float] = []

    def consume(iterator) -> None:
        for summary in iterator:
            results.append(summary)
            if len(results) % 2 == 0:
                scores.append((a_points(results[-2]) + a_points(results[-1])) / 2)
                reason = decide(scores, stop) if stop is not None else None
                if on_pair is not None:
                    on_pair(scores, reason)
                if reason is not None:
                    results.stop_reason = reason
                    return

    if workers <= 1:
        consume(_play_task(task) for task in tasks)
    else:
        with multiprocessing.Pool(workers) as pool:
            consume(pool.imap(_play_task, tasks, chunksize=1))
    return results


class _Summaries(list):
    """A plain list of GameSummary that can also carry ``stop_reason``."""
    stop_reason: str | None = None


def write_jsonl(summaries: list[GameSummary], path: str | Path) -> None:
    """Write one JSON object per summary."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w") as handle:
        for summary in summaries:
            handle.write(json.dumps(asdict(summary)) + "\n")
