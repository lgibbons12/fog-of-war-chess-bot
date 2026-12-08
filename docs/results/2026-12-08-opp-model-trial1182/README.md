# 2026-12-08 opponent model: trial refit on 1,182 games (ADR 0061)

Machine: AJ's laptop (Windows 11, 12 logical cores), Python 3.13, NumPy 2.3.4, SciPy 1.16.3.

- **`report.txt`, `eval.json`, `opp_model_full.json` (verified):**
  - Command: `WORKERS=4 python scripts/opp_model/train_linear.py OUT replays/opp-model/azure-1700/shard{002,007,008,009,010,011,012}`.
  - That is the 53 pass-1 chunks saved at 14:53: 54,949 positions from 1,182 games.
  - Run with the trainer before the streaming change (commit 98054f6 version). Wall time is about 55 minutes and peak memory about 3.3 GB.
- **`opp_model.json`:** the same weights with the 30 threat weights set to 0. This is what is deployed in `bot/data/opp_model.json`.
- **`bysize.txt` (verified):**
  - Command: `python scripts/opp_model/bysize.py docs/results/2026-12-08-opp-model-stage1/cloud-422/opp_model.json,<trial>/opp_model.json <all 16 saved shard dirs>`.
  - It compares the 422-side and trial models on the same 10,266 test positions (483 game-sides) from every chunk saved by 15:40.
  - It reports rank under 32/64/96/1,000 and the mean rank / |P|.
- **`mixes_prelim.txt` (verified, preliminary):**
  - Command: `python scripts/opp_model/mixes.py <trial>/opp_model.json <same dirs>`.
  - Six 96-board mixes: survival of the true board and spread (enemy-king squares, king cover).
  - The weighted-draw survival uses q over all of P, a slight underestimate when the draws exclude the top boards.
  - Paused per ADR 0061.
