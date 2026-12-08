# 2026-12-08 arena v13 (msf_om2, ADR 0062): games as they come in

Public API, no token. `monitor.py CACHE` lists NeuMan's games, keeps version 13, caches `/api/games/<id>` and
prints W-D-L. `export.py CACHE games.txt` writes one line per game:
`id|v13|opponent (version)|our colour|result reason plies|uci moves|clocks` (white,black seconds after each ply).
Run every ~20 minutes from AJ's laptop while AJ was away; this file is rewritten with every new batch.

- **verified (18:08 ET):** 8 games, 7-0-1: TA Baseline S v3 3-1, Nightjar v1 2-0, smusebots v14 2-0. All ended in king capture; no forfeits, timeouts or errors.
- **verified (17:30 ET), the loss `q7i5634v`, 22 plies, as Black:**
  - We castled e8g8 while White's bishop had just moved d3→c4, a square hidden in our observation.
  - With f7 on f5 and d5 and e6 empty, nothing blocked c4 from g8, so the castle left our king capturable.
- **assumed:** the soft veto (a = 4) let the castle through where the hard veto would not. The cloud thread confirmed this on replays.
- **verified (18:30 ET):** 12 games, 8-0-4.
  - New since 18:08: Strongly Invisible v42 0-2, smusebots v14 1-1 (now 3-1 overall).
  - Final move of each loss (true board, our observation before the move):
    - `q7i5634v`: castled into a hidden Bc4; 39 safe moves existed; material level.
    - `ahj33tsz`: no safe move existed; down 5 vs 15.
    - `qvrrk3t0`: no safe move existed; 23 vs 28.
    - `fnr3y7lt`: 4 safe moves existed; down 1 vs 12.
  - The three new losses were decided before the end, with no safe move or with us far behind, not by a single final king blunder.
