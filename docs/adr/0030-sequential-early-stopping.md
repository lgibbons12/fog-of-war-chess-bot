# 0030. Stop head-to-head matches early with an SPRT on pair scores (0.50 vs 0.60)

- **Status:** Proposed
- **Date:** 2026-12-07
- **Step:** experiment tooling (Misty hybrids)
- **Decided by:** Claude Code (AJ asked for early stopping)
- **Source:** `harness/sequential.py`, `harness/cli.py --stop`; project file `replay-quiz/EARLY-STOPPING.md`

## Context

Hybrid-vs-hybrid games take about 1 h per 200 games on a 4-core cloud box, and the deadline is Dec 11. Most matches were run at a fixed 50 or 200 games even when the answer was clear after 30.

## Decision

`harness.cli --stop sprt` runs a generalized SPRT (normal approximation, as in fishtest) on color-swapped **pair** scores, checked after every finished pair once `--min-pairs` (default 10) pairs are in. Defaults: H0 score 0.50, H1 score 0.60, alpha = beta = 0.05; `--pairs` is the maximum. The stopping pair depends only on pair results in pair order, so it is the same for any worker count. `--stop ci` (z = 2.8, stop when the interval excludes 0.5 or is narrower than ±0.05) is offered as an alternative. Default is `--stop none`, so existing commands are unchanged.

## Alternatives considered

- **H1 = 0.55:** with our 50–100 pair budgets it almost never decides (72% of even matches and 71% at a true 0.55 run to the 100-pair cap in simulation), so it saves nothing.
- **Plain 95% CI checked after every pair:** peeking inflates false positives; z = 2.8 keeps the false "better" rate near 5% at a true 0.50 (simulation), but it saves less time than the SPRT for even matches.

## Evidence

Simulation (`simulate`, 2,000 synthetic matches per row, 25% draws, independent games; **verified** as a simulation, **assumed** to carry over to real games, where pair results are not exactly independent of each other's draws):

| True score | SPRT 0.50/0.60, max 100 pairs: calls "better" / "not better" / hits cap / mean pairs |
|---|---|
| 0.45 | 0.6% / 99% / 0.4% / 28 |
| 0.50 | 6.5% / 83% / 10.5% / 46 |
| 0.55 | 37% / 34% / 29% / 61 |
| 0.60 | 86% / 6% / 8% / 43 |
| 0.65 | 99% / 1% / 0% / 25 |
| 0.70 | 100% / 0% / 0% / 16 |

## Consequences

Typical matches end in roughly half the games (a quarter for big effects like the refill's 0.79). The cost: a true 0.55 effect is a coin flip at this budget, so a "not better" from the SPRT means "not +0.10", not "no gain". Run fixed-size matches when a small effect matters.
