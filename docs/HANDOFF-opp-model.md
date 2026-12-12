# Handoff: learned opponent-position model (Dec 8, 2:40 PM ET)

Decisions and status: ADR 0058 (this branch). Numbers: docs/results/2026-12-08-opp-model-stage1/.

- **Bot:** `msf_om1` (registry) = `msf_cd_bc` + stage-1 linear model: Rust `score_top_k` scans all of P,
  64 top boards + 32 uniform go to Stockfish; king checks uniform. Weights `bot/data/opp_model.json`
  (422 game-sides, threat weights 0; data/ is gitignored, so `git add -f`). Rebuilt `fow_rust` .so ships
  in `bot/vendor/fow_rust/` (source patch in results/rust/score_top_k.patch, build with maturin + zig,
  manylinux_2_28, abi3-py311). Zip: `scripts/package.sh msf_om1`. NOT uploaded; needs AJ's go.
- **Azure data pass (laptop, branch claude/project-thread-03xwzp, ADR 0059):** pass 1 kept 744 game-sides
  (workers died). 8 old containers collected into replays\opp-model\azure-1700; pass 2 (6,123 game-sides,
  fixed scripts) writes replays\opp-model\azure-1700b; ETA ~7 PM ET. Student subscription: 5 regions, no
  more quota. Resource groups delete themselves at run end.
- **Training:** `scripts/opp_model/train_linear.py` on all saved chunks; stages at ~3,500 game-sides
  (~3:45 PM) and full (~7 PM). To deploy a new model: copy its opp_model.json to bot/data/, zero the
  threat weights (OFF_THREAT..OFF_DEV), rerun `docs/results/2026-12-08-opp-model-stage1/bysize.py` and the
  quiz (`quiz/omquiz.py`), rebuild the zip.
- **Next (AJ's order):** full retrain tested first; then compare board mixes (64 top + 32 uniform / 64 top
  + 32 model-weighted / 32 + 32 + 32) on true-board survival and spread (top 64 covers 7 enemy king squares
  vs 16 random), then quiz, then a 60-game Azure match vs msf_cd_bc. King check untouched until then.
- **Known:** `test_leakage` fails on the vendored `fow_chess` import (predates this work).
