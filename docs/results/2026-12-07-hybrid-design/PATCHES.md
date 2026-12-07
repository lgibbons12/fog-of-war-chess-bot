# Hybrid Misty code (experimental, not pushed)

Base: a local merge of branch `claude/project-thread-vz7sca` (c9a66b8, β 10) with PR 3 head c592600 (Misty). Only `docs/log.md` and `docs/adr/README.md` conflict; keep ours for both (see `/mnt/project-files/misty-test/SETUP.md`).

Apply in order with `git am`:
1. `0001-Experimental-hybrid-Misty-variants-guard-prefilter-r.patch`: hooks in `MistyAgent`, `root_scores` in the search, `bot/agents/hybrid_misty_agent.py`, and the agents `hybrid_guard`, `hybrid_prefilter` and `hybrid_rerank`.
2. `0002-Experimental-refill-Misty-s-board-list-from-particle.patch`: the β 10 board refill, and the agent **`hybrid_rerank_refill`** (the arena candidate).
3. Optional: `0003-Merge-fix_all-...patch` adds `fix_all_refill`. It needs `/mnt/project-files/misty-fixes/code/0001-*.patch` content and already includes it as a merge, so apply it **instead of** the misty-fixes patch, on top of 0001 + 0002.

Arena candidate: `hybrid_rerank_refill`. Package with `scripts/package.sh hybrid_rerank_refill`. Everything is standard library + chess under `bot/`.
stderr diagnostics: `particle tracker depleted at ply N` (normal recovery), `hybrid: <component> off at ply N` (a component crashed and was switched off; Misty plays on), `hybrid: particles off ... time_guard` (below 20 s on the clock).
Local timing: think about 1 s/move on average, max 2.0 s (4-core cloud box, harness).

Scripts: `check_hybrid.py` (invariant checks during games), `belief_replay.py` + `br_summary.py` (board-list coverage), `rebuild_replay.py` (β 10 step-back vs rebuild), `lastmove.py` (guard state at losing moves).
