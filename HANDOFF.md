# Handoff (Dec 7, 2026 night)

## Branches
- `hybrid-refill-dec7` (8f4fa91): **v7, live on the arena** (`hybrid_all` / `hybrid_all_diag`), plus the deep search (`hybrid_all_deep`).
- `hidden-danger` (b90f0f7): hidden-danger penalty and king lookahead: `hybrid_all_hd`, `hybrid_all_deep_hd`.
- `opening-book-dec7` (f5e2e91, same as `v8-opening-book`): opening book: `hybrid_all_book`, `hybrid_all_deep_book`.
- `history-rebuild-dec7` (49ff7bd): reach limits and joint move budget for particle rebuilds (no belief gain offline).
- `v8-candidates` (this branch): hidden-danger + opening book merged on 8f4fa91, plus new agents
  `hybrid_all_deep_hd_book` (deep + checks + book), `hybrid_all_deep_hd_half` (checks at half strength:
  hidden_danger 0.35, king_look 300) and `hybrid_all_deep_hd_half_book`. All construct; opening-book tests pass. Full suite NOT run.
- `claude/project-thread-patp32`: the Azure script alone.

## Azure matches (scripts/azure_match.py)
Fans a harness match out to Azure Container Instances (15 machines x 2 vCPU on Azure for Students), pools results with the
harness scoring, deletes everything at the end. Needs `az login`; no keys in files. `--cleanup` deletes leftovers.
Fixed pair counts (no SPRT across shards). Dry run verified; Python 3.14.8.

    python scripts/azure_match.py hybrid_all_deep_book hybrid_all --pairs 30 --shards 15 --ref origin/v8-candidates

Queued vs `hybrid_all` (v7): `hybrid_all_deep_book`, `hybrid_all_deep_hd_book`, `hybrid_all_deep_hd_half`, `hybrid_all_deep`.
Results land in `replays/azure/<time>-A-vs-B/report.txt` on AJ's laptop.

## Next steps
1. Pick v8 from the Azure table.  2. Tune check strength.  3. Opening-book match.  4. Package and upload via the Submit page.
See docs/results/2026-12-07-handoff/ for SUMMARY, INDEX and TEST-LOG.
