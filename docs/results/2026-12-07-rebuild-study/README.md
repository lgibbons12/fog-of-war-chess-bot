# Rebuild study: exponential rewind vs history-constrained rebuild (Dec 7, 2026)

Running notes for AJ, Liam and JJ. Labels: **verified** = measured in a saved run; **assumed** = read from code or inferred; **guess** = not measured.

## The question

β 10's particle tracker loses track of the board (every guessed board contradicts what we see) about 3 times a game on our arena games. A "step-back" (replay from the last full set) fixes about a third. The rest fall to a full rebuild that guesses enemy pieces uniformly over every square they could have reached, and those rebuilt guesses are poor. AJ's two ideas:

1. **Exponential rewind:** keep snapshots 1, 2, 4, 8 and 16 plies back, the older ones holding more boards, and replay forward from the first depth that survives.
2. **History-constrained rebuild:** use what we've seen all game to guess where hidden pieces are, instead of guessing uniformly.

## Short answer

- **The history rebuild wins clearly (verified, 150 arena games).** After a rebuild, the typical guessed board gets **54%** of hidden pieces right instead of **35%**, the true board is among the guesses **11%** of the time instead of **1%**, and there are **15% fewer collapses** (361 vs 426), at about **0.1 s** per rebuild (max 0.4 s).
- **The exponential rewind does not pay (verified).** Plain, it rescued only 10 of 418 collapses. With extra boards added to the older snapshots it rescued 172, but those boards were no better than the history rebuild's (44% vs 54%), and it pushed 172 updates over 1 s (worst 2.8 s). Running both, the rewind uses the time budget and the history rebuild rarely gets to run.
- **Why the rewind fails (verified):** the tracker's saved sets are tiny, often 1 to 7 boards, because it has already committed to a narrow guess. Going further back mostly replays the same wrong guess. The information has to come from the observation history, not from the tracker's past boards.
- **Game test (verified): no measurable gain.** `hrr_history` vs `hybrid_rerank_refill` scored 0.500 over 50 games (95% range 0.36 to 0.64).

## How the history rebuild works

When the tracker collapses and the step-back fails, it redraws 64 boards from the possibility tracker (which squares each enemy piece could be on), with two changes:

