# Project files index (Dec 7, 2026)

Start with [SUMMARY.md](SUMMARY.md) (the whole story) and [TEST-LOG.md](TEST-LOG.md) (every test). Nothing has been deleted. **Archived** means the work is finished or superseded: keep it for the report, but don't run more tests on it.

## Top level

| Path | What it is | State |
|---|---|---|
| `SUMMARY.md` | Plain-language overview: lineage, key results, shelved ideas, weaknesses, next steps | **current** |
| `TEST-LOG.md` | Every test, newest first, with scores and ranges | **current**: add a row for every run |
| `INDEX.md` | This file | current |
| `arena-replays.zip` | 10,105 public arena games + 712 NeuMan games (Step 4 data; not in git) | **current data**: needed for replay studies and the learned tables |
| `consolidate/` | Bundle and patches to bring the repo up to date, plus the one command for the laptop | **current** |

## Current work (v7 and what comes next)

| Folder | What it is | State |
|---|---|---|
| `upload-combined/` | v7 arena zip `neuman-combined-diag.zip` (`hybrid_all_diag`, sha256 2b8ab64a…) | **current arena bot** |
| `hybrid-design/combined/v2/` | v7 code as patches 0001–0013 + `combo-deep.bundle` (0013 = deeper search) | current source of v7; now also in `consolidate/` |
| `deeper-search/` | Deeper two-core search (`hybrid_deep`, `hybrid_all_deep`, ADR 0032), benchmarks, `partial-sprt-dec7/` (stopped at 4 games) | **current**: the next candidate |
| `replay-quiz/` | Replay quiz tool, SPRT early stopping (`EARLY-STOPPING.md`), quiz runs | **current tooling** |
| `v6-arena-analysis/` | v6's 8 arena games: true-board review and quiz on its 6 losses | current (latest arena evidence) |
| `arena-loss-analysis/` | Every v3 (Misty) arena loss, and the 39-loss quiz data (`data/v3-games-part*.txt`) | current data for the quiz |
| `upload-hybrid/` | v6 zip, diagnostics module, `laptop/fetch_private_logs.py` and `parse_diag.py` | v6 zip archived; the log scripts are current |
| `course-rules/` | Arena and course rules, Dec 7 status summary | reference |
| `arena-monitor/` | Arena standings and game log for v3 (Dec 7 overnight) | archived |

## Parts that went into v7 (archived: results are final, the code is in v7)

| Folder | What it is | Result |
|---|---|---|
| `hybrid-design/` | Hybrid plan (`README.md`), overnight hybrids and the refill (`RESULTS.md`), raw runs, belief/rebuild/rewind replay studies, patches 0001–0004 (`code/`), first combined attempt (`combined/` top level, with rewind) | refill 0.787 vs β 10; rerank 0.560 vs Misty |
| `misty-fixes/` | Arena-loss fixes 2–6 as switches, tested without the refill | 0.570 vs Misty, 0.450 vs β 10 |
| `extra-caution/` | `hrr_extra_safe` | 0.600 vs v6 (50 games) |
| `rebuild-prior/` | Learned rebuild table from arena games | beliefs much better; 0.500 in games |
| `rebuild-study/` | History rebuild, exponential rewind, top-up with clock budget | history 0.500 in games; top-up halves collapses |

## Earlier lines (archived: superseded by the hybrid)

| Folder | What it is | Result |
|---|---|---|
| `step4b-partB/` | β 3 and β 10 sweeps, Part B patch and bundle, the unbuilt top-K reply-check spec | β 10 chosen (0.655 vs v1) |
| `step4b-beta30/` | β 30 sweep | 0.639 vs v1, not better than β 10 |
| `upload-beta10/` | v4 and v5 zips, β 10 diagnostics | v4/v5 never played rated games |
| `misty-test/` | Misty vs β 10, seeds 0–2, and setup notes for merging PR 3 | 0.528 (even) |
| `gauntlet/` | Misty and β 10 vs v1, hunter and capture | same strength |
| `misty-vs-particle-analysis/` | Why Misty and β 10 lose (arena + local stats, scripts) | Misty goes blind; β 10 leaks material |
| `step4b-b10-n128/` | β 10 with 128 particles, ADR draft (now ADR 0033) | shelved: 0.503 |
| `step4b-b10-n128-scouts/` | β 10 + 128 particles + 16 scouts | shelved: 0.523 |
| `scouts/` | Danger-scout patches, bundle, replay results (ADR now 0035) | shelved |

## Other

| Path | What it is |
|---|---|
| `uploads/hearth/` | Files AJ uploaded to the chat (raw, named by id) |
