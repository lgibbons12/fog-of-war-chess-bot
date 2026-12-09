# 0064. Stage 1b: a small neural net reorders the linear model's top-1,000 boards before the 64 Stockfish boards are taken

- **Status:** Proposed (not uploaded; offline gates passed, no games played yet)
- **Date:** 2026-12-08
- **Step:** 4 (opponent model, ADR 0058 item 2b)
- **Decided by:** AJ (cascade design: linear pass over all of P, then a net picks what Stockfish scores; train the net now and test it on replays), Claude Code (architecture, data, training choices, write-up)
- **Source:** branch `claude/nn-rerank-dec8` (on `claude/project-thread-j2lbq5` e44db2e); numbers in `docs/results/2026-12-08-opp-model-nn/`

## Context

`msf_om2` (v13, ADR 0062) sends Stockfish 96 boards: the 64 boards the linear model (ADR 0058/0061) rates highest after scanning all of Misty's list P in Rust, plus 32 uniform. With threat weights at 0 the linear model is a sum of per-square terms (a 64 x 13 table), so it cannot score combinations (which pieces go together, piece counts, structures). On held-out positions with |P| > 96 the true board is in the linear top-1,000 66% of the time but in its top 64 only 36% (**verified**, below): most of the misses inside the pool are an ordering problem, which a net that sees whole boards can address. ADR 0058 planned this second stage, trained on the frozen linear model's pools. Arena limits: CPU only, 2 cores, about 2 s a move used of the 180 + 2 s clock.

## Decision

1. **Data for the net = the linear model's real pools.** `scripts/opp_model/gen_pool.py` replays games through the same Misty belief as the bot (1M cap), runs the deployed linear table over all of P with `score_top_k`, and stores per own turn the top 1,000 boards (hidden-square codes), their linear scores, the true board's index in the pool (or -1), and 32 uniform boards. 600 games of `all1700.jsonl` (seeded shuffle, 829 game-sides) queued in the cloud; 330 game-sides were done in time for the final fit. Same splits as `train_linear.py`: three strong teams held out, test = game hash < 15, val < 30.
2. **Net** (`scripts/opp_model/train_nn.py`, runtime `bot/opp_nn.py`, NumPy only): score = a x linear + MLP(x). x = the 1,530 sparse `bot/opp_model.py` features of the board (threat inputs included) through an embedding-bag layer (64 units), plus 6 dense inputs: linear score minus the pool's best, rank in the pool, log |P|, two pool-consensus terms (log frequency in the pool of each hidden piece's square and type: mean and min), hidden piece count. ReLU, 32 units, ReLU, 1. About 100k weights; `bot/data/opp_nn.json` (2.3 MB).
3. **Training.** Softmax over candidates, cross-entropy of the true board, positions weighted by the hidden side's rating as in `train_linear.py`, Adam, early stopping on validation loss checked every 20 batches.
   - **Pretraining:** the pass-1/pass-2 `gen.py` chunks (true board + 31 uniform boards from P), train split only, 93,982 positions (142 chunks), lr 1e-3. Dense inputs rebuilt over the 32-board lineup.
   - **Fine-tuning:** the pools, train split, 7,044 positions where the pool holds the true board; candidates = true + linear top 96 + 160 random from the rest of the pool; lr 2e-4.
4. **In the bot:** option `om_nn` in `MistySfAgent._om_boards`: after the scan returns the linear top `om_pool` (1,000), the net reorders them and the best `om_top` (64) go to Stockfish; the 32 uniform boards and the king checks are unchanged. Registry `msf_om3` = `msf_om2` + `om_nn=True`. Missing weights fall back to the linear order.

## Alternatives considered

- **Net alone on the pools, no pretraining:** overfits after one epoch with 4k positions; no gain over linear (top 64: 0.346 → 0.343) (**verified**, run r2).
- **Linear reranker on the same inputs (no hidden layer):** +0.4 points top 64, within noise (**verified**, run r3).
- **Larger hidden layer (128):** overfit faster at this data size (run r1).
- **Hard negatives only from the pools for pretraining:** not possible without re-running the belief for every pass-1/2 game (the chunks store only uniform boards). Uniform-negative pretraining turned out to carry most of the gain.
- **Board conv net / attention:** too slow at 1,000 boards a move in NumPy on 2 cores; not tried.

## Evidence

All on held-out positions (test games + held-out teams), |P| > 96, true-board survival = the true board is among the K boards each ranking takes from the same pool. Positions where the pool misses the true board count as misses for both. **verified** (`report-r6.md`, `eval_rows-r6.json`).

| subset | n | true in pool | top 32 lin → net | top 64 lin → net | top 96 lin → net |
| --- | --- | --- | --- | --- | --- |
| all held-out | 2,686 | 0.662 | 0.289 → 0.329 | 0.362 → 0.410 | 0.407 → 0.455 |
| test games | 1,789 | 0.653 | 0.289 → 0.319 | 0.366 → 0.392 | 0.411 → 0.437 |
| held-out teams | 897 | 0.679 | 0.288 → 0.349 | 0.353 → 0.445 | 0.400 → 0.492 |

