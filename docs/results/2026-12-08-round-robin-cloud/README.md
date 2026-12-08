# Cloud round-robin of the Dec 8 candidates

Run by the "Run round-robin in the cloud" thread and its shard threads (cloud containers, 3+2, 2 cores per bot),
from zips in the project library `round-robin-dec8/`. Raw results: `raw/s1.jsonl` … `raw/s8.jsonl`, copied from the
library at 05:45 UTC Dec 8; the run was still going.

```sh
python docs/results/2026-12-08-round-robin-cloud/report.py                    # all games, all rosters
python docs/results/2026-12-08-round-robin-cloud/report.py docs/results/2026-12-08-round-robin-cloud/candidates.txt   # current roster
```

`report.py` is the thread's script; only its input path was changed. It gives a cross table, Wilson CIs and
Bradley-Terry Elo (mean 0, light prior, 200 bootstrap samples).

- `interim-0535utc.txt`: the thread's 05:35 table (176 games, 11 bots including `v8_sf2` and `v8_sf_book2`); cited by ADR 0050.
- `current-roster-0545utc.txt`: 9-bot roster, 216 games, 0 failures (verified, regenerated here). `msf_clock` +126 [+19, +241] leads; only its CI clears 0.
- `all-agents-0545utc.txt`: every game since the start, mixing rosters (verified). Weaker signal; used for bots no longer in the roster.

Used by ADRs 0045, 0048, 0050 and 0053, and `docs/bots/README.md`.
