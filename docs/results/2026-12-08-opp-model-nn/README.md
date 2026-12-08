# 2026-12-08 stage-1b neural reranker (ADR 0064)

Machine: 4-core cloud VM, PyTorch 2.x CPU for training; runtime is NumPy (`bot/opp_nn.py`).

- `pool_list.jsonl`: the 829 game-sides queued for `scripts/opp_model/gen_pool.py` (600 games of `all1700.jsonl`, seeded shuffle);
  the final fit used the first ~330 that finished.
- `report-r6.md`: final model (pretrain 93,982 pass-1/pass-2 positions, fine-tune 7,044 pool positions); survival tables by list size
  and spread. `eval_rows-r6.json`: one row per held-out position (ranks of the true board under linear and net, king cover).
- `report-r5.md`: same with 68k pretraining positions and 6.1k pool positions.
- `losses-r6.md`, `losses-r5.md`: `scripts/opp_model/eval_nn_losses.py` on our 22 v11/v12 arena games (`list_losses.jsonl`, games from
  `v12-review/v11-losses-and-v12-games.txt`).
- `train-r6.log`: training log.

Reproduce: `gen_pool.py LIST OUT shard nshards` (GAMES_ROOT = folder holding data/arena), then
`NN_PRETRAIN=<pass1 dir>,<pass2 dir> NN_PRE_EPOCHS=3 NN_EPOCHS=4 NN_HIDDEN=64 NN_LR=1e-3 NN_FT_LR=2e-4 NN_WD=1e-5 train_nn.py OUT POOL_DIR...`.