- **Paired:** top 64, net-only hits 208 vs linear-only 79 (sign test p = 1.5e-14); test games 110 vs 63 (p = 4e-4); held-out teams 98 vs 16. Positions within a game are correlated, so these p-values are optimistic; the direction holds on both subsets.
- **By list size** (top 64, all held-out; true in pool in brackets): 97–1k 0.671 → 0.735 (0.97); 1k–10k 0.340 → 0.385 (0.78); 10k–100k 0.162 → 0.205 (0.41); 100k–400k 0.091 → 0.130 (0.29); 400k+ 0.019 → 0.038 (0.12). The gain holds at every size; on big lists the pool itself is the limit.
- **More pretraining data is the lever:** pretrain 23k → 68k → 94k positions gave top 64 +1.4 → +3.0 → +4.8 points; pool fine-tuning adds about 0–0.5 on top (r4, r5, r6).
- **Our own v11/v12 games** (22 games, Dec 8, not in any training data; `losses-r6.md`): 571 turns with |P| > 96. Losses only (18 games, 468 turns): top 32 0.359 → 0.389, top 64 0.425 → 0.440 (23 turns gained, 16 lost). All 22 games: top 64 0.448 → 0.452, top 32 0.370 → 0.398. Smaller than on public games.
- **Spread (enemy-king squares covered, |P| > 4,000, n = 1,297):** top 64 4.25 → 5.20 (test 4.23 → 5.59; held-out teams 4.27 → 4.37); 32 uniform boards cover 12.7. The net does not make the collapse worse; it is still far narrower than uniform, which is why the 32 uniform boards stay.
- **Runtime:** NumPy matches PyTorch to 2e-6. In the bot at |P| = 1M on a busy 4-core VM: scan + rerank 0.29 s vs 0.22 s for the scan alone (+0.08 s a move); 1,000-board rerank alone about 0.1 s plus 0.08 s to build boards from FENs.
- **Not tested:** any games with `msf_om3`; the 111-item quiz; the turning-move replay test (needs Stockfish; the other thread has it). Interaction with `om_king` (king checks still use the linear top 2,000).

## Consequences

- `msf_om3` is a ready candidate: same as v13 except which 64 boards Stockfish sees. Before any upload: turning-move replay and quiz (cheap), then a match vs `msf_om2`, and the package check (new file `bot/opp_nn.py`, `bot/data/opp_nn.json` must be in the zip; NumPy is already a dependency).
- The pool, not the order, limits big lists: on |P| > 10k the true board is in the linear top 1,000 only 12–42% of the time. Next: pool 2,000–4,000 with the net reranking only the linear top 1,000 plus a sample of the rest, or a faster featurizer to rerank more.
- Train again when pass 2 finishes: pretraining data was the main driver (only ~2,300 of ~6,800 game-sides were used).
- The same net could weight the king-check boards (`om_king`), AJ's queued test (a); not done here.
- New scripts: `gen_pool.py` (pool data), `train_nn.py` (pretrain + fine-tune + report), `eval_nn_losses.py` (our games).

## Addendum (Dec 8, 23:45 UTC): rebased on msf_om4 and the 2,687-game linear refit

- Branch `claude/nn-rerank-om4` = this ADR's commit on top of `b0c1992` (ADR 0063: arena castling rule, visible-aware hard veto, `msf_om4`), which also carries the interim linear retrain (7e16253). New registry entry **`msf_om5` = `msf_om4` + `om_nn`**, the candidate to test; `msf_om3` stays for the record.
- The net was trained with the 1,182-game linear scores as an input. Check with the new linear weights (**verified**, `/tmp/compat.py` logic: the stored pools re-scored with the new weights, the net fed the new scores; held-out positions with |P| > 96, n = 3,349): true-board survival top 32 / 64 / 96 = old linear 0.296 / 0.372 / 0.425; new linear 0.302 / 0.381 / 0.437; net on new linear 0.332 / 0.417 / 0.464. The net still adds about 3–4 points over the new linear order (a bit less than the 4.8 over the old). Pools were chosen by the old linear model, so this is approximate; a retrain on pools from the new linear model is the clean fix.

## Addendum 2 (Dec 9, 00:30 UTC): clean retrain on the 2,687-game linear model; bigger pool tested

Asked for by the coordinator on AJ's standing permissions: regenerate the pools with the new linear model, use more of pass 2, retrain, and test a 3,000–5,000 pool.

