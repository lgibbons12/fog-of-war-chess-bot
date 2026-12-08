# 2026-12-08 opponent-position model, stage 1 (linear, full-list scan)

Used by ADR 0058. Machine: 4-core cloud VM (training, quiz, match); Rust built with maturin + zig
(manylinux_2_28, abi3-py311).

## Offline gate (verified, `cloud-422/`)
`scripts/opp_model/gen.py` (belief replays, 1M cap) then `scripts/opp_model/train_linear.py` on 422 game-sides
from `cloud-list-2753.jsonl` (16,462 positions). Full table in `cloud-422/report.txt`. When |P| > 1,000 on test
games, the true board is in the model's top 1,000 50% of the time (uniform 15%) and among 96 boards drawn by
model weight 16% (uniform 1.4%); 1800+ hidden side 57% / 19%; held-out teams 55-59% / 15%. Threat inputs add
nothing (no-threat rows), so the deployed weights (`bot/data/opp_model.json`) have the threat weights set to 0
and the scorer is a 64 x 13 per-move table.

## Rust scorer (verified, `rust/`)
`PEnumState.score_top_k(table, k, budget_s)` added to Misty's `fow_rust` (`score_top_k.patch` vs source
dff4ecd). `parity.py`: rebuilt library gives the same belief as the shipped one on 224 positions (8 games x
60 plies, 1M cap). `timing.py`: full scan of |P| = 198k in 24 ms, 1M in 190-300 ms (2 rayon threads, VM busy),
scores equal to Python. `drive.py` (msf_om1 on 2 replayed arena games, with Stockfish): scan + table <= 0.05 s.

## Quiz (verified, `quiz/`)
`omquiz.py items.jsonl OUT shard 3` with the 111-item strong-team quiz (ADR 0056); one belief replay per
game, msf_cd_bc and msf_om1 asked at the same positions. 109 items graded:

| subset | n | msf_cd_bc | msf_om1 | om1 only | bc only |
| --- | --- | --- | --- | --- | --- |
| all | 109 | 51 | 52 | 4 | 3 |
| king (K) | 63 | 33 | 35 | 3 | 1 |
| hanging Q/R (H) | 46 | 18 | 17 | 1 | 2 |
| games not used in training | 65 | 26 | 29 | 3 | 0 |
| |P| > 1,000 | 52 | 30 | 30 | 3 | 3 |

Within noise (about 6 items); no sign of harm. Caveat: 44 items come from games in the training list.

## Match (`match/`)
`run.sh i` plays one local referee game (i even: msf_om1 White). Results: see ADR 0058.

## Survival by list size and spread (verified, `bysize.py` -> `bysize.txt`)
Deployed weights on test-split positions of the cloud replay data (1,756 positions with a 4,000-board sample;
rank of the true board estimated from the sample). Top 1,000: 85% / 47% / 28% / 23% for |P| in 1k-10k /
10k-100k / 100k-400k / 400k+ (uniform 39% / 3.8% / 0.6% / 0.1%). Spread, |P| > 4,000: the model's top 64 of the
sample cover 7.0 enemy king squares vs 15.8 for 64 uniform boards (mean squares differing 7.3 vs 9.1).

## Local match (verified, `match/run.sh`, 8 games, local referee, 4-core VM)
msf_om1 3 - msf_cd_bc 5; White won 7 of 8. Too small to read.
