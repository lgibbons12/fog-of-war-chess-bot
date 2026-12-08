# Results summary, Dec 7–8 2026 (night)

Where every bot candidate stands as of Dec 8, ~3:40 AM UTC (10:40 PM ET Dec 7). All scores are
local matches against **v7** (`hybrid_all_diag`, the bot live on the arena since Dec 7 ~5:20 PM ET),
from A's side, with 95% confidence intervals where we have them. **v7 is a weak yardstick**: v6
scored 0.787 against our earlier bots locally and still went 2-0-6 on the arena. The real tests are
the candidates against each other (a round-robin is next) and the arena itself.

## Decision so far

**`sf_all` is being uploaded to the arena** (AJ's call, Dec 8 ~3:28 AM UTC). The Stockfish thread
builds its zip; AJ uploads it. `deep_book`'s zip is built too (`dist/v8-hybrid_all_deep_book.zip`
on `v8-hdfix`) but was **not** uploaded.

## Candidates

| # | Candidate | Branch | What it is | Score vs v7 | Status |
|---|---|---|---|---|---|
| 1 | `sf_all` | `stockfish-belief-dec7` | v7's board tracking; Stockfish scores every safe move on each sampled board, 70% average case + 30% worst case | **0.95** over 40 games (SPRT), **0.889** over 27 (confirmation run) | Uploading to the arena |
| 2 | `sf_top8` | `stockfish-belief-dec7` | Same, but Stockfish scores only Misty's 8 best moves | 0.80 over 40, 0.849 over 43 | Fallback |
| 3 | Full Misty (Obscuro rebuild) | `obscuro-dec7` | The open-source Obscuro clone: Rust exact board tracking, Obscuro's game-theory search with Stockfish at the leaves | none yet; 40-game match about a third done | ~3 s/move on 2 cores; draws won endgames (fix in progress); most complex to package |
| 4 | v7 search + Stockfish leaves | `sf-leaf-dec7` | Our port of Misty's search with Stockfish replacing material-only scoring | none yet; 30-game match running | One test failure to check |
| 5 | `hybrid_all_deep_book` (best v8) | `v8-hdfix` | v7 + deeper two-core alpha-beta search + opening book | **0.850** [0.640, 0.948] over 20 (SPRT accepted ≥ 0.60) | Zip built, not uploaded |
| 6 | `hybrid_all_deep_hd_half_book` | `v8-hdfix` | #5 + hidden-danger penalty at half strength | 0.667 [0.467, 0.820] over 24 | Not adopted |
| 7 | `hybrid_all_deep_hd_book` | `v8-hdfix` | #5 + hidden-danger penalty at full strength | 0.604 [0.408, 0.772] over 24 | Not adopted |
| – | Learned board weighting | `learned-weighting-dec7` | Plan only (learn how to weight sampled boards from arena games) | – | Parked |

Numbers for 1–4 come from the threads that ran them (assumed here; their raw outputs live on those
branches). Numbers for 5–7 are verified, raw data in
[`docs/results/2026-12-07-v8-vs-v7/`](results/2026-12-07-v8-vs-v7/README.md). Seed 1 runs of 5–7 are
still going.

### Pros and cons

- **`sf_all`**: strongest so far, ~2 s/move with plenty of clock left, built and packaged. Changes how
  moves are scored instead of tuning v7. Risks: v7's board guesses are still approximate; one-step
  lookahead, so no planned hiding or bluffing; the bundled Stockfish has not run on Linux until the
  arena validates the upload.
- **`sf_top8`**: cheaper, but cannot find a move Misty's search missed, likely why it trails `sf_all`.
- **Obscuro rebuild**: highest ceiling (the only candidate that reasons about what the opponent
  knows); no strength numbers yet; packaging Rust + Stockfish is the hardest.
- **v7 search + Stockfish leaves**: small change to code we know; keeps the 256-board cap and slow
  Python tracking.
- **`deep_book`**: 0.85 against v7 and ready to ship, but still material-only scoring: tuning of the
  kind that did not carry over from local to arena with v6.
- **Hidden-danger variants**: lower than `deep_book`; full strength looks worse than half.

## Bug fixes on `v8-hdfix` (ADR 0037)

- An error inside the hidden-danger code set its weight to `None`; every later move then crashed
  and the bot played **random moves for the rest of the game**. Now the penalty just switches off.
- The hidden-danger estimate counted a piece that may be several types (bishop or queen) once per
  type. Now once.
- `--lenient` for `harness.cli` and `scripts/azure_match.py`: arena-like error handling in matches.

## Blockers

- **Azure quota.** Resource group `fow-match-20261207-180444-6g56ypcg` (a hybrid_all_deep vs
  hybrid_all run started 6:04 PM ET whose laptop driver died) still holds all 30 container cores in
  the five allowed regions, so new Azure runs get 0 slots. Its shard results are still in its blob
  storage (account `fowm6g56ypcg`). Save them, then `python scripts/azure_match.py --cleanup`. Until
  then every match runs on the laptop, where the threads share 12 threads and run slowly.
- **Obscuro build** waits for AJ's OK to commit locally on its branch.

## Next

1. Watch `sf_all`'s arena validation and first rated games.
2. Round-robin among `sf_all`, `sf_top8`, `deep_book` and the Obscuro rebuild once it has a result.
3. Clear the Azure group so those matches take about an hour instead of overnight.
