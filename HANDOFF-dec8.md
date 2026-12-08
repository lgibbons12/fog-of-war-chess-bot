# Handoff, Dec 8 2026 (about 07:00 UTC)

Short state of play so a new session or teammate can pick up. Older context is in `HANDOFF.md`.

## Deadlines

- Bot submission: **Thu Dec 11, 11:59 PM**.
- Report: **Sun Dec 13**.

## Arena

- Live on the arena: `misty_sf`.
- Recommended next upload: **`msf_cd`** (misty_sf plus the mate fix, clock management and deep search, without king-first). The zip is in the project files at `round-robin-dec8/msf_cd.zip`. Rebuild it with `scripts/package.sh msf_cd` on `misty-sf-dec8`.

## Evidence

- **Round-robin (Azure, 2 vCPU / 4 GB per game):** `msf_cd` leads. The current table is `docs/results/2026-12-08-roundrobin/archive-0645utc-msf-variants.txt` (234 games among the msf variants; msf_cd +73 Elo, 61% [46, 75]). All 844 games played so far are in `roundrobin-all-games.jsonl` in the same folder. The leaders' CIs still overlap.
- **Hardened Obscuro (`obscuro2`, commit 50eec17):** stable, with no crashes or timeouts and 3.4 s a move, but weak. It scored 5 of 21 against the top msf bots, including 0 of 5 against msf_cd and 1 of 9 against msf_clock.
- **Laptop 10-0 result: invalid.** The msf bots ran without Stockfish in that run. Don't cite it.
- **Liam's oracle attacker (40 games each, Azure):** every bot on Misty's exact belief scores 0.83 to 0.95: msf_clock 0.95, msf_all 0.94, msf_deep 0.93, obscuro 0.94, msf_king 0.84, misty_sf 0.83. The particle-belief bots (sf_*, deep_book, sf-leaf) score 0.58 to 0.70, and v7 scores 0.44. The test can't separate the top msf bots. Details are on `roundrobin-dec7` in `docs/results/2026-12-08-round-robin/`.

## Still running (cloud round-robin)

- `hybrid_v1` (Obscuro proposes, msf verifies; ADR 0054 on `misty-sf-dec8`).
- `msf_cd_tm` (more thinking time; 4.1 s a move, lowest clock 37 s, so watch the clock).
- The deep-node builds (deep vs wide).

## Branches

- `misty-sf-dec8`: msf code, ADR 0050 (spec, ablations) and ADR 0054.
- `roundrobin-dec7`: all candidates merged, the Azure round-robin and oracle tooling, and the oracle and quiz results.
- `adr-dec8` (this branch): ADR index, bot registry (`docs/bots/README.md`), and the raw round-robin games.
- `results-dec7`, `v8-hdfix`: earlier v8-vs-v7 work and the hidden-danger fix.
