# 0073. v17: blend move key (mean + probability-weighted mean + CVaR 10% + hanging penalty)

- **Status:** Accepted (candidate packaged for arena upload; AJ uploads)
- **Date:** 2026-12-09
- **Decided by:** AJ (choice of the blend for v17, "more precautionary"), Claude Code (analysis, build, tests)
- **Builds on:** ADR 0070 (variants A and B), ADR 0071 (gen_moves.py data, learned scorer), v16 = `msf_om2tg` (ADRs 0066, 0068, 0069)

## Context

v16 scores each legal move as 0.7 x mean + 0.3 x mean of the worst 3 over its 96 Stockfish boards (64 linear-model top + 32 uniform). Then it applies the soft king veto. ADR 0070 found two better keys on 245 positions from our own losses:
- **A:** 0.5 mean + 0.5 worst 10 + hanging penalty.
- **B:** probability-weighted 0.5 mean / 0.5 CVaR 10% + hanging penalty.

Both were picked after seeing the table. AJ asked to re-check them on the large overnight dataset and on v16's own arena games, instead of running 100-game matches. AJ then chose an equal blend of A and B for v17.

## Decision

v17 = v16 with one change: the move key.

key = 0.25 x mean + 0.25 x prob-weighted mean + 0.5 x prob-weighted CVaR 10% - 0.05 x hang share x net pawns lost

- **Board probabilities** are the linear model's full-belief probabilities at T = 1 (ADR 0070 calibration). Model-top boards get exp(s)/Z. Uniform boards share the remaining mass by importance weights (`bot/move_features.py: board_probs`).
- **CVaR 10%** is the probability-weighted mean of the worst 10% of probability mass.
- **Hang share** is the share of the 512 uniform king-check boards on which the moved piece can be taken undefended or by a cheaper piece.
- **Net pawns** = max(0, value moved − visible value captured), with P1 N3 B3 R5 Q9.
- **Unchanged from v16:** the soft king veto, convert/repetition rules (the repetition penalty is carried over), tiebreak, book, clock, guard, trim and weights.
- **Code:** `MistySfAgent(blend=(0.25, 0.25, 0.5, 0.05))`, registry `msf_om2tg_blend`. It reuses `featurize` from `bot/move_features.py`, so the bot computes exactly what the offline study scored. Any exception keeps v16's hand key. Cost: 0.012 s per move on average, 0.03 s max.

## Evidence

**1. Overnight data, 31,507 positions from 2,711 game-sides vs 1600+ opponents** (`docs/results/2026-12-09-weighting-31k/rerank.txt`). Regret is the cp lost against the best move on the true board (Stockfish 20k nodes). Soft veto on. 95% CI by game bootstrap.

| key | regret | picks >200 cp | vs v16 |
|---|---|---|---|
| v16 0.7/0.3 worst 3 | 83.3 | 11.7% | baseline |
| A | 77.1 | 10.2% | -6.2 [-7.3, -4.8] |
| B | 77.3 | 10.3% | -6.0 [-7.3, -4.6] |
| **blend (v17)** | **76.3** | **10.1%** | **-6.9 [-8.2, -5.6]** |
| v16 + hanging penalty only | 78.2 | 10.5% | -5.0 [-6.0, -4.0] |
| mean only / prob-weighted mean only | 92.1 / 95.2 | | +8.8 / +11.9 |

- Most of the gain comes from the hanging penalty.
- B does better on small beliefs (under 100 boards); A does better on large ones (over 10k). The blend sits between them.

**2. v16's own 38 arena games of Dec 9** (22-2-14; 1,196 positions, every own turn; `v16-arena.txt`). The data comes from the arena thread, `/mnt/project-files/v16-games/`.
- **All positions:** blend +2.3 cp vs v16 [-3.7, +8.5]. No measurable gain.
- **Lost games:** -3.2 [-13.3, +7.9].
- **Won or drawn games:** +5.8 [-0.8, +13.4]. The hanging penalty alone is +5.0 [+1.9, +9.8] here: it makes the bot a little more cautious when ahead.
- The same keys gain 6-7 cp on the 31.5k set, which is not v16's own games. On v16's own arena games the difference is within noise. Offline v16 matches the game move only 67% of the time (Stockfish noise), so per-position comparisons are noisy.

