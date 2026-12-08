# Overnight variants vs `msf_cd` (Azure waves 1 and 2, Dec 8)

Head-to-head matches on Azure Container Instances. Each container has 2 vCPU and 4 GB, runs Python 3.14.8, and plays one game at a time, 180 s + 2 s per move. Every pair plays both colours. Used by ADRs [0057](../../adr/0057-no-engine-fixes-msf-cd-bc.md) and [0060](../../adr/0060-upload-msf-cd-bc-arena-v12.md).

## Wave 1: one change at a time vs `msf_cd` (commit `246e3b0`)

```
python -u scripts/azure_match.py --round-robin <variants> --vs msf_cd --pairs 20 --pairs-per-shard 2 --ref HEAD --out replays/azure/overnight-wave1
```

- `wave1/report.txt` is the pooled summary over all variants: 160 games, 0.463 [0.387, 0.540], $1.06. `wave1/shards.json` maps each shard to its variant.
- Per variant (coordinator summary, **not re-derived here**):

  | Variant | Score vs `msf_cd` (40 games) |
  |---|---:|
  | `msf_cd_cap1m` | about 0.575 |
  | `msf_cd_book` | about 0.562 |
  | `deepen` | about 0.36 |
  | fog check | about 0.35 |

## Wave 2: `msf_cd_bc` (commit `be29bb71f2`)

Started Dec 8 11:39 local time; the three runs ran back to back:

```
python -u scripts/azure_match.py --round-robin msf_cd_bc --vs msf_cd    --pairs 30 --pairs-per-shard 2 --ref HEAD --timeout-min 200 --out replays/azure/overnight-wave2a
python -u scripts/azure_match.py --round-robin msf_cd_bc --vs msf_clock --pairs 10 --pairs-per-shard 2 --ref HEAD --timeout-min 200 --out replays/azure/overnight-wave2b
python -u scripts/azure_match.py --round-robin msf_cd_bc --vs misty_sf  --pairs 10 --pairs-per-shard 2 --ref HEAD --timeout-min 200 --out replays/azure/overnight-wave2c
```

**Verified** (`wave2/{a,b,c}/report.txt`, raw games in `pooled.jsonl`, driver log `wave2/driver.log`):

| Opponent | Games | W-D-L | Score [95% CI] | As White | As Black | Mean think | Max think | Lowest final clock* | Cost |
|---|---:|---|---|---:|---:|---:|---:|---:|---:|
| `msf_cd` | 60 | 35-0-25 | 0.583 [0.457, 0.699] | 0.867 | 0.300 | 2.37 s | 5.47 s | 93.5 s | $0.38 |
| `msf_clock` | 20 | 11-0-9 | 0.550 [0.342, 0.742] | 0.900 | 0.200 | 2.56 s | 5.40 s | 115.2 s | $0.13 |
| `misty_sf` | 20 | 8-0-12 | 0.400 [0.219, 0.613] | 0.600 | 0.200 | 2.50 s | 5.11 s | 114.7 s | $0.10 |

\* Estimated as 180 + 2 × (our moves) − (our think total).

- All games ended on King capturable, with 0 errors and 0 forfeits.
- Two shards hit a Docker Hub registry error in francecentral at launch. They were retried, and no games were lost.
- All three resource groups were deleted, and the deletion was confirmed.

## Package check of the v12 zip

The check is `package-check/check.txt`:

- It ran `scripts/check_package.sh dist/msf_cd_bc.zip` inside the `fow-run:latest` Docker image (Python 3.14.10, `--cpus 2 --memory 4g`). The laptop has no WSL Ubuntu.
- It won both games against baseline on King capturable, with no forfeit.
- Think time was 2.8 s per move on average as White (max 4.6 s) and 4.0 s as Black (max 6.8 s), measured from the referee protocol timestamps. So Stockfish was running.
