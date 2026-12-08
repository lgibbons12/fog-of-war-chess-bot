# Deeper, faster hybrid search (Dec 7, 2026)

Agent `hybrid_deep` = `hybrid_rerank_refill` with Misty's PCFR+ search replaced by `bot/deep_search.py`
(two processes via `bot/deep_worker.py`). `hybrid_deep_1core` is the same on one process. ADR 0032.
Machine: 4-core cloud container, Python 3.13, chess 1.11.2. Raw outputs: `raw/`. Scripts: `scripts/`
(run from the repo root with `PYTHONPATH=.`; the input pickle `cap.pkl` is in the project files, `deeper-search/`).

## Commands

```sh
PYTHONPATH=. .venv/bin/python scripts/capture.py /tmp/ds/cap.pkl 2        # record 129 real search inputs
PYTHONPATH=. .venv/bin/python scripts/bench_misty.py /tmp/ds/cap.pkl 2     # before
PYTHONPATH=. .venv/bin/python scripts/bench_deep.py /tmp/ds/cap.pkl 4 2.0 [par]
PYTHONPATH=. .venv/bin/python scripts/bench_fixed.py /tmp/ds/cap.pkl 4 3
PYTHONPATH=. .venv/bin/python scripts/bench_prune.py /tmp/ds/cap.pkl 2
.venv/bin/python -m harness.cli hybrid_deep hybrid_rerank_refill --pairs 1 --seed 0 --workers 2 --save-replays /tmp/ds/smoke
```

## Findings

- **verified** Before: Misty's search costs 3.6 ms per expansion, about 128 µs per position built (~7k positions/s).
  Most of it is `position_key` (board text for repetition keys, ~36% under the profiler), the regret passes over
  the whole tree each iteration (~35%), and a full move list for every child (`outcome` and `observation`).
  In games it hits its 240-expansion cap: 87-93% of our candidate moves get any reply looked at, 55% our next
  move, 22-26% a second reply.
- **verified** After: ~78k positions/s on one core, ~100k+ on two (about 11-15x). At a 2 s deadline every
  candidate gets all replies on all boards (depth 2), and the best 4-6 get depth 4-6: mean completed depth
  3.8 (one core) / 4.1 (two cores). In smoke games at the real budget: depth 4 or more on 64 of 69 moves.
- **verified** Two cores: 1.79x faster at fixed depth 3 (20.0 s -> 11.2 s over 33 positions), same move in 33/33.
- **verified** Static-exchange prune: drops 12% of candidate moves, never the unpruned search's choice in 65
  positions (fixed depth 3), costs 1.6 ms per position.
- **verified** Time-safe: worst search 2.01 s on a 2.0 s deadline; in smoke games think mean 3.8 s, max 4.8 s,
  lowest clock 120 s. Unit test simulates 500 moves at the full budget: the clock stays above 10 s.
- **verified** Smoke: 2-0 vs `hybrid_rerank_refill` (2 games, says nothing about strength); one referee game
  through the real protocol: no stray stdout, helper exits with the bot.
- **unverified** Strength. The plan (coordinator, Dec 7): no separate match; the combined bot (`hybrid_all` +
  `deep=True`) gets one replay quiz and one early-stopping match against `hybrid_rerank_refill`.
