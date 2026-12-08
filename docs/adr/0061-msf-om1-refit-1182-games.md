# 0061. msf_om1 refit on 1,182 games: validation and status

- **Status:** Proposed
- **Date:** 2026-12-08
- **Step:** 4 (opponent model, stage 1; ADR 0058)
- **Decided by:** AJ (swap the refit into msf_om1 and test it before the board-mix variants, Dec 8 ~20:56 UTC); Claude Code (write-up, method choices below)
- **Source:** branch `claude/project-thread-j2lbq5`; numbers in `docs/results/2026-12-08-opp-model-trial1182/`

## Context

ADR 0058's stage-1 linear model shipped in `msf_om1` was fit on 422 game-sides. The Azure data pass (ADR 0059) has since saved more replays. A trial refit was run on the first pass-1 chunks (53 chunks; 1,182 games, 54,949 positions) to check that more data helps before the full retrain. AJ asked to expedite: put the refit into `msf_om1` now and test that bot (quiz and a 60-game match vs `msf_cd_bc`, run in the cloud), and to hold the board-mix variants until afterwards.

## Decision

1. **`bot/data/opp_model.json` = trial refit** (`train_linear.py`, lambda 0.3 chosen from 0.3..30), with the threat weights set to 0 as for the 422 model (29 of 30 were non-zero). Board mix unchanged: 64 top-scored boards + 32 uniform; king checks uniform.
2. **Evaluation set for comparisons:** all test-split positions (game hash < 15) with a 4,000-board sample in every chunk saved by 15:40 (pass 1 + pass 2 so far): 10,266 positions from 483 game-sides. Neither model trained on them.
3. **Trainer changes for the full retrain** (`scripts/opp_model/train_linear.py`):
   - The 4,000-board `wide` samples are featurized at evaluation time, per file, in worker processes, instead of being kept in memory. They were most of the trainer's ~3.3 GB at 1,182 games.
   - The regularization grid is fitted in parallel, and 0.1 is added to it, since the trial picked the grid's edge.
   - `COMPARE=` evaluates earlier weight files on the same positions.
   - `opp_model_table.json` is the fit with threat weights trained at 0: the consistent thing to deploy, rather than zeroing them afterwards.
   - **Verified** on one shard (202 test positions): same top-1,000 recall as the old trainer. Top-96 moved by 0.005–0.01, because the added lambda changed the chosen fit.
4. **Data-run scripts** from `claude/project-thread-03xwzp` are merged here: crash recovery and the hit-flag fix (ADR 0059). The resume driver that restarted pass 2 after its driver died at 14:45 (`scripts/opp_model/resume_1700b.py`) is added, along with a one-shot pass-1 collector (`grab_old_1700.py`).

## Evidence

Survival (true board in the model's top K of the whole list), 422-side model → trial refit. "pctile" is the true board's rank divided by |P| (uniform 0.5). **verified** (`bysize.txt`):

| list size | n | top 32 | top 64 | top 96 | top 1,000 | uniform top 1,000 | pctile |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 97–1k | 2,358 | 0.58 → 0.60 | 0.71 → 0.73 | 0.79 → 0.81 | 1.00 | 1.00 | 0.175 → 0.159 |
| 1k–10k | 2,113 | 0.31 → 0.34 | 0.40 → 0.43 | 0.45 → 0.49 | 0.85 → 0.86 | 0.41 | 0.140 → 0.126 |
| 10k–100k | 1,630 | 0.15 → 0.17 | 0.20 → 0.22 | 0.23 → 0.26 | 0.49 → 0.52 | 0.04 | 0.137 → 0.120 |
| 100k–400k | 674 | 0.07 → 0.08 | 0.10 → 0.11 | 0.12 → 0.12 | 0.30 → 0.34 | 0.006 | 0.130 → 0.099 |
| 400k+ | 791 | 0.10 → 0.11 | 0.10 → 0.11 | 0.10 → 0.11 | 0.19 → 0.21 | 0.001 | 0.120 → 0.084 |

- **Spread is unchanged:** the top 64 cover 7.0 → 7.4 enemy king squares, against 15.5 for 64 random boards (|P| > 4,000, n = 3,819).
- **Trial's own report** (`report.txt`): with |P| > 1,000, top 1,000 is 0.60 vs 0.18 uniform on test games and 0.58 vs 0.14 on held-out teams. Lineup-of-32 top-1 is 0.42 (uniform 0.05).
- **Preliminary board-mix replay numbers** (`mixes_prelim.txt`; method in `scripts/opp_model/mixes.py`). Not a decision. With |P| > 1,000, chance the true board is among the 96:
  - 64 top + 32 uniform: 0.28 (reference)
  - 96 top: 0.31, but enemy-king cover 0.88 vs 0.96
  - 32 top + 64 drawn by weight: 0.24
  - 32 top + 64 uniform: 0.22
  - 96 uniform: 0.017

**What has been tested on msf_om1 so far** (all with the 422 weights, ADR 0058): gate passed; Rust scorer parity on 224 positions, and timing 190–300 ms at 1M boards; quiz 52 vs 51 for `msf_cd_bc` on 109 items (noise); 8-game local match 3–5 (White won 7 of 8; too small); package check passed.

**Not yet tested with the refit weights:**
- Package check. It needs Linux, and this laptop has no Ubuntu WSL distro. To run in the cloud.
- Quiz and 60-game match vs `msf_cd_bc`. To run in the cloud.

## Alternatives considered

- **Wait for the full retrain before testing anything:** slower; AJ chose to test the refit now and swap again if the full retrain is better.
- **Deploy `opp_model_table.json` (threat trained at 0):** better in principle, but the trial ran before that output existed. The table-only fit scores within 0.006 of the zeroed full fit (report rows "no threat inputs"). Use it from the next retrain on.

## Consequences

- `msf_om1` now means "msf_cd_bc + trial-refit linear model". Quiz and match results from now on refer to these weights.
- The ~3,300 game-side interim retrain (running on the laptop) and the full retrain replace these weights through an addendum here if they score better on the same evaluation set.
- Board-mix variants (A–G, ADR 0058 item 9) are paused until the msf_om1 refit is tested.
- No arena upload without AJ.
