# 2026-12-08 opponent model: interim retrain on 2,687 games (ADR 0061 addendum)

Machine: AJ's laptop (Windows 11), Python 3.13, NumPy 2.3.4, SciPy 1.16.3, low priority.

- **`report.txt`, `eval.json`, `opp_model.json`, `opp_model_table.json` (verified):**
  - Command: `WORKERS=4 COMPARE=<cloud-422>/opp_model.json,<trial1182>/opp_model.json python scripts/opp_model/train_linear.py OUT <dirs in shard_dirs.txt>`.
  - The data is every chunk saved at 15:49: 132 chunks, 135,526 positions from 2,687 games.
  - This was the trainer version at that time: grid 0.1–30, COMPARE, table-only output, and no streaming yet. Wall time about 2.4 h.
  - Lambda 1.0 was chosen.
- **`bysize.txt` (verified):**
  - The trial weights vs this run's table-only fit, on the 22,352 test positions (1,063 game-sides) in every chunk saved by 18:15. That is pass 1 complete plus 27 of 32 pass-2 shards.
- **Deployed:** `opp_model_table.json`, the fit with the threat weights trained at 0, is now `bot/data/opp_model.json`.
