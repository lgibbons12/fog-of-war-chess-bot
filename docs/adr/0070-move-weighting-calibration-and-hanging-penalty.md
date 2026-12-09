# 0070. Weight Stockfish boards by the model's probability and add a soft hanging-piece penalty (replay study; not shipped)

- **Status:** Proposed (replay evidence only; needs a head-to-head match before any upload; AJ decides)
- **Date:** 2026-12-09
- **Step:** 4 (opponent model, ADRs 0058, 0062, 0064, 0066, 0067)
- **Decided by:** AJ (question: can the model's probabilities stop hanging pieces, and is the 70/30 split right?), Claude Code (analysis, harness, tests)
- **Source:** `docs/results/2026-12-09-move-weighting/` (`items.jsonl`, `collect.py`, `analyze.py`, `calib.py`, `variants.txt`, `calib.txt`, `raw.jsonl.gz`), branch `claude/move-weighting-dec9` off j2lbq5 `1a80a1d`

## Context

How v15 (`msf_om2t`) picks a move: it chooses 96 boards (the linear model's top 64 plus 32 uniform draws from P). Stockfish (500 nodes) gives every legal move a win chance on each board: 0 if our king can then be taken, 1 if we take theirs. Each move's key is **0.7 x mean over all boards + 0.3 x mean of its worst 3 boards** (`w_mean` = 0.7, `worst_frac` = 1/32). The soft king veto then scales each key by (1 - 4 x the share of about 2,500 king-check boards where the move leaves our king capturable).

Every scored board counts the same. The model chooses which boards get scored, but its probabilities never weight anything. ADR 0067 ranked "pieces lost to unseen attackers" as the top remaining loss cause, after the belief trim (ADR 0066).

AJ's questions:
1. How well does the model predict the true board, given its probability distribution?
2. Can those probabilities choose moves better than the 70/30 split?

## Evidence

### 1. Calibration (verified, `calib.txt`)

Data: 2,242 held-out positions (test, val and held-out-team splits, |P| > 96, true board in P) from the `gen_pool.py` data made with the 2,687-game linear model. Method: p(b) = exp(s(b)) / Z, where Z = the sum over the linear top 1,000 plus |P| x the mean of exp(s) over 32 uniform draws outside the pool (an unbiased estimate of the tail).

- **The linear model is well calibrated at temperature 1.** Mean -log p(true) is 6.12 vs 7.91 for uniform. A temperature scan (0.5-3) picks T = 1.0.
- Reliability, pool boards binned by p (expected trues = sum of p, vs observed):

  | p bin | expected | observed |
  |---|---|---|
  | 0.2-0.5 | 42.8 | 46 |
  | 0.1-0.2 | 76.3 | 81 |
  | 0.05-0.1 | 108.5 | 121 |
  | 0.02-0.05 | 195.7 | 178 |
  | 0.001-0.01 | 792 | 755 |

- **Probability mass on the top k vs how often the true board is there** (p / observed):

  | \|P\| | n | top 1 | top 64 | top 96 | top 1,000 |
  |---|---|---|---|---|---|
  | 97-1k | 877 | 0.10 / 0.11 | 0.75 / 0.72 | 0.82 / 0.78 | 1.00 / 1.00 |
  | 1k-10k | 765 | 0.04 / 0.06 | 0.40 / 0.39 | 0.46 / 0.46 | 0.87 / 0.83 |
  | 10k-100k | 404 | 0.02 / 0.04 | 0.23 / 0.23 | 0.28 / 0.29 | 0.60 / 0.64 |
  | 100k+ | 196 | 0.01 / 0.03 | 0.15 / 0.16 | 0.18 / 0.20 | 0.45 / 0.60 |

  The model's mass is honest. On big lists the top 64 hold only 15-23% of the real probability, yet equal weighting gives them two thirds of the vote. On small lists they hold 75%, against the same two thirds.
- **Net (ADR 0064, r8), pool-conditional, n = 1,889:** mean -log q(true) 5.09 vs 5.34 for the linear model on the same pools. Top-1 confidence 0.090 vs top-1 accuracy 0.094 (linear: 0.068 vs 0.085). It is also calibrated at T = 1, a little overconfident around 0.01-0.05.
- **Answer to AJ's question 1:** the probabilities are trustworthy and can be used as weights as they are. No temperature fix is needed.

### 2. Move-choice variants on replays (verified, `variants.txt`)

**Positions (245 from 92 games, `build_items.py`):**
- **B, 59 blunders:** in our v11-v15 arena losses, our move dropped the true-board eval by at least 200 cp while we were not already lost.
- **G, 86 good moves:** from the same games, the move played was within 30 cp (the passivity check).
- **K, 77 king items and H, 21 hanging items:** from ADR 0063's replay set.

**Method:**
- `collect.py` replays v15 to each ply. It stores one Stockfish matrix (the bot's `_value`, 500 nodes) for every legal move on: the linear top 96, the net top 64, and 64 uniform boards.
- It also stores the king and hanging flags on the king-check boards, and every legal move judged on the true board (Stockfish 100k nodes).
- Each variant then picks from the same matrix, with the soft king veto applied as in v15. The picks are judged on the true board.
- Offline v15 matches the real bot on 189 of 243 positions. The gap is the bot's own uniform draws and its clock-limited board count.

**Results:**

| variant | B avoided | H avoided | K avoided | our king capturable | G kept / >150 cp worse | mean loss vs best (cp) | Δ vs v15, 95% CI (games bootstrap) |
|---|---|---|---|---|---|---|---|
| **v15**: equal weights, 0.7 mean / 0.3 worst 3, 64+32 | 30/59 | 3/21 | 50/77 | 43 | 77 / 0 | 168 | 0 |
| mean only (1.0/0.0) | 26 | 4 | 49 | 44 | 76 / 3 | 197 | **+30 [+8, +56] worse** |
| 0.5/0.5 | 31 | 4 | 51 | 42 | 77 / 0 | 167 | -1 [-10, +8] |
| 0.3/0.7 | 33 | 5 | 51 | 42 | 76 / 1 | 159 | -9 [-29, +9] |
| worst 1 / 6 / 10 boards | 30 / 32 / 32 | 3 / 3 / 3 | 50 / 50 / 51 | 43 / 43 / 42 | 77-78 / 0 | 171 / 171 / 161 | +3 / +4 / -7 [-24, +5] |
| 0.5 mean / 0.5 worst 10 | 34 | 4 | 51 | 42 | 78 / 0 | 158 | -9 [-25, +1] |
| prob-weighted, mean only | 30 | 6 | 49 | 43 | 74 / 4 | 184 | +16 [-15, +46] |
| prob-weighted, 0.5 mean / 0.5 CVaR 10% | 35 | 6 | 50 | 42 | 76 / 2 | 153 | -14 [-34, -1] |
| equal + hanging 0.05/pawn (uniform 512) | 32 | 8 | 49 | 38 | 76 / 1 | 157 | -10 [-24, +2] |
| equal + hanging 0.3 flat (uniform) | 33 | 13 | 51 | 36 | 68 / 5 | 160 | -7 [-30, +16] |
| **A: 0.5 mean / 0.5 worst 10 + hanging 0.05/pawn (uniform)** | **35** | **9** | 50 | **37** | **78 / 0** | **146** | **-21 [-40, -5]** |
| **B: prob-weighted 0.5 / CVaR 10% + hanging 0.05/pawn (uniform)** | **35** | **9** | 50 | **36** | 76 / 2 | **141** | **-26 [-50, -7]** |
| board mix 96/0, 80/16, 48/48, 32/64 | 32-33 | 3-5 | 48-51 | 42-45 | 76-78 / 0 | 163-168 | -5 to +1, all CIs span 0 |
| net top 64 + 32 | 35 | 4 | 47 | 46 | 76 / 0 | 170 | +4 [-2, +11] |
| no king veto | 31 | 4 | 49 | 48 | 77 / 0 | 167 | 0 |

How to read the table:
- "Hanging x/pawn" subtracts x × (the share of boards where the moved piece can be taken undefended or by a cheaper piece) × (its value minus any visible piece it captures, in pawns).
- "Uniform 512" means the share is computed on the 512 uniform king-check boards the bot already draws. The same share computed on the model's top 2,000 boards, probability-weighted, helped less: H 6/21, Δ 0.
- "CVaR 10%" is the probability-weighted mean of the worst 10% of mass.
- The full 33-variant table and every blunder pick are in `variants.txt`.

**What the numbers say:**
- **The 70/30 split is not the problem, but more weight on the bad tail helps a little.** Mean-only is clearly worse (+30 cp, 15 positions worse vs 3 better). 0.3/0.7 and 0.5 with a wider worst-10 tail are slightly better, but their CIs cross 0.
- **Prob-weighting alone does not help, and with mean-only it hurts.** It helps only when paired with a tail term (CVaR). Weighting lets a few high-p boards dominate, and the tail term is what keeps the unseen-attacker boards in play.
- **The hanging penalty is what moves H** (3 → 8-13 of 21). It also cuts true-board king captures (43 → 36-38).
  - A flat penalty makes the bot passive: G kept falls 77 → 68, and 5 good moves get >150 cp worse.
  - The per-pawn penalty, net of captures, keeps G at 76-78 kept.
- **Board mixes and the net change little** (all CIs span 0). How the scored boards are combined matters more than which 96 are scored.
- **Most named blunders are not fixed by any variant:**
  - Fixed by every variant, including v15's own pick: Ra4-a7 (obirccc5 ply 36), Qc7-a5 (0nnjr153), d8c8 (qvrrk3t0 ply 49).
  - Still played by every variant: a1a4 (55up7ztk), c8g8 (ahj33tsz), d7e5 (r65rwdjw), a7a6 (fnspiqmt ply 98). There the threat is missing from the scored boards or the belief, which no weighting can fix (see ADR 0066).

**Caveats:**
- 33 variants were compared on the same 245 positions, and A and B were chosen after seeing the table, so their gains are optimistic. Positions within a game are correlated; the CI resamples games to account for that.
- B and G are defined from the old games' true-board evals (Stockfish 16, 0.12 s); the judging here uses Stockfish 19 at 100k nodes.
- The true eval failed on all moves in 7 positions; those are excluded from the cp columns.

**Cost (verified by code reading, not timed in play):**
- Probability weights and CVaR are a few NumPy operations on a ≤ 96 × ~35 matrix, which is negligible.
- The hanging share reuses `_risk()`, which already returns the hang count on the king-check boards. It only needs counting on the uniform 512 subset, so there are no new Stockfish calls.

## Decision

Nothing is shipped. Proposed candidates for a match vs v15 (or v16), both one parameter group on top of `msf_om2t`:
- **A** = `w_mean` 0.5, worst 10 of 96 boards, hanging penalty 0.05 per net pawn on the 512 uniform king-check boards. This is the conservative choice: no G regressions.
- **B** = probability-weighted mean (linear model, T = 1, importance-corrected uniform boards) with 0.5 × CVaR 10% + the same hanging penalty.

Recommendation: implement A first. It doesn't depend on the model's probabilities, so the 1,182 vs 2,687 weight question doesn't affect it, and it had no good-move regressions. Run it head-to-head against the live version. B goes second if time allows.

## Alternatives considered

- **Mean only, or prob-weighted mean only:** worse; the tail term is needed.
- **Flat hanging penalty (0.3):** fixes the most hanging items but makes the bot passive.
- **Different board mixes (96/0 ... 32/64) or the net's top 64:** no measurable change.
- **Temperature-scaled probabilities:** unnecessary; the model is calibrated at T = 1.

## Consequences

- The probabilities can be trusted as weights from now on, e.g. for the king check (AJ's queued test (a), ADR 0058) or for risk shares.
- The remaining blunders are belief and coverage problems (ADR 0066), not weighting problems.
- Follow-up: implement A as a registry entry (`msf_om2t` + `w_mean=0.5, worst_k=10, hang_pawn=0.05`), run a sanity match and a 40-60 game match, then decide on an upload with AJ.

## Addendum (Dec 9, ~08:00 UTC): variant A built on v16

- `msf_om2tg_hang` = v16 (`msf_om2tg`) + `w_mean=0.5`, `worst_k=10` (new option: mean of the move's worst 10 boards) + `hang_pawn=0.05` (new option: key -= 0.05 x share of the 512 uniform king-check boards where the moved piece hangs, per `_risk`, x (moved value - visible captured value)). The same uniform boards then feed the king check, so no extra boards are drawn. The hang counts come from the Rust `king_hang_table` (ADR 0069).
- Sanity: 2 local games vs v16 (3+2, alternating colours), A won both, no errors (**verified**, cloud VM, `/root/work/match2`, not committed).
- AJ moved the learned move scorer (ADR 0071) ahead of the long head-to-head, which is still to run.
