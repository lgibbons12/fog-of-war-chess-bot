# 2026-12-08 opponent model: quiz items for board-selection / refit tests (ADR 0061)

- **`quiz_items.jsonl`:**
  - These are the 111 strong-team quiz items of ADR 0056 (overnight-variants), in the format `quiz/omquiz.py` reads.
  - The original file lived on a cloud VM and was not committed. `rebuild_items.py` rebuilds it from the graded rows (`overnight-variants/quiz_res2.jsonl`) plus the game files: the Dec 5 dump, and 4 of our games fetched from the public API.
  - **Verified:** all 111 rebuilt, and `moves[ply] == bad` for every item.
  - `elo_mover` is not kept.
- **`quiz_items_ourlosses.jsonl`:**
  - Built by `build_ourlosses.py` (public API, no token): every game NeuMan lost as v11 (`msf_cd`) or v12 (`msf_cd_bc`), at the 15:55 ET listing.
  - Items are marked the way `overnight-variants/build.py` marks them (K and H), with all items kept.
  - Result: 986 games listed, 18 v11/v12 losses, 46 items (16 K, 30 H).
  - The API gives no Elo, so `elo_opp` is 0; `opp`, `version` and `reason` are kept instead.
  - Only "King capturable" losses yield items, as in build.py.
