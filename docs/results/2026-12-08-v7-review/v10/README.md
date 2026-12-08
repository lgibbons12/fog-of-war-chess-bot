# misty_sf (arena v10) first 6 rated games, Dec 8 2026 ~04:45-04:53 UTC

Same tools as `../v9/` (`analyze_losses.py --replays data/arena-v10`, `material_events.py`). Verified from replays and logs.

| Game | Color | Opponent (rating) | Result | How it ended | Material at end | Mean / max think | Clock at end |
|---|---|---|---|---|---|---|---|
| kjfqleum | W | Shadow Strategy (1215) | W | opponent missed our unseen check (3 safe moves) | +14 | 1.78 / 3.4 s | 188 s |
| gpqz68z9 | B | Shadow Strategy (1215) | W | mate (opponent had 0 safe moves) | +12 | 1.90 / 3.7 s | 184 s |
| tflmr8g6 | B | Shadow Strategy (1215) | W | opponent missed our unseen check (3 safe moves) | -4 | 2.20 / 3.4 s | 176 s |
| eub6x0bt | W | TA Baseline P (1227) | W | opponent moved into capture (34 safe moves) | +5 | 1.94 / 3.0 s | 181 s |
| 7xcusl31 | W | Shadow Strategy (1215) | **D** | threefold repetition while +17 | +17 | 2.17 / 3.5 s | 173 s |
| eoqxbtzp | B | TA Baseline P (1227) | W | opponent moved into capture (8 safe moves) | +15 | 2.60 / 4.1 s | 149 s |

- **No losses, no crashes, no timeouts.** Logs show only `MSF` decision lines and 8 Rust belief downsamples, no errors.
- **Wins are mostly earned:** material +5 to +15 in 5 of 6 games (v7 was -8 to -27 in its losses). Material lost to
  hidden pieces is far lower than v7's. One win (tflmr8g6) came from 4 points down.
- **Drew a won game:** 7xcusl31 ended R+B+B+N vs bare king, +17, with only 3 or 4 possible boards. From ply 70 it
  shuffled the rook h7-g7 while every move scored 1.000, and it drew by threefold. Assumed cause: the score
  saturates at a win probability of 1.0, so no move looks better than another, and repetition isn't penalised.
- **Clock still underused:** about 2 s a move, finishing with 149 to 188 s.
- **Opponents are weak:** all six games came against teams rated 1215 to 1227. None of the field's strong teams yet.