**3. Turning moves of the 14 v16 losses** (`losses.tsv`; true-board cp after the move):
- **The blend avoids 4 blunders outright:**
  - pf669qkl ply 19: Bg5 -559 -> Bd2 +526.
  - fbxynffx ply 22: Nh5 -302 -> a3 +2.
  - zhm5ncno ply 26: Nh5 -320 -> Ba6 -15.
  - jz16a152 ply 73: Re4 -553 -> f3 +41.
- **It reduces 2 more:** mzdshkgv ply 59 (-508 -> -340) and ply 63 (-944 -> -627).
- **It also improves 5mz2px5c ply 28:** -122 -> +17.
- **It does not fix 9 turning moves:** dita3qsw ×2, dbxc9sss, sift5ib7 ×2, 0jsjcnzc, g7qx5akq, wprldqfp, 5mz2px5c ply 36. These are pieces lost to hidden pieces that no board weighting sees (belief/coverage, ADR 0066/0067).
- **Caveats:**
  - Re-running v16 itself also avoids some of these (jz16a152, fbxynffx, zhm5ncno, 5mz2px5c ply 28, a8aerg6s), because v16's choice is noisy at the margin.
  - Against offline v16, the blend is clearly better only on pf669qkl and mzdshkgv.
  - On a8aerg6s, offline v16 avoids the blunder (+433) and the blend does not (-706).

**4. Sanity, packaged zip vs v16 zip, local, 6 games:** 2-4 overall. At 3+2, v17 went 2-2. At a 40 s start (low-clock check), v17 lost both games, by king capture, not on time.
- No errors, no time losses. The blend ran on every scored move.
- Max move 4.7 s; min clock left 34.6 s.
- 6 games say nothing about strength (the 199-game ADR 0071 match shows how noisy short matches are). They only show the package runs. Raw results: `v17-sanity.txt`.

## Consequences

- v17 is a precautionary change. It is clearly better on the broad 31.5k data and neutral on v16's own arena games, with a small risk of passivity when ahead. Watch the arena record against v16's 22-2-14, especially conversions of won positions.
- To revert, upload v16 (`msf_om2tg_rust.zip`, sha d7b57869...) again.
- AJ named LightGBM (ADR 0071) the main model for further experiments, such as the board-count grid in ADR 0072. It is not part of v17.

## Addendum (Dec 9, ~21:35 UTC): AJ uploads the LightGBM build as v18

AJ uploaded the LightGBM scorer (ADR 0071, `msf_om2tg_ms`) as arena version 18 (AJ, 21:38 UTC). Version 17 was the blend (`msf_om2tg_blend.zip`, sha 827c0fae...), confirmed by AJ at 21:38 UTC. The evidence was the board-count grid (ADR 0072, `/mnt/project-files/board-grid/results/report.txt`):
- **Held-out regret at 96 boards:** LightGBM 75.5 cp against v16's 88.2, a difference of -12.7 [-19.3, -6.9].
- **More boards help no rule.** Going to 192/384/640 boards costs 2-5.4x the time, so v18 stays at 96 boards.
- **Loss turning moves:** on v16's 14 losses, LightGBM avoids 9 of 14, against 5 for v16 and 7 for the blend (the grid thread's count, by loss).

The blend ran in the arena as v17 until v18 replaced it. The decision text above stays as the record of the blend study.

For context, the 199-game cloud match (ADR 0071) gave LightGBM 52.9% against v16 and 52.1% against variant A. Neither result is significant, so the arena record is the real test.

## Addendum (Dec 9, ~23:15 UTC): arena results and replay of the v17/v18 losses

