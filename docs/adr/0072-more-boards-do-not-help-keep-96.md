# 0072. Score moves on 96 boards; more boards do not help any rule, LightGBM is the best rule at every size

- **Status:** Accepted
- **Date:** 2026-12-09
- **Step:** v17 move choice
- **Decided by:** Claude Code, agreed by team (AJ approved the experiment and chose LightGBM as the main scorer)
- **Source:** branch `claude/board-grid-dec9`, `docs/results/2026-12-09-board-grid/`

## Context

v16 scores every legal move on 96 boards (linear-model top 64 + 32 uniform) and keys moves by 0.7 mean + 0.3 worst n/32, with a soft king veto. ADR 0070/0071 found better keys (A, B, their blend, the LightGBM scorer) at 96 boards. Open question: is the board count a bigger lever than the rule? On big beliefs the true board is in the 96 boards only 7-24% of the time.

## Decision

Keep 96 boards (64 model + 32 uniform). Use the LightGBM move scorer (ADR 0071) as the move rule for v17. Do not retrain it on bigger board sets.

## Alternatives considered

- **192 / 384 / 640 boards with any rule:** no significant gain for any rule overall or in any |P| band, at 1.9x / 3.5x / 5.4x the Stockfish time.
- **A+B blend (0.25 mean + 0.25 prob-weighted mean + 0.5 CVaR10 + hang):** -5.1 cp vs v16 at 96 boards [-11.5, +0.7]; LightGBM is about 7 cp better.
- **Size switch (B under 1k boards, A above), A-scaled tail:** -6.1 / -5.6 cp, between the blend and LightGBM.

## Evidence

All **verified** on this data. Regret = true-board best move minus pick, Stockfish 20k nodes, capped at 1,500 cp; 95% game-bootstrap CIs (1,000 resamples, seed 0).

Held-out sample, 1,500 positions in 559 games (games LightGBM never trained on), mean regret at 96 / 192 / 384 / 640 boards:

| Rule | 96 | 192 | 384 | 640 | vs v16@96 at 96 |
|---|---|---|---|---|---|
| v16 0.7/0.3 | 88.2 | 90.1 | 88.3 | 87.5 | 0 |
| A | 84.3 | 83.3 | 82.3 | 85.5 | -3.9 [-9.5, +1.7] |
| A-scaled | 82.7 | 80.4 | 80.5 | 82.2 | -5.6 [-10.9, -0.3] |
| B | 86.5 | 86.8 | 83.8 | 83.0 | -1.8 [-8.1, +3.9] |
| Blend | 83.2 | 82.5 | 83.1 | 83.5 | -5.1 [-11.5, +0.7] |
| Size switch | 82.1 | 81.4 | 80.3 | 82.3 | -6.1 [-11.7, -0.6] |
| LightGBM | 75.5 | 76.5 | 75.5 | 77.0 | -12.7 [-19.3, -6.9] |

Picks losing >200 cp: v16 11.5%, LightGBM 9.2% (96 boards).

v16 arena losses (486 own moves, 14 games): LightGBM -16.1 [-27.1, -6.0] at 96 boards; turning moves avoided (of 14, first per game): v16 5, A 7, blend 7, LightGBM 9 (10 at 384). 96->640 gain within |P| bands (all CIs include 0 except B at 10k-100k, -6.4 [-12.3, -1.3]); true board among scored boards at 10k-100k: 24% -> 45%.

Time (Stockfish per move, one Azure core): 5.0 / 9.4 / 17.4 / 27.1 s mean; p90 8.8 / 17.2 / 33.7 / 54.4 s.

**Assumed:** LightGBM was trained on 96-board features, so its numbers at other sizes are a lower bound; a retrain on bigger sets could do better, but the hand rules (which need no training) show no board-count gain either.

## Consequences

v17 = v16 + LightGBM scorer at 96 boards. The spare clock is not worth spending on more boards; if it is spent, a better scorer or better board selection (getting the true board into the set) is the next lever, not raw count. Data for a bigger-board retrain exists (laptop `replays\board-grid\grid-out.zip`, 1,986 positions) if revisited.

## Addendum (2026-12-09, 21:40 UTC): what was uploaded

AJ uploaded the LightGBM build from the ADR 0071/0073 branch as arena **v18**: `msf_om2tg_ms.zip`, sha256 `27645dcd55bb47f51f1026f38d26c79c80d5efb7c9ed33189b0267858547e128` (upload record owned by that thread). Same `bot/data/move_scorer.json` and the same `msf_om2tg_ms` settings (96 boards) as evaluated here; its agent file additionally carries the unused `blend` option. A duplicate build from this branch (sha256 `4ae970aa...c274`, /mnt/project-files/v17-lgbm/) was **not** uploaded and is unused; it played one 120-ply smoke game vs v16 without errors.

## Addendum 2 (2026-12-09, 23:40 UTC): arena outcome

v18 (LightGBM) scored 1-5 in the arena and v16 was restored; ADR 0073 replays its losses (LightGBM caused 1 of 7 turning moves) and v19 = variant A (msf_om2tg_hang) was uploaded. The offline regret edge measured here did not show up in games; together with the 199-game cloud match (+20 Elo, n.s., ADR 0071) this says a ~13 cp offline gain is not enough evidence to ship on its own. The board-count result (no gain above 96 boards) is unaffected.
