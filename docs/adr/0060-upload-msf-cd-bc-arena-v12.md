# 0060. Upload `msf_cd_bc` as arena v12

- **Status:** Accepted
- **Date:** 2026-12-08
- **Step:** arena uploads
- **Decided by:** AJ (upload asked for and done Dec 8, about 19:30 UTC / 2:30 PM ET); Claude Code (this record)
- **Source:** ADRs 0055, [0057](0057-no-engine-fixes-msf-cd-bc.md); [`docs/results/2026-12-08-overnight-variants/`](../results/2026-12-08-overnight-variants/README.md); zip sha256 `44543a9d25019a6305ea3367586435877668becc8cf95edf9dce50a4c6f0ba6a`

## Context

- Arena v11 `msf_cd` stood at 30-0-12 in the public API at Dec 8 17:54 UTC (all listed games; [`docs/results/2026-12-08-arena-by-version/`](../results/2026-12-08-arena-by-version/README.md)).
- Three of its losses pointed at specific holes:
  - **`9ltddqm7`-style opening loss:** a hidden queen checks the king through a book move that was checked on only 32 boards (ADR 0055).
  - **`fm9b4pkb`:** the 200k belief cap dropped the true board.
  - **`pv4hte4u`:** played without Stockfish. The bot gave away its queen on move 3 (ADR 0057).
- A learned opponent model (ADR 0058, branch `claude/project-thread-03xwzp`) is in progress but not ready. AJ chose to upload the fixed bot now rather than wait.

## Decision

- Upload `msf_cd_bc` (commit `be29bb7`). It became arena **v12**.
- Changes vs v11 `msf_cd`:
  1. Book moves must keep the king safe on up to 2000 belief boards, not 32 (ADR 0055).
  2. Belief cap of 1M boards instead of 200k.
  3. No-engine fixes: Stockfish restart and a capture-aware fallback score (ADR 0057).
- Everything else is the same as `msf_cd`: the same Stockfish 19 Linux binary (sha256 `0f83d24c…`) and the same Rust belief module. Only `run.sh`, `bot/agents/__init__.py` and `bot/agents/misty_sf_agent.py` differ from the v11 zip (**verified**, byte comparison of all 97 files).
- The zip was built from a `git archive` with LF line endings, so it matches the v11 build byte for byte apart from those three files. `C:\Users\AJSac\Desktop\fog-of-war-chess-bot\.claude\worktrees\overnight-wave1\dist\msf_cd_bc.zip`, 82,184,837 bytes.

## Alternatives considered

- **Keep v11 until the opponent model lands:** leaves the three known holes open for the rest of the day.
- **`msf_cd_book` or `msf_cd_cap1m` alone:** each was only slightly above 0.5 in wave 1. The combination was tested directly in wave 2.

## Evidence

- **verified (Azure wave 2, commit `be29bb71f2`):**
  - vs `msf_cd`: 35-0-25 = 0.583 [0.457, 0.699], White 0.867 / Black 0.300.
  - vs `msf_clock`: 11-0-9 = 0.550 [0.342, 0.742].
  - vs `misty_sf`: 8-0-12 = 0.400 [0.219, 0.613] (20 games, not significant).
  - 0 errors. Think time 2.4–2.6 s mean, 5.5 s max.
  - Not significant against any opponent. The upload is a bet on fixes that target known arena losses.
- **verified (package check):** `run.sh` runs `--agent msf_cd_bc`. In the `fow-run` Docker Linux image (Python 3.14.10, 2 CPUs, 4 GB) it won both games against baseline at 2.8 / 4.0 s per move, so Stockfish was running.
- **Arena result:** in progress.

## Consequences

- v12 replaces v11 on the arena. Compare v12's record with v11's 30-0-12.
- Watch for slow moves from the 1M cap, which uses more memory and time than 200k.
- Watch for any game with sub-second moves, which would mean Stockfish is missing again.
- The next candidate is the learned opponent model (ADR 0058).