**Arena results.** v17 (blend) went 0-2 and v18 (LightGBM) went 1-5. There were no crashes or timeouts; the longest think was 12.8 s. AJ switched back to v16. The games are in `/mnt/project-files/v18-games/`.

**Replay method.** All 8 games went through v16's belief pipeline (`gen_moves.py`): 350 positions, every own turn. At each position, the v16 key, the blend and LightGBM each picked a move, with the soft veto applied. Script and output: `docs/results/2026-12-09-weighting-31k/v18_arena.py`, `v18-arena.txt`.

**Turning moves:**
- **Caused by LightGBM (1 move):** aldkpuyq ply 63 Qxh7 (-786). On the same position the v16 key picks Qg6, which mates.
- **Shared (3 moves):** aldkpuyq ply 57 Rh4 is bad under both keys. uqmxh1rp ply 77 Qxd8 and ys5i5j17 ply 82 Ke7 (mated) are picked by every key.
- **Noise (3 moves):** the re-run avoids uqmxh1rp ply 101, kn6mf4f7 ply 50 and 2uvezihk ply 68 under every key. The game-time pick differed because of board sampling and Stockfish noise.
- **v17's 3v8cngxy ply 55 Nc4:** the v16 key picks it too. The blend re-run avoids it (-493 vs -930).

**Whole games (v18):**
- Mean regret: LightGBM 101.8 cp, v16 key 99.6, blend 100.4, moves actually played 96.0.
- LightGBM and v16 pick different moves in 92 positions. LightGBM is better by more than 50 cp in 21 and worse in 17.
- The offline gain (about -13 cp on held-out data) does not show in these games.

**Whole games (v17):** the blend gives 37.6 cp against the v16 key's 52.0, on 71 positions.

**Decision.** v16 is live again. 1-5 is too few games to prove v18 is weaker. However, neither the 199-game match nor this replay shows a gain in real play, so the learned scorer stays an experiment.

**Variant A on the same 8 games** (AJ, 23:16 UTC). A = 0.5 mean + 0.5 worst 10 + hanging penalty, `msf_om2tg_hang`, ADR 0070. Same replay, A column added in `v18-arena.txt`.

- **Mean regret, v18 games (279 positions):**

  | key | cp lost |
  |---|---|
  | A | **93.7** |
  | v16 key | 99.6 |
  | blend | 100.4 |
  | LightGBM | 101.8 |

  A and v16 pick different moves in 53 positions. A is better by more than 50 cp in 20 and worse in 8.
- **Mean regret, v17 games (71 positions):**

  | key | cp lost |
  |---|---|
  | LightGBM | 28.1 |
  | blend | 37.6 |
  | A | 44.7 |
  | v16 key | 52.0 |

- **Turning moves where A beats the game move:**
  - aldkpuyq ply 61: A keeps Bxg6 (+639), where the blend and LightGBM play Qc1 (-705).
  - aldkpuyq ply 63: A plays f4 (+765) instead of Qxh7 (-786).
  - kn6mf4f7 and 2uvezihk: A avoids the blunder.
- **Turning moves where A is no better:**
  - uqmxh1rp ply 101: A plays Ke4 (-677), where v16 and LightGBM play Kg6 (-30).
  - aldkpuyq ply 57: A plays Rh4 (-513), same as the game.
  - 3v8cngxy: A plays Nc4, same as v16.
- **Reading:** on these games A is the only key whose average is better than v16's. The sample is small: 8 games, and one position can move the mean by several cp.

## Addendum (Dec 9, ~23:35 UTC): variant A uploaded (v19)

After the replay above, AJ uploaded variant A (`msf_om2tg_hang`, sha 56300eb7...) to the arena. AJ called it "v18"; our numbering is v19 (to be confirmed against the arena's version number). The record is in `docs/uploads.md`.

It tests whether the ADR 0070 key (0.5 mean / 0.5 worst 10 + hanging penalty) helps in real play. Of the four keys, it is the only one that beat v16 on the v18 replay (93.7 vs 99.6 cp).
