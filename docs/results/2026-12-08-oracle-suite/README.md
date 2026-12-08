# Oracle suite on Azure: each candidate vs `oracle_attacker`

`scripts/azure_match.py` on branch `roundrobin-dec7` (source 8ee8ba0), Dec 7 23:34 to Dec 8 00:44 ET. 15 container
slots (2 vCPU each) in 5 regions. 20 pairs per candidate in both colors, against Liam's harness-only true-board
attacker (ADR 0038). Raw shards: `raw/` (`shards.json` maps each shard to its agent; `driver.log` is the driver output).

```sh
python docs/results/2026-12-08-oracle-suite/score.py docs/results/2026-12-08-oracle-suite/raw > scores.txt
```

Findings (verified): `obscuro` 0.944 (36 games), `hybrid_all_sf` 0.700, `sf_top8` 0.613, `hybrid_all_deep_book` 0.583,
`sf_all` 0.575, v7 0.431. 4 games each are missing for `obscuro`, `deep_book` and v7: shard 34 was killed (exit 137)
and two shards failed to start (Docker registry error). The `misty_sf` / `msf_*` oracle run was queued afterwards; its
results are not in this folder.

Used by ADRs 0045 and 0048 and `docs/bots/README.md`.
