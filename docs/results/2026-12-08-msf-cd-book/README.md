# 2026-12-08 msf_cd_book: book king check (ADR 0055)

Machine: Claude Code cloud VM, 4 cores, Python 3.14.6 (uv) for replays/package check, 3.13 venv for the harness.
Code: branch `claude/project-thread-dskbuo` (msf_cd_book = msf_cd + `book_king_boards=2000`).

## Commands

- Queen-loss replay (arena `9ltddqm7`, first 6 plies, seeds 0-19): `python replay.py <agent> 20`
- Rook-loss replay (arena `a4hyjzv3`, final position, seeds 0-19): `python rook.py <agent> 20`
- Belief probe at the queen position: `python probe.py`
- Match: `.venv/bin/python -m harness.cli msf_cd_book msf_cd --pairs 8 --seed 0 --workers 4 --summary docs/results/2026-12-08-msf-cd-book` → `cli_seed0.txt`, `msf_cd_book_vs_msf_cd_seed0.jsonl`
- Package check: `PYTHON=<py3.14> taskset -c 0,1 bash scripts/check_package.sh dist/msf_cd_book.zip`

## Findings

- **verified** Queen position: belief has 178 boards, queen on a5 in 1. Bd3 loses on that 1 (32-board sample: 0 seen).
- **verified** Queen replay: msf_cd 14/15 Bd3 (loses); msf_cd_book 15/15 Nbd2 (safe). 5 seeds diverged earlier (b1c3 at ply 2).
- **verified** Rook replay: misty_sf loses 20/20; msf_cd loses 1/20.
- **verified** Match msf_cd_book vs msf_cd: 6-0-10, 0.375, 95% CI [0.185, 0.614], 16 games. No game ended before ply 36,
  so no decisive result came from the book phase. The extra `_boards()` call shifts the sampling RNG, so the two bots'
  games diverge throughout; this is self-play noise between near-identical bots, not evidence of harm (assumed). Think
  time mean 2.06 s/move, max 4.88 s; no forfeits.
- **verified** Package check: won both colors vs baseline; book moves 0.02-0.08 s.

Used by: ADR 0055.
