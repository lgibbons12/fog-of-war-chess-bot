# Stopping matches early (Dec 7, 2026)

**What it does.** A match now ends as soon as the result is clear, instead of always playing 50 or 200 games. You set a minimum and a maximum; in between, the runner checks after every pair of games (one with each color) whether the answer is already settled.

**How to use it.** Add `--stop sprt` to any `harness.cli` match. `--pairs` becomes the maximum and `--min-pairs` the minimum:

```sh
.venv/bin/python -m harness.cli NEW_AGENT hybrid_rerank_refill --pairs 100 --min-pairs 10 --stop sprt --seed 0 --workers 4
```

It prints a progress line every 10 pairs and, at the end, a line like
`seed 0: stopped after 23 of 100 pairs: SPRT accepts H1: A scores about 0.60 or more`.
Summaries and replays only hold the games that were played. Without `--stop` nothing changes.

**What the answers mean.**
- **"accepts H1"**: the new bot is clearly better, about 0.60 or more.
- **"accepts H0"**: it is not better than about even. That includes clearly worse.
- **"no decision by the maximum"**: it is somewhere in between (often a small gain around 0.55). Use the printed score and range as usual.

**Options.** `--s0` (default 0.50) and `--s1` (default 0.60) are the two scores the test decides between; `--alpha`/`--beta` (0.05) are its error rates. `--stop ci` is a simpler rule: stop when the 95%-style range (z = 2.8, wider because it is checked often) no longer includes 0.50, or when it is narrower than ±0.05 (`--precision`).

**How much it saves** (simulation of 2,000 matches per row, 25% draws, maximum 100 pairs = 200 games):

| True strength of the new bot | Says "better" | Says "not better" | Runs to the max | Average pairs played |
|---|---:|---:|---:|---:|
| 0.45 | 1% | 99% | 0% | 28 |
| 0.50 (no change) | 6.5% | 83% | 10% | 46 |
| 0.55 (small gain) | 37% | 34% | 29% | 61 |
| 0.60 | 86% | 6% | 8% | 43 |
| 0.65 | 99% | 1% | 0% | 25 |
| 0.70 | 100% | 0% | 0% | 16 |

So a no-change version costs about half the games, and a big win like the refill (0.79) is called in about 15 pairs, a sixth of 200 games. The price: a small gain near 0.55 is a coin flip at this size. If a small gain matters, run a fixed-size match. Decision record: ADR 0030 (in the diff).

**Same answer with any number of workers** (verified by test): the check looks at pairs in order, so 1 or 4 workers stop at the same pair.

**Code.** `harness/sequential.py` (rules and the simulation), `harness/match.py` (`run_match_pairs(..., stop=...)`), `harness/cli.py` (flags). In `code/early-stop-and-replay-quiz.diff` here (apply with `git apply` on main or on the hybrid merge); standard library only, harness-only (nothing under `bot/` changed).
