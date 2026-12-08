# Liam's local-testing suite for every candidate (Dec 8, 2026)

Branch `roundrobin-dec7`: one checkout with every candidate (v8-hdfix, stockfish-belief-dec7,
sf-leaf-dec7, obscuro-dec7 fb3edcf, misty-sf-dec8, lgibbons/local-testing). The head-to-head
round-robin itself ran in a cloud session; its raw games are on `adr-dec8` in
`docs/results/2026-12-08-roundrobin/`. This folder holds the two tests from Liam's suite
(`lgibbons/local-testing`, ADR 0037 there): the **oracle attacker** and the **king2 replay quiz**.

## 1. Oracle attacker (Azure, verified)

`oracle_attacker` (`harness/oracle_agent.py`) sees the true board, never hangs its king, plays a
forced king capture whenever one exists, else `hunter`'s choice. Each bot plays 20 pairs (40 games,
both colors), seed 10, `--lenient`, one game per 2-vCPU / 4 GB Azure container (arena-like).

```sh
python scripts/azure_match.py --round-robin sf_all,sf_top8,hybrid_all_sf,hybrid_all_deep_book,obscuro,hybrid_all_diag \
    --vs oracle_attacker --pairs 20 --pairs-per-shard 2 --seed 10 --workers 1 --lenient --out replays/azure/oracle-suite
python scripts/azure_match.py --round-robin misty_sf,msf_king,msf_clock,msf_deep,msf_all \
    --vs oracle_attacker --pairs 20 --pairs-per-shard 2 --seed 10 --workers 1 --lenient --out replays/azure/oracle-suite-msf
python docs/results/2026-12-08-round-robin/score_shards.py <out dir>
```

Source commits: 8ee8ba0 (first run), 24984fa (msf run). Python 3.14.8 (`python:3.14.8-slim`), Stockfish 19.

| Bot | Games | Score vs oracle | 95% CI (Wilson) | W/D/L | Think mean / max (s) |
|---|---:|---|---|---|---|
| `msf_clock` | 40 | 0.950 | [0.835, 0.986] | 38/0/2 | 2.79 / 7.8 |
| `msf_all` | 40 | 0.938 | [0.818, 0.980] | 37/1/2 | 2.64 / 4.5 |
| `msf_deep` | 40 | 0.925 | [0.801, 0.974] | 37/0/3 | 1.44 / 5.0 |
| `obscuro` | 36 | 0.944 | [0.819, 0.985] | 32/4/0 | 2.58 / 3.8 |
| `msf_king` | 40 | 0.838 | [0.695, 0.921] | 33/1/6 | 1.41 / 4.1 |
| `misty_sf` | 40 | 0.825 | [0.680, 0.913] | 29/8/3 | 1.44 / 3.9 |
| `hybrid_all_sf` (sf-leaf) | 40 | 0.700 | [0.546, 0.819] | 27/2/11 | 2.54 / 4.5 |
| `sf_top8` | 40 | 0.613 | [0.458, 0.747] | 22/5/13 | 1.40 / 2.4 |
| `hybrid_all_deep_book` | 40 | 0.600 | [0.446, 0.737] | 17/14/9 | 2.35 / 4.5 |
| `sf_all` | 40 | 0.575 | [0.422, 0.715] | 20/6/14 | 1.13 / 2.7 |
| `hybrid_all_diag` (v7) | 40 | 0.438 | [0.296, 0.590] | 13/9/18 | 2.61 / 4.6 |

The msf run is complete (50 shards, 200 games incl. both colors; raw rows and table in `oracle-suite-msf/`, 38 min on Azure, about $0.62). `obscuro` has 36 games because one shard was killed for memory.

Findings:

- **Exact belief wins (verified):** every bot on Misty's Rust belief (`obscuro`, `misty_sf`, `msf_*`)
  scores 0.81–0.94; every bot on our particle belief scores 0.44–0.70.
- **The mate fix is visible here (verified):** `misty_sf` drew 8 of 40 by threefold repetition; the
  `msf_*` bots (all with the mate fix) drew 0–1.
- **`obscuro` ran out of memory (verified):** shard 34 was killed (exit 137 on a 4 GB container). Its
  log (`oracle-suite/shard034.log`) shows the belief set growing 3,622 → 53,525 → 457,800 → 2.5 M →
  10.4 M boards over plies 108–116, with a 25 s observation step at the end. `ObscuroAgent` defaults
  to `p_max_size=None`; `misty_sf` caps at 200,000. On the arena (4 GiB) that is a loss. Counting the
  4 lost games as losses, `obscuro` scores 0.85.
- No other crashes or time losses. Mean think time 1.1–2.8 s a move.

## 2. King2 replay quiz (laptop, verified)

`harness/replay_quiz.py` on the 51 arena losses of v3, v6 and v7 (`docs/results/2026-12-08-local-testing/games/`),
seed 0, last 5 of our moves. Windows laptop shared with other threads (time-bounded searches got less CPU
than on the arena; `deep` runs single-process on Windows). `obscuro` / `misty_sf` can't run here (Linux-only
Rust extension).

| | v7 `hybrid_all` (Liam) | `hybrid_all_deep` (Liam) | `sf_all` | `sf_top8` | `hybrid_all_sf` |
|---|---|---|---|---|---|
| Losing moves avoided | 32/51 | 32/51 | 27/51 | 28/51 | 27/51 |
| …not lost next turn either | 25/51 | 26/51 | 24/51 | 25/51 | 24/51 |
| Bad earlier moves fixed (hung 3+) | 24/49 | 26/49 | **32/49** | 27/49 | 26/49 |
| Earlier moves made worse | 8 | 4 | 7 | 7 | 11 |
| Lost-next-turn moves fixed | 5/14 | 6/14 | **7/14** | 5/14 | 5/14 |
| Losses with a real escape | 28/51 | 30/51 | 29/51 | 28/51 | 27/51 |

Reading: the quiz barely separates these bots (differences of 1–5 out of 51, and it keeps feeding the
real game after a divergence). `sf_all` fixes the most earlier blunders. `deep_book`'s quiz was still running.

## 3. Improvement ideas (from these tests; unverified until tested)

- **`obscuro`:** cap the belief (`p_max_size`, e.g. 200k like `misty_sf`) and bound the observation
  step; without it, arena memory kills are likely.
- **`msf_*`:** the oracle can't separate `msf_clock`, `msf_all`, `msf_deep` (0.93–0.95, overlapping CIs); `msf_king` (0.84) is the weakest msf variant here, consistent with dropping king-first; use the head-to-head round-robin
  and the arena. The clock and deep changes are free wins on both tests; keep them.
- **Particle-belief bots (`sf_*`, sf-leaf, deep_book):** their ceiling is the belief. Drop them in favour
  of the exact belief rather than tuning further.

## Files

- `oracle-suite/`: shard rows (`shardNNN.jsonl`), `shards.json`, driver log, `table.md`, the OOM shard log.
- `quiz/`: per-agent quiz score blocks and per-move rows.
- `score_shards.py`: cross table from an `azure_match --round-robin/--vs` folder.
