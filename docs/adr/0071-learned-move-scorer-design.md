# 0071. Learn the move choice from per-board Stockfish scores, trained on true-board labels (design)

- **Status:** Proposed. The design is agreed with AJ (Dec 9, ~07:40 UTC). Data generation is pending AJ's go on Azure credits. Nothing is trained yet.
- **Date:** 2026-12-09
- **Step:** 4 (ADRs 0058, 0064, 0066, 0070)
- **Decided by:**
  - AJ: the learned move scorer is the overnight priority, above the variant A head-to-head. AJ also asked about stronger models and about NumPy/Rust.
  - Claude Code: design, data generator.
- **Source:**
  - `scripts/opp_model/gen_moves.py`, `sample_moves_list.py`, `move_test_ids.txt`
  - `azure_gen.py --script gen_moves.py --engine` (the existing pass-2 launcher, ADR 0059)
  - ADR 0070 for the hand-score baselines

## Context

The bot ranks moves with a hand formula: 0.7 × mean + 0.3 × worst 3 of 96 per-board Stockfish win-probs, then a soft king veto. ADR 0070 found that changing that formula moves results by only ~20 cp per position. The best hand variant (A) adds a tail term and a hanging penalty. These hand formulas choose their features and weights by eye. A learned scorer can weigh the same evidence (per-board scores, the model's probabilities, king and hanging risk) against what actually happened on the true board.

## Decision

1. **Target.** Per position, each legal move's value on the TRUE board: Stockfish at 20,000 nodes, from our side, with -10000 when our king can be taken.
   - Training uses a within-position listwise loss: softmax over the moves with target ∝ exp(true cp / τ), or LambdaRank for trees.
   - Positions where every move lies within ~30 cp are skipped at training time.
   - Positions are weighted by opponent rating (1,600+ count more) as in `train_linear.py`.
2. **Inputs per move, order-invariant over boards.** The data is stored raw, so features can change without regenerating anything:
   - per-board values (96, sorted) and raw cp;
   - each board's model probability: linear score, top-1,000 log-sum-exp and |P| give full-belief p (calibrated, ADR 0070);
   - probability-weighted mean, CVaR and worst-k means;
   - king and hanging counts on 512 uniform boards, the model's top 2,000 and its top 200;
   - moved and captured piece type, |P|, ply;
   - today's hand score (v16 key), kept as a feature.
3. **Models, compared on the same split:**
   - (a) MLP on summary features. The PyTorch CPU trainer is the fastest to build.
   - (b) gradient-boosted trees with a ranking objective (LightGBM lambdarank).
   - (c) a set encoder (DeepSets or small attention over each move's 96 (value, p, flags) tuples, then across moves). Tried only if data volume allows.
   - Runtime for each: NumPy (MLP matmuls, or tree traversal from JSON), under 20 ms a move on 2 cores. Each is easy to port to Rust later (a few matmuls or array walks, no framework).
   - Training in NumPy alone isn't needed: PyTorch and LightGBM are dev-only, and the bot gets plain arrays.
4. **Data.**
   - Public arena games (the ~10k dump, pass-2 list), both sides' views, replayed through v16's own pipeline (`msf_om2tg`: belief, 80/20 trim, its 96 boards, 500-node scores).
   - Every 4th own turn from ply 6, outside the book, |P| > 1, at least 3 legal moves.
   - About 4.8 s a position on one core (verified on 2 game-sides, 78 positions, 13 kB each).
   - Target ~50k positions: about 2,500-3,000 game-sides, 1,600+ opponents first.
5. **Validation.**
   - Whole games held out by hash (test < 15, val < 30), plus 3 strong teams (as `train_linear.py`).
   - Our v11-v16 games are excluded from generation entirely (`move_test_ids.txt`, 96 ids). They are the final test, with the ADR 0070 replay positions (B/G/K/H) and the quiz.
   - Metrics: held-out top-1 regret (cp), mean regret, how often the chosen move loses > 200 cp; compared with v16's formula and variant A on the same positions.
   - Then a head-to-head vs v16 and variant A.
6. **Runtime safety.** If the scorer errors, lacks weights, or the positions are out of range (e.g. |P| ≤ 96 with no model boards), the hand score is used.

## Alternatives considered

- **Hand tuning only (ADR 0070):** already measured, worth ~20 cp; kept as the fallback and a feature.
- **Labels from the game result:** far too noisy per move. True-board Stockfish is per move and immediate.
- **Deeper labels (100k nodes):** about 5x the label cost; 20k is enough to separate blunders from good moves.
- **Training on the replay positions of our own losses:** too few, and they are the test set.

## Consequences

- Azure credits: about 67 CPU-hours for 50k positions, roughly 1-2 h on 32 two-vCPU containers.
- Training and the comparison run in the cloud thread; the morning summary covers data volume, held-out ranking metrics and loss-replay results.
- Variant A (ADR 0070, `msf_om2tg_hang`) waits; it won both of 2 local sanity games vs v16.

## Results (Dec 9, 11:50 UTC): overnight data and first models

**Data (verified).** Azure run1 covered 3,000 game-sides against 1,600+ opponents, 32 shards on 15 two-vCPU containers, 2:55-6:37 AM ET, with no failures. It produced **31,507 positions** (`replays\move-data\run1-part1.zip` + `part2.zip` on the laptop; not committed, ~250 MB). After dropping positions where every move lies within 30 cp: train 18,793 / val 4,351 / test 4,268 / held-out teams 2,727.

**Models on the same split** (`docs/results/2026-12-09-move-scorer/`). Values are mean regret of the pick vs the true-board best (cp), the share of picks losing more than 200 cp, and the share leaving our king capturable:

| scorer | test (391 games) | held-out teams (282 games) |
|---|---|---|
| v16 hand (0.7 mean / 0.3 worst 3) | 85.2 / 11.5% / 2.5% | 87.8 / 12.4% / 3.0% |
| variant A (ADR 0070) | 79.0 / 10.4% / 2.7% | 83.2 / 11.0% / 2.8% |
| **LightGBM lambdarank (207 trees)** | **71.2 / 8.8% / 1.8%** | **71.2 / 9.4% / 1.9%** |
| MLP 64-32, part 1 data | 84.4 / 10.3% / 2.3% | 80.4 / 11.1% / 2.2% |
| DeepSets set encoder, part 1 data | 84.2 / 10.3% / 2.3% | 86.2 / 11.5% / 2.5% |

- **LightGBM vs v16** (game bootstrap, 95% CI): test -14.0 cp [-18.1, -10.3]; teams -16.5 [-21.3, -11.7]; val -16.3 [-20.3, -12.1].
- **LightGBM vs variant A:** test -7.9 [-11.5, -4.4]; teams -11.9 [-17.5, -6.9]. All CIs exclude 0 (**verified**, `eval-full.txt`).
- The MLP and the set encoder were trained on part 1 only (14.5k positions). They did not beat the hand score. The trees use the hand score's rank as their top feature and correct it with the probability-weighted mean and CVaR, the per-board spread and the hanging share.

**Our own games** (ADR 0070 replay positions, never in training; LightGBM vs v16 vs variant A, mean regret on the true board):

| kind | v16 | A | LightGBM |
|---|---|---|---|
| blunders B (59) | 326 | 279 | **265** |
| hanging H (21) | 127 | 119 | **74** |
| king K (77) | 206 | 186 | **168** |
| good moves G (86) | **9** | **8** | 16 |

The scorer avoids more of the real blunders. On positions where the game move was already fine, it gives up about 7-8 cp on average. That is small, but it is the passivity cost to watch in play.

**Runtime.** `bot/move_scorer.py` walks the exported trees (`bot/data/move_scorer.json`, 400 kB) in NumPy, with predictions identical to LightGBM. It takes ~7 ms to build the features (`train_moves.featurize`) and ~19 ms to predict for a 35-move position on this VM. That is well under a second per move and easy to port to Rust.

**Not done yet.** The scorer is not wired into the agent. Next:
1. Move `featurize` into `bot/`.
2. Add an agent option that replaces the 0.7/0.3 key with the tree score, keeping the soft king veto and falling back to the hand score on any error.
3. Run a sanity match, then a head-to-head vs v16 and variant A.

## Addendum (Dec 9, ~12:30 UTC): scorer wired into the agent

- `msf_om2tg_ms` = v16 (`msf_om2tg`) + `move_scorer=True`. After the per-board scores are in, `_ms_keys` builds the same feature dict as `gen_moves.py`:
  - the bot's scored boards and their values and raw cp;
  - linear scores, with the model pool's log-sum-exp kept from `_om_boards`;
  - king and hang counts on the 512 uniform boards and on the model's top 2,000 / top 200 (Rust `king_hang_table`);
  - moved and captured piece types.
- It then featurizes with `bot/move_features.py` (now shared with `train_moves.py`), scores with the NumPy trees, and min-max scales the scores to [0, 1] in each position.
- The soft king veto, convert/repetition rules and the tiebreak then run unchanged on those keys. Any exception, or missing weights, keeps the hand key.
- **Check** (verified, replay of a local game): the scorer ran on every scored move with no fallbacks. It adds 0.03-0.20 s a move, mostly the 2,000-board scan and king/hang table. Picks matched the game's v16-style move in 5 of 7 sampled turns.
- **Sanity:** 2 local games vs v16, which `msf_om2tg_ms` lost 0-2 with no errors. That's too few to mean anything. The head-to-head runs next: cloud VM, 4 games in parallel, alternating colours, alternating opponents v16 / variant A.

## Addendum (Dec 9, ~16:40 UTC): cloud head-to-head, 199 games

**Setup.** `msf_om2tg_ms` played `msf_om2tg` (v16) and `msf_om2tg_hang` (variant A) on the 4-core cloud VM:
- 4 games ran in parallel, so the load average was ~10-11. Every bot was equally short of CPU.
- Colours and opponents alternated by game index, at a 180+2 clock.
- Scripts and raw results are in `docs/results/2026-12-09-move-scorer/h2h/` (`results.txt`, `tally.py`).
- No game errored or fell back. No game was lost on time.

| opponent | games | learned scorer score | 95% CI | Elo diff |
|---|---|---|---|---|
| v16 | 103 | 54.5 (52.9%) | [43.4%, 62.5%] | +20 [-46, +88] |
| variant A | 96 | 50 (52.1%) | [42.2%, 61.9%] | +14 [-54, +84] |

- As White it scored 63-66%; as Black it scored 39-42%. Colours were balanced, so this is the colour advantage seen in all our matches, not a bias.
- The 2 earlier sanity losses vs v16 make it 54.5/105 (51.9%).
- The score drifted over the run: about 65% after 50 games, then back to ~52%. The early lead was noise.

**Decision.** In real play the scorer is **not distinguishable** from v16 or variant A. The offline gains (-14 cp regret vs v16, -8 cp vs A) did not turn into a measurable game result at 100 games each. That fits ADR 0070, where variant A's -21 cp offline gain was also small in games. A ~10-15 cp regret gain is probably worth well under 50 Elo, below what 100 games can resolve.
- Keep v16 live. Do not upload `msf_om2tg_ms`.
- Optional next steps: Azure 300+ games each to resolve ±35 Elo, or retrain with more data. Neither is urgent before the Dec 11 bot deadline.
