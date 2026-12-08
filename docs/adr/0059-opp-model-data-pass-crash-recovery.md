# 0059. Build opponent-model training data with crash-skipping workers and 8 GB per worker

- **Status:** Proposed
- **Date:** 2026-12-08
- **Step:** 4 (opponent model, stage 1; ADR 0058)
- **Decided by:** Claude Code (AJ approved Azure spend for data pulls, replays, training and evaluation, Dec 8 17:22 UTC)
- **Source:** branch `claude/project-thread-03xwzp` (from `opp-model-dec8`, commit `de68502`); status and logs in `docs/results/2026-12-08-opp-model-data/README.md`

## Context

ADR 0058's stage-1 linear model trains on replays of every 1700+ game-side in the Dec 5 public arena dump. That dump has 10,311 games, which give 9,619 game-sides, 353 of them ours. Each game-side is replayed through Misty's exact belief (msf_cd_bc, 1M cap). `scripts/opp_model/azure_gen.py` runs these replays across Azure container instances: 2 vCPU and 8 GB per container, 2 gen.py workers per container, 28 shards.

The first pass (started 12:44 EST) went wrong in three ways:

- **Workers died partway.** In 4 of the 6 finished shards, one or both gen.py workers stopped partway, and each dead worker dropped the rest of its sub-shard. Shard 6 returned an empty archive; 7, 9 and 11 lost a whole worker; 8 and 12 were cut short. Only 744 of the 9,619 game-sides were saved.
- **Likely causes:** either an OOM kill at about 4 GB per worker (container logs show |P| of up to 17.6M before the downsample to 1M), or a Rust panic, which surfaces as pyo3 `PanicException`. That is a `BaseException`, and gen.py only caught `Exception`.
- **Cost:** a replay costs about 50 to 60 CPU-seconds per game-side, not the 15 that ADR 0058 assumed. With 14 slots, the second wave would have hit the run's 300-minute timeout, and on timeout azure_gen deletes the resource group, losing all work still in flight.

## Decision

1. **Stop pass 1 safely.**
   - Hard-kill the pass-1 orchestrator, so its cleanup block does not delete the 8 containers that had been running for about 80 minutes (shards 0–5, 10, 13; 2,752 game-sides).
   - Delete the 5 shards it had just started with the old code (14–18).
   - A separate collector waits for the 8 surviving containers, downloads their results into `replays/opp-model/azure-1700`, then deletes the old resource group.
2. **gen.py.**
   - Before each game it writes the game index to `out/s<sub>.cur`.
   - It skips games listed in `out/s<sub>.bad`.
   - It catches `BaseException` per game, apart from `KeyboardInterrupt` and `SystemExit`.
3. **gen_boot.py.**
   - It supervises each worker. When a worker exits non-zero, gen_boot appends the `.cur` game to `.bad` and restarts the worker, at most 40 times.
   - Chunks already written are kept. The chunk in progress is recomputed without the bad game.
4. **azure_gen.py.** When every slot is busy and shards are still waiting, it rechecks region quota every 3 minutes. That lets it use slots freed by other jobs, such as the old containers.
5. **Pass 2.**
   - It covers the 6,123 game-sides that are neither saved nor in flight (list `replays/opp-model/rest1700.jsonl`).
   - Settings: 32 shards, `--memory 16` (8 GB per worker), `--timeout-min 600`.
   - Output goes to `replays/opp-model/azure-1700b`.
6. **Gaps.** Any gaps left by the old in-flight shards get a small third pass with the fixed code.

## Alternatives considered

- **Let pass 1 finish:** about 50% data loss from dead workers, and the second wave would hit the timeout. Rejected.
- **Delete everything and restart:** wastes about 8 × 80 container-minutes of work in flight. Rejected in favour of the collector.
- **One worker per container instead of 16 GB:** same memory per worker, but twice the containers against a fixed core quota. Rejected.
- **Isolate each game in its own process:** robust, but costs a Python and Rust start-up per game. The restart-and-skip supervisor costs nothing until a crash. Rejected.

## Evidence

- **verified:** pass-1 chunk files per sub-shard: shard 7 `s14`×7 only; 8 `s16`×3, `s17`×2; 9 `s19`×4; 11 `s23`×7; 12 `s24`×2, `s25`×5 (7 chunks = a full sub-shard of 172 game-sides). Shard 6's archive held only an empty directory, 177 bytes.
- **verified:** container logs show throughput of 75 of 172 games after 3,725 s, and 50 of 172 after 3,018 s, per worker.
- **verified:** a smoke test of the fixed pipeline on Azure (4 game-sides, 1 shard, 16 GB) took 5.5 minutes, produced 2 chunks, and its resource group was deleted.
- **unverified:** whether OOM or Rust panics killed the workers. The supervisor's restart lines (`worker s<sub> exit <code> on game <n>`) and the `.bad` files will tell: exit code -9 means OOM, anything else a crash.
- **resolved, not a sampling problem:** `hit=True` in all smoke-test positions was a gen.py bug: `hit` compared the truncated `cands` (k boards) against `drawn` (k + 1), so it was always True. The field is unused in training and evaluation, and the uniform baseline comes from the 4,000-board `wide` samples. Fixed on this branch (commit 4b4489f) for later runs; passes 1 and 2 carry the always-True value. The original note, kept for the record: the "uniform" lineup draws may not be uniform. In the pass-1 smoke test, 73 of 73 positions had `hit=True`, meaning the true board was among the ~32 boards drawn, even at |P| ≈ 61k. If `ag._boards()` is not a uniform draw, the negatives and the "uniform baseline" numbers are biased. This needs a check before the stage-1 gate is trusted.

## Consequences

- **Accepted cost:** about 6,100 × 55 CPU-s ≈ 94 CPU-hours on Azure for pass 2, plus 16 GB containers.
- **Accepted loss:** games that crash twice are dropped and listed in `.bad`.
- **Training:** linear training on the full set waits for pass 2 and the collector. A trial run on the 744 saved game-sides checks the trainer end to end.
- **Follow-ups:**
  - Gap pass for the old shards.
  - Port the gen.py fix to `opp-model-dec8` if that branch is kept as the main line.
