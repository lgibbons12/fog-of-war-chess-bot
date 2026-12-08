# 2026-12-08: stage-1 opponent-model training data (ADR 0058, ADR 0059)

Live status record, updated as the runs progress. The raw `.pkl` chunks are about 12 MB per 25 game-sides. They stay under `replays/opp-model/` on AJ's laptop (gitignored), not in git.

## What is being built

Training data for the stage-1 linear model that predicts the opponent's position (ADR 0058).

- **Source games:** every game-side whose hidden side is rated 1700+ in the Dec 5 public arena dump (`arena-replays.zip`: `data/arena` 10,106 games + `data/arena-neuman` 712 games).
- **List:** `make_list_all.py` read 10,311 games and produced 9,619 game-sides, 353 of them ours (`replays/opp-model/all1700.jsonl`).
- **Replay:** each game-side is replayed through Misty's exact belief (`msf_cd_bc`, 1M cap). At each of the observer's turns it stores the true board plus 31 boards drawn from the belief.

## Machine and commands

- **Orchestrator:** AJ's laptop (Windows 11, 12 cores, Python 3.13, az CLI 2.94).
- **Workers:** Azure Container Instances under "Azure for Students", in swedencentral, denmarkeast, francecentral, belgiumcentral and canadacentral. About 14 slots of 2 vCPU, shared with other jobs.

```
python scripts/opp_model/make_list_all.py <games-dec5> docs/results/2026-12-08-overnight-variants/elo.json replays/opp-model/all1700.jsonl 1700
# pass 1 (code at de68502)
python scripts/opp_model/azure_gen.py replays/opp-model/all1700.jsonl <games-dec5> --out replays/opp-model/azure-1700 --timeout-min 300
# pass 2 (fixed code, ADR 0059)
python scripts/opp_model/azure_gen.py replays/opp-model/rest1700.jsonl <games-dec5> --shards 32 --memory 16 --out replays/opp-model/azure-1700b --timeout-min 600
# training (once data is complete)
WORKERS=12 python scripts/opp_model/train_linear.py replays/opp-model/linear-1700 replays/opp-model/azure-1700/shard*/ replays/opp-model/azure-1700b/shard*/
```

`train_linear.py` globs `*.pkl` only directly inside each folder it is given, so pass the `shard*/` folders, not their parent.

## Timeline (EST, Dec 8)

| Time | Event |
|---|---|
| 12:40 | Smoke test, 4 game-sides on 1 shard: OK in 3.7 min. Resource group deleted. |
| 12:44 | Pass 1 starts: 28 shards on 14 slots. francecentral is lost to a Docker Hub registry error. |
| 13:06 | Shard 6 "done" in 20.6 min, with an **empty** archive. |
| 13:58 | Shards 7, 8, 9, 11, 12 done after about 73 min, several **missing whole sub-shards** (see ADR 0059). |
| 14:05 | Pass-1 orchestrator hard-killed, so its cleanup would not delete 8 running containers (shards 0–5, 10, 13). Old-code shards 14–18, just started, deleted. |
| 14:07 | Smoke test of the fixed code (16 GB): OK in 5.5 min. Resource group deleted. |
| 14:13 | Pass 2 starts: 6,123 game-sides, 32 shards, 7 slots at first, more as quota frees. The collector for the 8 old containers starts. A trial `train_linear` on the 744 saved game-sides starts. |
| 14:15 | Old shard 2 collected, complete (14 chunks = both workers survived). |

## Status (as of 14:20 EST)

| Part | Game-sides | State |
|---|---|---|
| Pass 1, saved | 744 | done (30 chunks, 349 MB) |
| Pass 1, in flight (shards 0–5, 10, 13) | 2,752 | collector running; shard 2 complete |
| Pass 2 | 6,123 | running, expected to finish around 19:00–20:00 EST (unverified estimate) |
| Gap pass for the old shards | tbd | after the collector |
| Linear training, full | n/a | waits for data |
| Linear training, trial on 744 | n/a | running |

## Findings so far

- **verified:** replay cost is about 50–60 CPU-s per game-side, against the 15 s assumed in ADR 0058. The full 9,619 take about 145 CPU-hours.
- **verified:** pass-1 workers at 4 GB died partway through. 744 of the first 2,064 game-sides were saved (shards 6, 7, 8, 9, 11, 12).
- **unverified:** the cause, OOM or Rust panic. Pass 2's supervisor log lines will tell.
- **resolved:** `hit=True` in 73 of 73 smoke-test positions was a gen.py bug (`hit` compared k boards against k + 1), not a sampling problem. The field is unused in training and evaluation. Fixed in commit 4b4489f for later runs.

## Cleanup

Each azure_gen run deletes its own resource group on exit. The pass-1 group `fow-gen-20261208-124446-vr9s8q8u` is deleted by the collector once its 8 containers finish. Leftovers can be found with `scripts/azure_match.py --cleanup`, which uses the same `purpose=fow-azure-match` tag.
