# Stockfish leaf values inside the GT-CFR search (`hybrid_all_sf`) vs v7

Interim results, written when 15 of the 60 planned games had finished (Dec 8, ~03:45 UTC).
ADR: [0041](../../adr/0041-stockfish-leaf-values.md).

## What changed

`hybrid_all_sf` is `hybrid_all` (v7, same play as the arena's `hybrid_all_diag`) with one change.
Every new non-terminal node in the Misty-port search (`bot/misty_search.py`) gets its leaf value from
Stockfish 19 `go depth 1` on the full hypothetical board, `tanh(cp/500)` clamped to ±0.99. Before, the
value was material only, `tanh(material/500)`, on the same scale. The code is in `bot/stockfish_leaf.py`.
Positions with no legal chess move score as lost for the side to move, because stalemate is a loss here.
Positions the engine could choke on fall back to material.

## Commands

Local Docker (`fow-dev` image: Python 3, chess 1.11.2). Three containers, each with `--cpus=2 --memory=4g`
and one game at a time, so each game gets two cores like the arena. The Stockfish binary is copied to the
container's local disk first:

```sh
docker run -d --rm --cpus=2 --memory=4g -v "<repo>:/repo:ro" -v "<repo>/replays/local:/out" -w /repo fow-dev \
  sh -c "cp bot/engine_bin/stockfish-linux-x86-64-universal /tmp/sf && chmod +x /tmp/sf && \
         FOW_STOCKFISH=/tmp/sf python3 shard.py hybrid_all_sf hybrid_all 0 <lo> <hi> /out/r2_sf_vs_v7_s0_<k>.jsonl"
```

`shard.py` (this folder) plays pairs `[lo, hi)` with the harness's own `pair_seeds`, so the games match
`python -m harness.cli hybrid_all_sf hybrid_all --pairs 30 --seed 0`. Shards: pairs 0–9, 10–19 and 20–29.
Machine: AJ's Windows laptop (10 cores) with Docker Desktop, shared with other threads' jobs.

Azure (`scripts/azure_match.py`) was not usable. A leftover resource group from an earlier run holds all
30 container cores. Clearing it is waiting on AJ.

## Results so far (verified: games played; raw rows in `raw/r2_*.jsonl`)

| Games | W | D | L | Score for `hybrid_all_sf` | 95% Wilson CI |
|---|---|---|---|---|---|
| 15 | 11 | 1 | 3 | 0.767 | [0.514, 0.911] |

- **Verified:** the interval's low end is above 0.5 after 15 games. This is an interim look, not a fixed-sample result, so treat it as provisional until all 60 games are in.
- **Verified:** total think time per game was at most 168.6 s, inside a 180 s + 2 s clock for those game lengths. The harness never forfeits on time, though.
- **Verified, needs a look:** the longest single move was 18.9 s, against the 4.5 s cap. One game also printed `misty: stockfish leaf off at ply 9`, which means the engine raised and that game fell back to material leaves. The failure text was not logged then. It is logged now (`misty_search: leaf evaluator failed: ...`).

## Search statistics from one local pair (`raw/first_pair_search_stats.txt`)

Windows laptop, harness with 2 workers, seed 0, pair 0. Means per move:

| Agent | Expansions | Nodes | Leaf evals | Search s | Decision s |
|---|---|---|---|---|---|
| `hybrid_all` (v7) | 11.7 | 482 | 0 | 1.32 | 2.95 |
| `hybrid_all_sf` | 3.0 | 196 | 199 | 1.78 | 2.20 |

- **Verified:** v7's search is already small, about 12 expansions a move. Stockfish leaves cut that to about 3 at the same budget.
- **Verified:** one `go depth 1` costs about 0.6–1 ms on an idle machine (Windows and Linux Docker), and 2.5–3.5 ms on the loaded laptop. Pipelining a batch saves about 20%.
- **Unverified:** whether the engine is worth more than the lost expansions in the arena. The head-to-head above suggests it is against v7.

## Files

- `raw/r2_sf_vs_v7_s0_{0,1,2}.jsonl`: one `GameSummary` row per game, from `hybrid_all_sf`'s point of view.
- `raw/first_pair_search_stats.txt`: per-move search statistics from the first local pair.
- `shard.py`: the shard runner used in the containers.
