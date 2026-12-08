# Stockfish leaf values inside the GT-CFR search (`hybrid_all_sf`) vs v7

All 60 games of the local run (seed 0, 30 pairs), finished Dec 8 ~05:00 UTC. These games ran the code at
commit `b37307a`, before the piece-count fix (`e1b05d4`).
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

Azure (`scripts/azure_match.py`) couldn't be used during this run. A leftover resource group held all 30
container cores; it was deleted at AJ's request on Dec 8.

## Results (verified: games played; raw rows in `raw/r2_*.jsonl`)

| Games | W | D | L | Score for `hybrid_all_sf` | 95% Wilson CI |
|---|---|---|---|---|---|
| 60 (all) | 36 | 4 | 20 | 0.633 | [0.507, 0.744] |
| 30 as White | 17 | 2 | 11 | 0.600 | [0.423, 0.754] |
| 30 as Black | 19 | 2 | 9 | 0.667 | [0.488, 0.808] |

The pair-level score is 0.633 ± 0.119 (95%, normal approximation over 30 pairs), or [0.514, 0.752].
Results: 56 games ended by king capture and 4 by threefold repetition.

- **Verified:** `hybrid_all_sf` beats v7, but by less than the 15-game interim (0.767) suggested. The low end of both intervals is only just above 0.5.
- **Verified:** no game came within 15 s of flagging. The most think time in one game was 242 s, in a long game whose 180 s + 2 s budget was higher.
- **Verified, unexplained:** 10 of the 60 games had a move over 10 s, and the longest was 28.2 s, against the 4.5 s cap. The laptop was heavily overloaded by other threads' jobs throughout. v7's move times weren't recorded, so I can't tell whether this is load or the engine. **Unverified:** a pipelined batch can't be cut short at the deadline, and engine calls slow down under load.
- **Verified:** each of the three shards had one game print `misty: stockfish leaf off`. In each, the engine exited and that game finished on material leaves. The cause is confirmed: Stockfish 19 exits with "Unsupported position. Too many pieces" on piece counts no promotion can reach, and sampled worlds can contain them. Commit `e1b05d4` keeps those boards away from the engine and restarts a dead engine up to 3 times a game. These 60 games predate that fix.
- **Open:** confirm on Azure (clean 2-vCPU containers) with the fix, and play the candidates' round-robin.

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
