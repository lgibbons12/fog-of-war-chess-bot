# Move weighting and calibration (ADR 0070)

- `build_items.py` -> `items.jsonl`: 245 positions in 92 games (B blunders in v11-v15 losses, G good moves, K/H items from ADR 0063). Inputs: `../2026-12-09-arena-review/*curves.json`, `v15.txt` / `v15curves.json` (v15 losses), `../2026-12-08-msf-om4/replay/g_m.jsonl`.
- `collect.py items.jsonl OUT shard nshards [nn.json]`: replays v15 (`msf_om2t`) and stores per position the linear top-1,000 pool, net scores, 64 uniform boards, the Stockfish matrix (all legal moves x ~160 boards, 500 nodes), king/hang flags on the king-check boards, true-board evals (100k nodes). 4 shards ~65 min on a 4-core VM. Output `raw.jsonl.gz`. Net weights: r8 `bot/data/opp_nn.json` from branch `claude/nn-rerank-v14` (pass the path).
- `views.py` -> `views.json`: our observation at each position (for captured-piece values).
- `analyze.py raw.jsonl.gz` -> `variants.txt`: 33 variants, judged on the true board, with game-bootstrap CIs.
- `calib.py POOL_DIR` -> `calib.txt`: calibration of the linear model and the net on held-out `gen_pool.py` data (2,687-game linear; the pool data itself was in the cloud container only).
- `bot/opp_nn.py` is copied from `claude/nn-rerank-v14` so the scripts can score with the net; the bot does not use it on this branch.
