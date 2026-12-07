# Learned rebuild: where hidden enemy pieces usually are (Dec 7)

**Question (AJ):** when β 10's particle tracker loses track and rebuilds its guesses from scratch, it places each hidden enemy piece uniformly at random among the squares it could be on. Can the ~10,000 public arena games tell us where pieces actually tend to be, and does that make the rebuilt guesses better?

**Short answer:** the guesses get much better, but games don't (yet). Rebuilt guesses get much more accurate (35% → 54% of hidden pieces on the right square; the true board is among the guesses 13% of the time instead of 1%). But in 100 local games against today's baseline it scored exactly even (49-2-49). Likely reason (assumed): in local games the tracker rarely collapses (about 0.7 times a game vs about 4 on the arena), and Misty's search makes the moves, so better rebuilds rarely change a move here. Safe to include (no slowdown, no errors), but no proven gain.

## What the model is (plain language)

A counting table, no neural net and no GPU. For every position in the oldest 80% of public arena games we note, for each piece that its opponent could not see: what it started as (pawn, knight, ...), what it is now, which square it is on, and how far into the game we are (9 ply ranges). Building it takes about 1 minute on 4 CPU cores. The shipped table is 48 KB and loads in 0.04 s.

At rebuild time, each enemy piece still picks only from the squares the possibility tracker allows (so nothing impossible is ever guessed), but it picks in proportion to the table instead of uniformly. 5% of each piece's chance is kept spread evenly so rare squares stay possible. The type is picked the same way, which also fixes a uniform-rebuild quirk: a pawn that could in theory have promoted was guessed to be a queen/rook/bishop/knight 4 times out of 5.

Held-out rule: the project's time split (`harness.arena_data.split_by_time`, ADR 0022). Fit on the oldest 7,871 public games; the newest 2,234 public games and all 712 NeuMan games are never used for fitting.

## Results

### 1. Same positions, uniform vs learned (verified)
250 held-out public games, both sides' view, every 4th own move from ply 10 (4,036 positions). Each method rebuilds 64 boards from the same possibility state and random seed.

| method | true board among guesses | hidden pieces right (typical board) | best board | time per rebuild |
|---|---|---|---|---|
| uniform (today) | 9.1% | 37.2% | 65.3% | 48 ms mean, 0.46 s max |
| learned, 0% floor | 18.4% | 51.0% | 79.8% | 36 ms |
| **learned, 5% floor (chosen)** | **17.6%** | **50.3%** | **79.3%** | **35 ms, 0.42 s max** |
| learned, 10% floor | 17.2% | 49.6% | 79.1% | 34 ms |
| learned, 30% floor | 14.5% | 47.1% | 77.2% | 32 ms |

Counting all pieces instead of only hidden ones made no difference (100-game check: 50.5% vs 50.8%). Rebuilds failed in 0.4% of positions (uniform 0.8%).

### 2. Real collapse moments in our own arena games (verified)
Same replay as the earlier study (150 NeuMan arena games, β 10 tracker fed the real observations; truth only for scoring). Baseline reproduces the earlier study exactly.

| | uniform (today) | learned |
|---|---|---|
| collapses / full rebuilds | 426 / 297 | 344 / 203 |
| right after a rebuild: true board held | 1.0% | 12.7% |
| right after a rebuild: hidden pieces right (typical board) | 35% | 54% |
| 6 moves after a rebuild | 40% | 53% |
| normal tracking (no collapse) | 60% | 64% |
| update time mean / max | 40 ms / 1.9 s | 37 ms / 1.9 s |

Better rebuilds also mean fewer later collapses (a third fewer full rebuilds). The bot code (`bot/rebuild_prior.py`) gives the identical numbers to the prototype.

### 3. Games: `hybrid_rerank_refill_rp` vs `hybrid_rerank_refill`
Run in 20-game chunks (10 pairs, seeds 0, 1, ...), stopping early once the pooled 95% range (pair-level) excludes 50%, or its top is below 55% (no meaningful gain possible), max 100 games. Raw: `match/`.

| after | games | score for learned rebuild | W/D/L |
|---|---|---|---|
| seed 0 | 20 | 0.375 | 7/1/12 |
| seeds 0-1 | 40 | 0.438 [0.296, 0.579] | 17/1/22 |
| seeds 0-2 | 60 | 0.492 [0.358, 0.626] | 29/1/30 |
| seeds 0-3 | 80 | 0.481 [0.373, 0.590] | 38/1/41 |
| **seeds 0-4** | **100** | **0.500 [0.404, 0.596]** | **49/2/49** |

Verified: no difference we can detect; a gain bigger than about +10 points is ruled out. The stop rule never fired, so all 100 games ran (~50 min on 4 cores). Think time 1.20 s/move mean, 2.43 s max (same as the baseline's budget). 0 errors, no component switched off. Full test suite: 112 passed (7.6 min).

Replay quiz (from the "Build replay quizzes and faster tests" thread, `replay-quiz/`): 21/39 of Misty's arena losing moves avoided vs 20-21 for the baseline; 18/36 bad earlier moves fixed (baseline 16); 6 earlier moves made worse (baseline 10-12). No harm, small edge at most.

## Files
- `code/0001-Experimental-learned-placement-weights-for-particle-.patch`: bot change (apply with `git am` on top of hybrid-design patches 0001+0002). Adds `bot/rebuild_prior.py`, `bot/data/rebuild_prior.json`, a `rebuild_prior=` option on `ParticleTracker` (default off), and agent `hybrid_rerank_refill_rp`. Standard library + chess only.
- `code/train_prior.py`: builds the table. `code/eval_states.py` + `summ.py`: result 1. `code/rewind_replay.py` (`PROD=1` or `PRIOR=table`) + `rw_summary*.py`: result 2. `code/prior_draw.py`: prototype draw.
- `data/rebuild_prior.json`: shipped table. Note: the repo's `.gitignore` ignores `data/`, so the patch force-adds `bot/data/rebuild_prior.json` (fixed 9:10 PM UTC; an earlier copy of the patch lacked it). `scripts/package.sh` zips everything under `bot/`, so it ships. `data/table_hidden_with_fit_ids.json.gz`: same plus the list of fitting game ids.
- `replay-eval/`: raw rows for results 1 and 2.

Commands (repo at combo branch + patches, `.venv`, replays unzipped to `/tmp/arena`):
```
python train_prior.py table.json 1
python eval_states.py table.json 250 4 eval_hidden.jsonl; python summ.py eval_hidden.jsonl
PROD=1 python rewind_replay.py 1 150 PROD.jsonl      # learned; omit PROD for uniform
python -m harness.cli hybrid_rerank_refill_rp hybrid_rerank_refill --pairs 10 --seed S --workers 4 --summary match/summaries
```
Machine: 4-core cloud container, Python 3.13.

## Caveats
- The table is about the whole arena field, not a specific opponent. Per-opponent tables are possible (data exists) but not tried.
- The rebuild still treats pieces independently; it does not learn pawn chains or king-with-rook patterns.
- Not yet tried: using the table in normal particle resampling or in the Misty refill beyond what the rebuild feeds it.