- **Data.** `gen_pool.py` re-run with the 2,687-game linear weights, now storing the top 5,000 boards per position (`pool_list.jsonl`, same order; 240 game-sides done before generation was stopped). Pretraining re-featurized with the new linear scores and extended to 182 pass-1/pass-2 chunks: 120,675 positions (was 93,982). Fine-tuning 5,241 pool positions. Same net and settings as above (r8).
- **Final net (r8, now `bot/data/opp_nn.json`), held-out, |P| > 96, n = 1,915** (`report-r8.md`; **verified**): top 32 0.304 → 0.334, **top 64 0.386 → 0.429**, top 96 0.440 → 0.479; test games 0.379 → 0.403, held-out teams 0.399 → 0.479. Paired top 64: 179 net-only vs 97 linear-only hits (sign test p = 9e-7, optimistic: positions within a game are correlated). The pretrained net before fine-tuning scored 0.436 on the same rows; fine-tuning was kept because validation loss chose it.
- **Spread** (|P| > 4,000, n = 892): king squares in the top 64 3.83 → 4.82 (held-out teams 3.64 → 3.06); 32 uniform boards cover 12.5.
- **Our 22 v11/v12 games, pool 1,000** (`losses-r8.md`): 18 losses, top 64 0.434 → 0.447, top 32 0.365 → 0.385 (21 turns gained, 15 lost); all 22 games top 64 0.455 → 0.443 (23 gained, 30 lost). **On our own games the net is about neutral**; the gain is on public games, and is largest on the held-out teams.
- **Bigger pool: the true board gets into the pool, but not into the 64** (`pool-size-r8.md`, `eval_r7k1_*.md`; **verified**). The true board is in the linear top 1,000 / 2,000 / 3,000 / 5,000 in 0.689 / 0.748 / 0.785 / 0.823 of positions (10k–100k lists: 0.42 / 0.53 / 0.62 / 0.71). But the same net picking the 64 from the top 5,000 instead of the top 1,000 gives 0.394 vs 0.393 for the 64 (top 96 0.449 vs 0.444; n = 1,423, same positions). A net trained on 5,000-board pools (r7k5) did not do better (0.389 at pool 1,000). Boards the linear model ranks 1,000–5,000 rarely beat the top 1,000 under the net either.
- **Time per move** (`scripts/opp_model/time_pool.py`, |P| = 1M, cnbwa9qa ply 108, 4-core VM with load ~6): scan 0.22–0.28 s at every k; boards from FENs + net: k = 1,000 +0.09 s, 2,000 +0.20 s, 3,000 +0.29 s, 5,000 +0.48 s. **Decision: keep the net on the top 1,000.** A bigger pool costs 0.2–0.5 s a move for no gain at 64 boards.
- **Where the remaining gap is:** on lists over 10k boards the true board is often not even in the top 5,000. More data for the linear model or new inputs (ADR 0058 lists hidden threats and an opponent move model) would have to fix that; reranking can't.

## Addendum 3 (Dec 9): the net on v14 settings, replayed

v14 (ADR 0063 addendum) = `msf_om2` + castling fix with the 1,182-game trial linear weights. Branch `claude/nn-rerank-v14` puts this ADR on top of `6bd8ef6`; **`msf_om3` = v14 settings + `om_nn`** (`msf_om5` = `msf_om4` + net and `msf_om6` from ADR 0065 kept). Harness `docs/results/2026-12-08-opp-model-nn/replay-v14/v14diag.py` (from `msf-om4/replay-nn/nndiag.py`), 137 positions from 93 games (`msf-om4/replay/g_m.jsonl`: 27 turning moves T, 80 king items K, 30 hanging-piece items H). Both variants pick with the same seed; only the 64 model boards differ. Moves judged on the true board (king capturable, Stockfish 200k nodes). "better/worse" = more than 50 cp vs plain v14. **Verified** (`score.txt`):

| weights | kind | v14 avoided | v14+net avoided | net better / worse | true board in 96 |
|---|---|---|---|---|---|
| (a) trial linear + r6 net (v14 as shipped) | T (27) | 14 | **17** | 6 / 1 | 10 → 14 |
| | K (80) | **49** | 45 | 3 / 5 | 28 → 34 |
| | H (30) | 7 | 9 | 2 / 3 | 16 → 16 |
| (b) 2,687 linear + r8 net | T (27) | 14 | 15 | 4 / 3 | 11 → 12 |
| | K (80) | **51** | 49 | 0 / 5 | 30 → 30 |
| | H (30) | 7 | 9 | 4 / 3 | 16 → 16 |

- **No clear gain.** The net puts the true board in the 96 more often (a: +4 on T, +6 on K) and avoids more turning-move blunders under (a), but does worse on king items in both runs (king captures 48 → 50 and 48 → 49). Totals avoided: (a) 70 → 71, (b) 72 → 73. Differences are a few positions each and within noise.
- The king items are the ones v14 was built for (`om_king` 2,000 model boards); the net only changes the 64 Stockfish boards, not the king check, so the K losses come from scoring different boards, not from the veto.
- Time is the same (net overhead about 0.1 s, under the run-to-run noise here).
- **Decision: don't put the net in v14.** It stays as `msf_om3` for a later match if there is time. Better uses of time before Dec 11: the king check (where most bad moves still are) and pass-2 data for the linear model, which also feeds the net.
