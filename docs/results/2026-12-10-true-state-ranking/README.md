# Which methods keep the true board high in the opponent belief?

## Experimental design

The corpus is the 62 completed v21 games from the December 10 arena snapshot. The move policies were fit on earlier games. We used a fixed game-ID split, 40 development replays and 22 validation replays, from a seed-211 sample of sorted IDs. We chose two challengers on development by their mean top-six rate across widths 48 and 432. The 22 validation games were held out of this choice. They are from the same arena snapshot as development.

The offline replay feeds the v21 side's recorded fog observations and own actions to the existing referee-compatible belief expansion. Each method sees the same legal moves, observations, starting position, and width. Deadlines are disabled for the ranking comparison. The referee's actual positions are used only after each update to score the result.

The primary metric is the per-game fraction of NeuMan decisions through ply 32 where the true position is among the six highest-ranked retained histories. Initial and terminal positions are excluded. A missing or empty beam counts as a miss. Average each game equally and use width-matched differences against expanded-top. The reported interval resamples matched games 5,000 times with seed 211. This is an exploratory interval for each comparison. The six-history cutoff matches the live tree's selection limit. Additional measures include top-one rate, any-rank coverage, reciprocal rank with misses scored as zero, exact move-history retention, beam collapse, and the first lost position. Position matches include the board, turn, castling, relevant en passant, and the halfmove clock. Exact history is measured separately.

## Compared methods

| Config | Move prior | Retention rule |
|---|---|---|
| capture-top | Original v21 capture weighting | Keep the highest-weight histories |
| original-top | 197-game observation policy | Keep the highest-weight histories |
| expanded-top | 649-game observation policy | Keep the highest-weight histories |
| tempered-top | Expanded policy at temperature 1.5 | Keep the highest-weight histories |
| mixture-top | 75% expanded policy and 25% separately normalized full-board feature prior | Keep the highest-weight histories |
| expanded-unique | Expanded policy | Keep the best history for each board and use its own weight |
| expanded-mass | Expanded policy | Sum mass for each board and propagate its highest-weight history |
| expanded-diverse | Expanded policy | Sum board mass, then reserve a quarter of slots for additional king, queen and rook placements |
| expanded-systematic | Expanded policy | Keep the best 75% of histories and fill the other slots with systematic posterior sampling without duplicate indices |

Board grouping is an approximation. It combines positions with the same rule-position key and halfmove clock even when their repetition records or opponent histories differ. The selected representative retains its own full history and repetition counters. The exact-history metric helps expose the cost of that choice. No production agent behavior was changed.

## Commands and raw records

Run from the v16-hidden-test checkout on an Apple M5 Pro with Python 3.12. Width 48 is the live starting width and 432 is its largest recovery width. Each trace records the best true-board rank, exact history rank, total mass assigned to the true position, beam size, number of unique positions, and first rank before pruning, by ply. Timing in concurrent offline jobs is descriptive. The timed check uses the production preflight's deadlines and is reported separately.

    out=docs/results/2026-12-10-true-state-ranking
    replays=../fog-of-war-chess-bot/replays/neuman-v21
    original=bot/data/observation_policy.json.gz
    expanded=bot/data/observation_policy_expanded.json.gz
    set -o pipefail
    python3 -m harness.true_state_ranking "$replays" "$original" "$expanded" --fold development | gzip > "$out/development.jsonl.gz"
    python3 -m harness.summarize_true_state_ranking "$out/development.jsonl.gz" > "$out/development-summary.json"
    python3 -m harness.summarize_true_state_ranking "$out/development.jsonl.gz" --finalists > "$out/finalists.txt"
    python3 -m harness.true_state_ranking "$replays" "$original" "$expanded" --fold validation --configs capture-top original-top expanded-top --workers 4 | gzip > "$out/validation-controls.jsonl.gz"

## Validation findings

**Verified.** Development selected `expanded-unique` and `expanded-mass`.
On the 22-game held-out validation fold, at width 48 `expanded-unique`
reached 0.5483 top-six and `expanded-mass` reached 0.5540, versus 0.5256
for `expanded-top`. At width 432 they reached 0.5966 and 0.5852, versus
0.5597 for `expanded-top`. The held-out 95% matched-game intervals for
top-six improvement over `expanded-top` were positive for both finalists
at both widths. `expanded-unique` preserved exact histories more clearly,
while `expanded-mass` improved board coverage. Neither result establishes
live match improvement.

### Wider held-out check

**Verified.** Development and validation reruns added widths 864 and
1296. On the 22-game validation fold:

| Width | expanded-top | expanded-mass | expanded-mass-systematic | expanded-unique |
|---:|---:|---:|---:|---:|
| 432 | 55.97% | 58.52% | 58.52% | **59.66%** |
| 864 | 55.97% | 58.52% | 58.52% | **59.94%** |
| 1296 | 57.10% | 59.94% | 59.94% | **60.23%** |

At width 864, `expanded-unique`'s matched-game interval over
`expanded-top` was [0.285, 8.523] percentage points. At width 1296,
the interval included zero at its lower endpoint. The larger widths did
not produce a qualitatively new finalist: `expanded-unique` remained
best, while board coverage methods improved but did not clearly dominate.

The implementation now registers
`msf_om2tg_hidden_tree_observation_unique` as a non-default candidate.
It uses the 649-game expanded move policy and keeps the highest-weight
history for each rule-position and halfmove-clock board key. The existing
top-ranked agent remains the control.
