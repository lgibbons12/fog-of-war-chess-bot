# V16 four-ply timing

**Verified** on an Apple M5 Pro with macOS and Python 3.12.1. The timed
comparison used two roots per pass and a continuation width of three at four
plies. Both passes had separate 650 ms deadlines.

| Scenario | Three plies | Additional four-ply pass |
|---|---:|---:|
| White at the start, one possible history | 24 ms | 59 ms |
| Black after a hidden a2a3, six possible histories | 145 ms | 407 ms |

**Unverified:** completion times in longer histories and playing strength.
See [raw timings](timing.txt), [test output](tests.log), and
[ADR 0075](../../adr/0075-v16-four-ply-tree.md).

From the V16 repository run `PYTHONPATH=. python3 docs/results/2026-12-09-v16-four-ply/bench.py`.