- **Weights from history ("pieces usually stay put").** For each enemy piece we record when each square first became possible for it, counted from the last time we knew exactly where it was. A square that became possible early needs fewer moves; a square that was seen empty and only became possible again later needs a later move. Each enemy turn, a given piece is assumed to move with probability p. So the piece is most likely still where we last saw it, then one move away, and so on (binomial over the number of enemy turns). p = 0.02 worked best (tried 0.02, 0.05, 0.10, 0.15, 0.30; lower was better at every step).
- **Forced squares.** Some hidden squares must hold an enemy piece, because we would see them if they were empty (for example, the square in front of our pawn when the push isn't shown). These are filled first. On their own they don't improve accuracy (36% vs 35%), but they stop the draw from failing outright when weights are on.
- Every drawn board still has to match the current observation exactly, as before.

Code: `bot/recovery_particles.py` (`RecoveryTracker`), in the patch below.

## Replay results (150 NeuMan arena games, β 10 tracker, n = 64, same seed)

Command: `python rebuild_study.py VARIANT 150 runs/VARIANT.jsonl 4`, then `summarize.py`. Machine: 4-core cloud container, 4 games at once (timings include that contention). Full table: `runs/summary-150games.txt`.

| Variant | Collapses | Rescued by rewind | Full rebuilds | Typical board after rebuild | True board kept after rebuild | Typical board, all our moves | Updates > 1 s |
|---|---|---|---|---|---|---|---|
| Today (base) | 426 | – | 297 | 35% | 1.0% | 58.6% | 18 |
| **History rebuild, p = 0.02** | **361** | – | 220 | **54%** | **11.0%** | **64.0%** | 31 |
| History rebuild, p = 0.05 | 367 | – | 230 | 52% | 9.0% | 63.3% | 21 |
| History rebuild, p = 0.15 | 369 | – | 232 | 46% | 3.6% | 61.9% | 18 |
| History rebuild, p = 0.30 | 413 | – | 265 | 40% | 0.8% | 60.6% | 28 |
| Weights only (no forced squares) | 391 | – | 244 | 45% | 3.8% | 61.7% | 19 |
| Forced squares only (uniform) | 418 | – | 278 | 36% | 0.4% | 58.5% | 18 |
| History rebuild from 4 plies back, replayed | 386 | – | 249 | 45% | 1.6% | 61.6% | 145 |
| Exponential rewind, plain | 418 | 10 | 278 | 37% | 2.8% | 59.7% | 217 |
| Exponential rewind + extra boards in older snapshots | 403 | 172 | 92 | 44% | 1.2% | 61.3% | 172 |
| Rewind + history rebuild | 396 | 158 | 101 | 44% | 1.2% | 61.2% | 186 |

- "Typical board" = weighted share of hidden enemy pieces the guesses put on the right square (verified).
- Rebuild time with p = 0.02: mean 0.10 s, max 0.40 s over 220 rebuilds (verified). The rise in "> 1 s" updates (18 → 31) is in normal updates, not rebuilds; assumed to be because more boards stay alive afterwards, which makes later updates a little slower. Worst update 2.1 s vs 1.7 s today, with 4 games sharing 4 cores.
- The rewind was given a 1 s budget per collapse; replaying 512 to 1024 boards 8 to 16 plies uses all of it (verified).

## Game test (hrr_history vs hybrid_rerank_refill)

`hrr_history` = `hybrid_rerank_refill` with the history rebuild (p = 0.02) in its particle tracker. Everything else is identical.

Early stopping (AJ, Dec 7): batches of 10 games (5 pairs, one seed per batch, seeds 0 to 4), stop after at least 20 games once the 95% range excludes 0.5 or its top is below 0.55. Max 50 games. Script: `code/early_stop.sh`. Raw: `games/`.

**Result (verified): 0.500, 95% range [0.36, 0.64], 50 games, W/D/L 25/0/25.** No stop was triggered, so all 5 batches ran. Batches: 0.40, 0.30, 0.75, 0.60, 0.40 (seeds 0 to 4). Think time 1.2 to 1.4 s per move for hrr_history (vs about 1.9 s in earlier hybrid runs, same budget), worst 2.4 s.

Plain reading: the better rebuild doesn't show up in results at 50 games. Possible reasons (unverified): the hybrid already refills Misty's list from the particles, and Misty's own exact board list carries most of the move choice, so better particle guesses after a collapse change few moves; and 50 games can only see differences of about ±0.14.

## Files

- `code/rebuild_study.py`, `code/summarize.py`: the replay study (needs the repo with the patches applied and the arena zip unpacked to `/tmp/arena`).
- `code/early_stop.sh`: early-stopping match runner.
- `code/0005-*.patch`: `RecoveryTracker` + the `hrr_history` agent, on top of the hybrid-design patches 0001, 0002, 0003, 0004 (apply with `git am -3`).
- `runs/*.jsonl`: per-game replay rows for each variant. `runs/summary-150games.txt`: the full table.
- `games/`: match outputs (cli text, per-game summaries, stderr).

## Paused Dec 7, ~4:15 PM ET: "keep the guesses full" (top-up), partial

AJ's follow-up: top up β 10's boards whenever they run low, not only when they run out. Built as `RecoveryTracker(topup=True)` and agent **`hrr_topup`** (patch `code/0006-*.patch`, on top of 0005): whenever fewer than 32 boards are left, add fresh boards up to 64, drawn with the history weights (p = 0.02) times the learned piece-location table from `../rebuild-prior/` (copy `rebuild-prior/data/rebuild_prior.json` to `bot/data/`). Survivors keep 80% of the weight, new boards share 20%. The exponential rewind was left out of the top-up, since it rescued almost nothing above.

Replay result, 150 arena games (verified, `runs/topup_learned.jsonl`, `runs/summary-topup-partial.txt`):

| | Today | History rebuild | **Top-up + history + learned** |
|---|---|---|---|
| Collapses | 426 | 361 | **200** |
| Our moves with under 8 boards | 27% | 26% | **3%** |
| Our moves with 1 board | 10% | 10% | 2% (mostly late positions where only one board fits) |
| Typical board after a rebuild | 35% | 54% | **58%** |
| True board kept after a rebuild | 1.0% | 11% | **15%** |
| Typical board, all our moves | 58.6% | 64.0% | 63.0% |
| Update time mean / max | 38 ms / 1.7 s | 46 ms / 2.1 s | **177 ms / 3.9 s** |

**Not done yet:**
- The worst update (3.9 s) breaks the 2 s cap; the top-up's 0.5 s budget is checked only every 64 draws. Fix the check before any game test.
- The sweep of top-up settings stopped partway: plain top-up without the table (110 of 150 games in `runs/topup.jsonl`), 5% and 50% weight shares, and a 16-board trigger never ran.
- No games yet for `hrr_topup` vs `hybrid_rerank_refill` (one 2-game smoke test ran with no errors). Planned: early stopping, max 50, then the replay quiz from `../replay-quiz/`.

## Update Dec 7, ~4:20 PM ET: clock-aware budget (patch 0007)

AJ: a 3.9 s update is fine (clock is 3 min + 2 s a move). The hard cap is replaced by `RecoveryTracker.time_budget`: the agent passes its remaining clock each move. Under 30 s left, a top-up or recovery gets 0.05 s. Otherwise it gets `(clock - 30) / 40` s, clamped to 0.25 to 3 s, which is about 3 s early in a game and 1 s at 70 s left. The deadline is now checked every 8 draws instead of every 64. No games run.

**Branch:** the cloud can't push to the repo (403, the Claude GitHub app isn't installed on Liam's repo). Everything is in `rebuild-study.bundle`: the β 10 branch, the Misty PR merge, hybrid patches 0001 to 0004, and this study's 0005 to 0007. To push from a laptop:
`git fetch /path/to/rebuild-study.bundle HEAD:rebuild-study && git push -u origin rebuild-study:claude/project-thread-aabqc8`
