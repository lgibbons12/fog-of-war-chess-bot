# 2026-12-08 overnight: v11 loss review, strong-team quiz, msf_cd variants

Used by ADRs 0056 and 0057. Machine: 4-core cloud VM (quiz, replays); Azure Container Instances, 2 vCPU per
game (matches). Code: branch `claude/project-thread-ghqpmi`.

## Arena replays (verified)
`analyze.py AGENT games_v11a.jsonl ID` replays an arena game through the agent's belief with the arena moves
forced; `caps.py` lists each capture of our pieces with the capturer's share of belief boards; `obstime.py CAP`
times belief updates. Findings in ADR 0056.

## Quiz (verified)
`build.py DATA elo.json` -> `items.jsonl` (111 items: 70 from games between 1600+ teams in the Dec 5 public
replay dump, 41 from our losses to 1500+ teams). `multi.py items.jsonl OUT shard n AGENTS...` grades several msf
configs on one belief replay. `summ.py` prints the table. Raw rows: `quiz_res2.jsonl` (round 1),
`quiz_res3.jsonl` (fog sweep, veto4k, msf_cd rerun), `quiz_res4.jsonl` (tilt).

| Bot | Passed |
| --- | --- |
| msf_cd | 56/111 (rerun 50/107, another 55/111) |
| msf_cd_fog25 | 56/107 |
| msf_cd_fog | 55/111 |
| msf_cd_prior | 54/111 |
| msf_cd_deepen | 53/111 |
| msf_cd_veto4k | 50/107 |
| msf_cd_hedge | 49/111 |
| msf_clock | 41/111 |
| misty_sf | 40/111 |

`diag_failed_K.jsonl`: for msf_cd's 29 failed king items, belief king-risk of the chosen, safest and truly safe
moves (25/29: chosen = belief-safest; the true board was in P in 20/29). `calibration.jsonl`: rank of the true
board's hidden threat within 256 belief boards, 319 positions from 1600+ games (mean 0.554; top decile 14.7%).

## Azure wave 1 (verified; files on AJ's laptop, dist\overnight-wave1\)
`scripts/azure_match.py --round-robin msf_cd_book,msf_cd_deepen,msf_cd_fog,msf_cd_cap1m --vs msf_cd --pairs 20
--pairs-per-shard 2 --bundle ... --ref claude/project-thread-ghqpmi` (commit 246e3b0), 160 games, 52 min, ~$1.06.

| Variant vs msf_cd | W-D-L | Score ± 95% | As White | As Black |
| --- | --- | --- | --- | --- |
| msf_cd_cap1m | 23-0-17 | 0.575 ± 0.15 | 0.75 | 0.40 |
| msf_cd_book | 22-1-17 | 0.562 ± 0.15 | 0.72 | 0.40 |
| msf_cd_deepen | 14-1-25 | 0.362 ± 0.15 | 0.62 | 0.10 |
| msf_cd_fog | 14-0-26 | 0.350 ± 0.15 | 0.70 | 0.00 |
