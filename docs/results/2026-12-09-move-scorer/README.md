# Learned move scorer results (ADR 0071)
- `part1-{lgbm,mlp,set}.txt`: first models on 25 of 32 shards (24,673 positions).
- `full-lgbm.txt`, `eval-full.txt`: LightGBM on all 31,507 positions; game-bootstrap CIs and the ADR 0070 replay positions.
- `lgbm-full.txt`: the LightGBM model (text); `bot/data/move_scorer.json` is its NumPy export (`bot/move_scorer.py`).
- Data: laptop `replays\move-data\run1-part1.zip`, `run1-part2.zip` (gen_moves.py output, not committed).
