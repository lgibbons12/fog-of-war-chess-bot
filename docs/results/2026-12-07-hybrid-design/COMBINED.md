# hybrid_all: everything combined (Dec 7 evening), code only, NOT tested yet

Agent `hybrid_all` (and `hybrid_all_diag` = same + stderr diagnostics) on top of `hybrid_rerank_refill`:
refill + top-3 rerank + safety filter; all arena-loss fixes (heavy-capture guard, lowest-risk pick, calm king/shield, ~2.5 s clock with 16 search boards / 800 expansions, random ties); rewind up to 10 snapshots (1 s cap); extra caution for 8 moves after a rebuild or with <8 boards (λ 300, fewest attackers, heavy guard 10%); learned rebuild table (`bot/data/rebuild_prior.json`).
Also includes the replay quiz (`harness/replay_quiz.py`) and SPRT early stopping (`harness.cli ... --stop sprt`).

Apply: base = local merge of c9a66b8 + PR 3 c592600 (commit "local merge pr3", see ../code/README.md), then `git am` the patches here in order, or fetch `combo-all.bundle` (branch `combo-all`).
Checks done (verified): 44 tests pass (misty agent/search/belief, determinism, leakage, sequential/quiz, particles); all agents construct.
Not done (on hold per AJ): smoke games, clock check, replay quiz (39 Misty losses + Tiger games tvwwy1ll, 129vpdm5), SPRT match vs hybrid_rerank_refill, packaging.
