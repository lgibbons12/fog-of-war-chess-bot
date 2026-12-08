# Cloud round-robin: raw games and standings (Dec 8, 2026, snapshot 01:20 ET)

Produced by the round-robin cloud session (every bot head to head, both colors, arena-like clocks,
lenient error handling); copied here unchanged so the numbers in the bot registry and ADR 0053 can be
regenerated. Labels: **verified by that session**; the two checks marked below were re-run here.

## Files

- `roundrobin-all-games.jsonl`: all 724 games played so far, one per line (`gid`, `white`, `black`,
  `result`, `reason`, `plies`, `clocks`, `wall`). 28 bots over the night's rosters.
- `standings-0120et.md`: active-pool standings at 01:20 ET (W-D-L, score).
- `archive-0557utc-ablation-full.txt`, `archive-0557utc-all-bots-ever.txt`: full cross tables with
  Bradley-Terry Elo and bootstrap CIs at 00:57 ET (ablation roster / every bot ever).
- `interim-0535utc.txt`: the 176-game ablation snapshot cited in ADR 0050.

## Standings at 01:20 ET (active pool)

| Bot | W-D-L | Games | Score |
|---|---|---|---|
| `msf_cd` (clock + deep, no king rule) | 23-1-12 | 36 | **65%** |
| `msf_clock` | 26-0-19 | 45 | 58% |
| `msf_kcd_wide` | 20-1-15 | 36 | 57% |
| `msf_king` | 26-1-21 | 48 | 55% |
| `msf_deep` | 21-0-19 | 40 | 52% |
| `msf_kcd` | 21-1-24 | 46 | 47% |
| `misty_sf` | 20-2-27 | 49 | 43% |
| `msf_kcd2` | 18-0-24 | 42 | 43% |
| `msf_kcd_clock2` | 13-0-26 | 39 | 33% |
| `msf_cd_tm` | 0-0-1 | 1 | – |

## Findings

- `msf_cd` leads at 65% (36 games; a 95% interval is roughly ±16 points, so not yet separated from
  `msf_clock` / `msf_kcd_wide`).
- **King-first helps alone, seems to hurt in combination:** `msf_king` was top of the 00:35 ablation
  (+206 Elo) but the king+clock+deep builds (`msf_kcd`, `msf_kcd2`, `msf_kcd_clock2`) score 33–47%,
  below `msf_cd` without the king rule. Unverified why; one guess is that the king filter throws away
  the extra boards' information that clock/deep buy.
- **`obscuro` dropped from the active pool** at 22% (round-robin session's figure). Re-checked here
  from the jsonl: 0.314 over its 102 games against `misty_sf` / `msf_*`, 0.454 over all 131 games
  (verified). It also had the only time forfeit of the night (`s2_obscuro_vs_msf_repair_9c994d`, verified),
  and an out-of-memory kill in the Azure oracle suite (belief set grew to 10.4 million boards).
- End reasons over all 724 games: king capturable, threefold repetition, 50-move rule, 1 time forfeit.

Used by: `docs/bots/README.md`, ADR 0053.
