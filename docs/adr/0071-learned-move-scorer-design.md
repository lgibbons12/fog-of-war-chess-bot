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
