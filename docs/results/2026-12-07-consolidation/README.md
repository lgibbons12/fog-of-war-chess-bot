# 2026-12-07 consolidation: summary of the bot line through arena v7

No new runs. This folder holds [SUMMARY.md](SUMMARY.md), a plain-language overview written for the Dec 13 report: the bot lineage (v1 particle bot → β 10 → Misty v3 → v4/v5 β 10 → v6 `hybrid_rerank_refill` → v7 `hybrid_all`), every key result with its range, what was shelved and why, open weaknesses, and next steps.

- Sources: `docs/TEST-LOG.md` (every test) and the project-files folders named in the summary (raw outputs that are too large or contain replays stay outside git).
- Labels: every number in the summary was **verified** in a saved run by the thread that produced it; this pass only collected them. Interpretations marked "assumed" in the source write-ups are kept as such.
- Machine for the cited runs: 4-core cloud containers, Python 3.13, 180+2 clock, unless the source says otherwise.
- Related ADRs: 0028–0036 (0036 records the hybrid line and the v7 upload).
- Paths in SUMMARY.md without `docs/` are project-files folders, not repo paths.
