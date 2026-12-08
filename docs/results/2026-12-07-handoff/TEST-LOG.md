# Project test log

A running list of every test we have run, newest first, in plain language. Kept by the thread "Build replay quizzes and faster tests"; other threads are welcome to add rows.

**How to read a score.** A score is our points per game: a win is 1, a draw is ½, a loss is 0. So 0.50 means even, 0.60 means we take 60% of the points. The range in brackets is the 95% confidence interval: if it doesn't include 0.50, the difference is real and not luck. "Paired Δ" compares two bots against the same opponent with the same random seeds, which removes most of the luck; a range that doesn't include 0 is a real difference.

**Names.** v1 = `particle_ev100` (first arena upload). β 10 = `particle_ev100_prior10` (arena v4). Misty = JJ's `misty` (arena v3). Rerank = `hybrid_rerank` (Misty search + our safety filter + top-3 rerank). **Baseline since Dec 7, 2:10 PM ET: `hybrid_rerank_refill`** (rerank + refilling Misty's boards from β 10's particles). hunter and capture are simple local sparring bots.

Last updated: Dec 7, 2026, ~5:45 PM ET (consolidation pass: arena rows, rebuild study, deeper search, v6 quiz). Overview: [SUMMARY.md](SUMMARY.md); folder map: [INDEX.md](INDEX.md).

## Dec 7 (night): opening book

| What was compared | Games | Score [range] | Finding | Where |
|---|---:|---|---|---|
| Tighter rebuilds (reach limits + joint move budget, replay from 2/4 plies back, learned opponent moves), replayed on 150 NeuMan arena games | no games | after a rebuild, hidden pieces right: v7 57%, + budget 56%, + feature model 57%, learned table alone 54%; replay from 2/4 back slower, no better | No clear gain; parked, no quiz or SPRT. Budget is sound (0 misses in 10,458 positions) | `history-rebuild/README.md` |
| `hybrid_all` vs scripted HYPOTHERMIA (replays their arena moves, then plays hybrid_all) | 4 | White 2/2 won; Black 0/2 (lost in 12 and 7 plies) | v7 still falls for the Bc4+Qf3 / f7 attack; opens with b1a3 / knight shuffles because the calm-king filter drops d/e-pawn pushes | `opening-book/validation/` |
| `hybrid_all_book` (first, strict-order version) vs same | 1 | White won (102 plies) | Played d4 Bf4 e3, then left the book; led to the flexible-order fix. Fixed version not yet run; no SPRT yet | `opening-book/README.md` |

## Dec 7 (afternoon and evening)

| What was compared | Games | Score [range] | Finding | Where |
|---|---:|---|---|---|
| `fix_all_refill` (all arena-loss fixes + refill) vs `hybrid_rerank_refill` | 50 | 0.570 [0.433, 0.697] (28 W, 1 D, 21 L) | Leans better, not proven; thinks 2.6 s/move (max 4.6 s) vs ~1.9 s. 0 errors | `hybrid-design/refill-runs/` |
| `hrr_rewind` (rewind up to 10 snapshots, 1 s cap) vs `hybrid_rerank_refill` | 50 | 0.560 [0.423, 0.688] (28 W, 0 D, 22 L) | Leans better, not proven; 1.9 s/move (max 2.5 s). 0 errors | `hybrid-design/refill-runs/` |
| Replay quiz on Misty's 39 arena losses: control, baseline and 5 variants | 39 losses each, no games | baseline avoids 20/39 losing moves (Misty itself 4/39); best variant `fix_all_refill` 25/39 | Fast check (about 6 minutes, no games). See the quiz section below | `replay-quiz/` |
| `hybrid_rerank_refill_rp` (learned rebuild) vs `hybrid_rerank_refill` | 100 | 0.500 [0.404, 0.596] (49 W, 2 D, 49 L) | Even: better guesses after a collapse didn't change local results (collapses are rare locally). No slowdown, 0 errors | `rebuild-prior/README.md` |
| Learned rebuild (`rebuild-prior`), offline on held-out arena positions | 4,036 positions, 150 arena games | hidden pieces right after a rebuild 35% → 54%; true board held 1% → 13% | Big belief gain | `rebuild-prior/README.md` |
| Early-stopping rules (simulation only) | 2,000 simulated matches per row | see `replay-quiz/EARLY-STOPPING.md` | SPRT (0.50 vs 0.60) stops an even match after ~46 pairs instead of 100 and a clear one after 16–25, with ~6% false "better" | `replay-quiz/EARLY-STOPPING.md` |
| `hrr_extra_safe` (extra caution for 8 moves after a rebuild + queen/rook capture guard) vs `hybrid_rerank_refill` | 50 | 0.60 [0.46, 0.72] | Promising, not proven | `extra-caution/README.md` |
| `fix_all_refill` (all arena-loss fixes + refill) vs Misty | 50 | 0.740 [0.604, 0.841] | Clearly beats Misty, but so does the plain refill baseline; not yet tested against the baseline | `hybrid-design/refill-runs/` |
| `hybrid_rerank_refill` vs β 10 | 200 | **0.787 [0.726, 0.839]** (156 W, 3 D, 41 L) | The refill is a big step up over β 10 | `hybrid-design/refill-runs/` |
| `hybrid_rerank_refill` vs β 10 (quick run) | 50 | 0.810 [0.681, 0.895] | Same answer as the 200-game run | `hybrid-design/refill-runs/` |
| `hybrid_rerank_refill` vs Misty | 92 (stopped early) | 0.77 | The refill also beats Misty clearly. AJ made it the baseline for everything after | `hybrid-design/refill-runs/` |
| `fix_all` (fixes 2–6, **no** refill) vs Misty | 50 | 0.570 [0.433, 0.697] | Not a clear gain; more threefold draws | `misty-fixes/` |
| `fix_all` (no refill) vs β 10 | 50 | 0.450 [0.321, 0.587] | Not a clear gain | `misty-fixes/` |
| `fix_heavy` vs Misty | 71 (stopped) | 0.62 (not balanced) | Stopped when AJ asked for `fix_all` first | `misty-fixes/` |
| Rewind tracker vs today's tracker, replayed on 150 arena games (no games played) | 150 replays | true board kept 28.0% vs 26.2% of moves; after a rebuild ~36% vs 35% accuracy | Rewinding up to 10 snapshots helps beliefs only a little; rebuilt boards are the weak spot (only 1–2% hold the true board) | `hybrid-design/rewind-replay/summary.txt` |
| Bigger step-back (32 boards) vs 8 when the particles collapse, replayed on arena games | replays | no gain | Doesn't help | `hybrid-design/rebuild-replay/` |
| Board-list coverage replays (Misty's list cap 256/1000/2000, random vs coverage) | replays | see files | Why Misty's list empties: the 256-board cap drops the true board at random | `hybrid-design/belief-replay/` |
| `hrr_history` (history-weighted rebuild, p = 0.02) vs `hybrid_rerank_refill` | 50 | 0.500 [0.36, 0.64] (25 W, 0 D, 25 L) | No measurable gain in games, despite much better beliefs | `rebuild-study/README.md` |
| History rebuild vs today's rebuild, replayed on 150 arena games (no games played) | 150 replays | after a rebuild: hidden pieces right 35% → 54%, true board kept 1.0% → 11%; collapses 426 → 361 | Big belief gain, ~0.1 s per rebuild | `rebuild-study/` |
| Exponential rewind (1, 2, 4, 8, 16 plies back), replayed | 150 replays | rescued 10 of 418 collapses (172 with extra boards, but those boards were worse than the history rebuild's) | Doesn't pay: saved sets are tiny | `rebuild-study/` |
| Top-up of thin particle sets + history + learned table, replayed | 150 replays | collapses 426 → 200; our moves with under 8 boards 27% → 3%; after a rebuild 58% right, 15% true board kept; update 177 ms mean, 3.9 s max | Big belief gain; clock-aware budget added after this (patch 0007). In v7 | `rebuild-study/` |

## Dec 7 (overnight and morning)

| What was compared | Games | Score [range] | Finding | Where |
|---|---:|---|---|---|
| Rerank vs Misty (seeds 0–1) | 400 | **0.560 [0.511, 0.608]** | The only overnight hybrid with a real edge over Misty | `hybrid-design/RESULTS.md` |
| Soft pre-filter vs Misty (seeds 0–1) | 400 | 0.519 [0.470, 0.567] | No real difference | `hybrid-design/RESULTS.md` |
| Safety filter only vs Misty (seeds 0–1) | 400 | 0.501 [0.452, 0.550] | Does nothing: on the losing move it almost always had no fully safe move to offer | `hybrid-design/RESULTS.md` |
| Pre-filter vs rerank | 200 | 0.517 [0.449, 0.586] | No difference | `hybrid-design/runs/` |
| Pre-filter / rerank vs hunter | 200 each | 0.557 / 0.512 | Not better than Misty alone (0.59) | `hybrid-design/runs/` |
| Pre-filter / rerank vs β 10 | 200 each | 0.463 / 0.470 | Not better than Misty alone | `hybrid-design/runs/` |
| Misty vs β 10 head to head (seeds 0–2) | 600 | 0.528 [0.491, 0.565] | Even | `misty-test/` |
| Misty vs v1 / β 10 vs v1 (seeds 0–2) | 600 each | 0.691 [0.653, 0.727] / 0.669 [0.631, 0.706] | Both beat v1 by about the same amount | `gauntlet/v1/` |
| Misty vs hunter / β 10 vs hunter | 600 each | 0.593 / 0.616 (±0.04) | Same strength | `gauntlet/hunter/` |
| Misty vs capture / β 10 vs capture | 600 each | 0.702 [0.664, 0.737] / 0.672 [0.634, 0.709] | Same strength | `gauntlet/capture/` |
| Same gauntlets, split by whether Misty's board list emptied | 1,800 | Misty 0.95 when it never went blind, 0.47 when it did | Going blind is Misty's main weakness | `misty-vs-particle-analysis/` |
| β 10 with 128 particles vs β 10 (seeds 3–5) | 1,200 | 0.503 [0.475, 0.531]; vs hunter paired Δ −0.012 [−0.031, +0.008] | No gain, twice the think time. Shelved by AJ | `step4b-b10-n128/` |
| β 10 + 128 particles + 16 danger scouts vs β 10 (seeds 3–5) | 1,200 | 0.523 [0.495, 0.551]; vs hunter paired Δ +0.009 [−0.016, +0.033] | Not a real gain, twice the think time. Shelved by AJ | `step4b-b10-n128-scouts/` |
| β 10 vs v1 on fresh seeds 3–5 (gate confirmation) | 1,200 | **0.688 [0.661, 0.713]** | Confirms β 10's gain | `step4b-partB/2026-12-07-beta10-sweep/` |
| β 10 vs v1 / hunter / capture (seeds 0–2) | 1,200 each | **0.655 [0.628, 0.682]** / 0.607 / 0.657; paired Δ vs v1 +0.156 (hunter), +0.140 (capture) | β 10 is much better than v1. Picked for upload | `step4b-partB/2026-12-07-beta10-sweep/` |
| β 30 vs v1 / hunter / capture | 1,200 each | 0.639 [0.611, 0.665] / 0.594 / 0.652; paired Δ +0.144 / +0.135 | As good as β 10, not better | `step4b-beta30/` |

## Dec 6

| What was compared | Games | Score [range] | Finding | Where |
|---|---:|---|---|---|
| β 3 vs v1 / hunter / capture | 1,200 each | 0.654 [0.627, 0.681] / 0.612 / 0.643; paired Δ vs v1 +0.162 / +0.126 | The move prior helps a lot at every β tried | `step4b-partB/2026-12-06-beta3-sweep/` |
| Danger scouts and 128 particles, replayed on all 712 arena games (no games played) | 17,955 decisions | true attacker missing from every particle 227 → 111; own picks that lose 583 → 473 only with λ 300 | Scouts make beliefs see the danger, but picks only change with a bigger risk penalty | `scouts/scout-results.md` |
| Misty variants (JJ): fixed / core / misty vs v1 | 12 each | 0.79 / 0.71 / 0.38 | Tiny samples | repo `docs/results/2026-12-06-misty/` |
| Misty tuning (JJ): combined vs fixed control vs v1 / hunter | 32 each | 0.81 vs 0.44 / 0.75 vs 0.61; direct re-check 0.48 | Combined looked better but a direct check was even | repo `docs/results/2026-12-06-misty-tuning/` |
| Misty hidden-attacker filters (JJ), on frozen arena decisions | 336 + 298 decisions | conservative filter avoided 4 of 9 target losses, introduced 0 | Small, careful gain | repo `docs/results/2026-12-06-misty-defense/` |
| Misty vs baseline / v1 (JJ) | 24 each | 0.85 / 0.56 | Small samples | repo `docs/results/2026-12-06-arena-field/` |

## Arena (real rated games)

| Version | Record | Finding | Where |
|---|---|---|---|
| v1 (`particle_ev100`), first 30 | 0-0-30 | Every loss was our own move leaving the king capturable; risk underestimated ~6× on the arena | repo `docs/results/2026-11-29-arena-first-30/` |
| v3 (Misty), 54 games to Dec 7 1 PM ET | 13-2-39, Elo ~1036 | 13-0-7 vs teams under 1250, 0-2-32 vs the rest. 34 of 39 losses came after Misty's board list emptied | `arena-loss-analysis/README.md` |
| v4 (β 10), uploaded Dec 7 ~1:16 PM ET | no rated games | Passed its test games; replaced by v5 before the arena scheduled it | `upload-beta10/` |
| v5 (β 10 + diagnostics) | no rated games | Replaced by v6 before the arena scheduled it | `upload-beta10/` |
| v6 (`hybrid_rerank_refill_diag`), live Dec 7 ~2:15 PM ET | 2-0-6, Elo 1037, rank 61 of 65 | Beat only Czechmate (896); lost 0-2 each to Tiger (1520), Apricot Squad (1434), bigbacknobigbrain (1402). All 8 ended by king capture, 160+ s left on the clock. Queen lost in 3 games right after a rebuild; king walks on one wrong board (risk rated 0%) | `v6-arena-analysis/README.md` |
| v7 (`hybrid_all_diag`), uploaded Dec 7 ~5:20 PM ET | not yet played | | `upload-combined/` |

## Earlier steps (Oct–Dec 5, from `docs/log.md` and `docs/results/` in the repo)

| What was compared | Games | Score [range] | Finding |
|---|---:|---|---|
| v2 feature opponent model vs v1 (gate) | 1,200 | 0.504 [0.475, 0.532] | A better model of the opponent didn't win more. Not uploaded (ADR 0023) |
| v1 vs hunter / v2 vs hunter | 1,200 each | 0.467 / 0.483 | Even a very simple bot beat v1 |
| Particle agents vs safety_v2 (Step 3 gate), λ 30/100/300/1000 | 1,200 each | best λ 100: 0.617 [0.589, 0.644] | Particles beat the step-2 bot; λ 100 chosen (ADR 0019) |
| `particle_ev100` ablations (capture model, n 32/128/256) | 1,200 each | n 256 +0.030, capture +0.022 (failed its re-check, 0.484) | Kept n 64, uniform model |
| `particle_ev100` vs baseline / random | 1,200 each | 0.762 / 0.998 | |
| Possibility tracker `tracked_v2` vs safety_v2 (Step 2 gate) | 1,200 | 0.512 [0.484, 0.541] | Failed the gate |
| safety_v2 vs baseline | 1,200 | 0.675 [0.648, 0.701] | Shipped Step 1 result |
| safety vs baseline (Step 1 gate) | 400 | 0.474 [0.425, 0.523] | Failed; led to safety_v2 |

## Replay quizzes (no games played)

Tool: `replay-quiz/replay_quiz.py` (also `harness/replay_quiz.py` in the patch). It feeds a bot the exact observations from our real arena losses and asks what it would play on our last 5 moves. See `replay-quiz/README.md`.

| Date | Bot | Losing moves avoided | Bad earlier moves fixed | Earlier moves made worse | Losses with an escape |
|---|---|---|---|---|---|
| Dec 7 | `misty` (control) | 4/39 (repeats its own losing move 33/39) | 6/36 | 0 | 7/39 |
| Dec 7 | **`hybrid_rerank_refill` (baseline)**, seeds 0 / 1 | **20 / 21 of 39** | 16 / 16 of 36 | 12 / 10 | 25 / 26 of 39 |
| Dec 7 | `hrr_cautious` | 19/39 | 19/36 | 13 | 26/39 |
| Dec 7 | `hrr_extra_safe` | 21/39 | 17/36 | 7 | 28/39 |
| Dec 7 | `hybrid_rerank_refill_rp` (learned rebuild) | 21/39 | 18/36 | 6 | 27/39 |
| Dec 7 | `hrr_rewind` | 24/39 | 18/36 | 7 | 29/39 |
| Dec 7 | `fix_all_refill` | **25/39** | **20/36** | 6 | **31/39** |

Reading: the baseline would have avoided about half of Misty's arena losing moves (hidden checks are the hard case: 9 of 23). Every variant is at least as good; `fix_all_refill` and `hrr_rewind` look best, but with 39 losses a gap of about 4 is within luck. Next step is a match against the baseline with early stopping.

## Dec 7 evening: combined bot `hybrid_all` (no rewind)
`hybrid_all` = hybrid_rerank_refill + 5 fixes + extra caution + learned rebuild + top-up with clock-aware budget. Code: /mnt/project-files/hybrid-design/combined/v2/.

| Date | Test | Result |
|---|---|---|
| Dec 7 | Replay quiz, 39 Misty losses (`hybrid_all`) | **26/39** losing moves avoided (baseline 20-21), bad earlier moves fixed 19/36, made worse 3, think 2.4 s mean / 4.55 s max |
| Dec 7 | Replay quiz, Tiger v6 losses tvwwy1ll + 129vpdm5, every move (data: replay-quiz/data/v6-tiger-losses.txt) | hybrid_all and baseline both 1/2. Both avoid the g4 queen grab (d1g4) and the 129vpdm5 king walk (d8d7). Neither avoids d8e7 (queen into the known Bg5) or tvwwy1ll's final king move f1e1 |
| Dec 7 | SPRT `hybrid_all` vs `hybrid_rerank_refill`, seed 0, `--stop sprt --min-pairs 10 --pairs 100`, 4 workers | **0.711 [0.552, 0.830]**, W/D/L 26/2/10, stopped at 19 pairs (accepts H1), 0 errors, think 2.6 s mean / 4.55 s max. Raw: hybrid-design/combined/sprt/ |
| Dec 7 | check_package (py3.13) on neuman-combined-diag.zip (sha256 2b8ab64a…) | pass, both colors vs baseline |
| Dec 7 | Replay quiz on v6's 6 arena losses (last 30 of our moves, seed 0): v6 / `hybrid_all` / `hybrid_all_deep` | final losing move avoided 1/6 / 3/6 / 2/6; earlier 3+ point blunders fixed 3/17 / 6/17 / 8/17; moves made worse 5 / 6 / 7; losses with a better path 3/6 / 5/6 / 4/6. Small sample: v6 itself repeats its arena move only 3 of 6 times. Raw: v6-arena-analysis/quiz/ |

## Dec 7 evening: deeper search (`hybrid_deep`, `hybrid_all_deep`, ADR 0032)
| Date | Test | Result |
|---|---|---|
| Dec 7 | Speed benchmark on 129 recorded search inputs (`deeper-search/cap.pkl`) | ~7k positions/s (Misty) → ~78k one core, ~100k two cores; depth 4–6 for the top candidates vs mostly 1–2; exchange prune drops 12% of candidates, never the best. Raw: deeper-search/raw/ |
| Dec 7 | Smoke games | `hybrid_deep` 2-0 and `hybrid_all_deep` 2-0 vs `hybrid_rerank_refill`; think 3.8 s / 2.6 s mean, 4.8 s / 3.0 s max; referee protocol clean. No strength claim |
| Dec 7 | Partial SPRT, stopped at 4 games when v7 went live | `hybrid_all_deep` vs v6: 1 W 1 L; vs v7 (`hybrid_all`): 1 W 1 D. 0 errors. Far too few to conclude. Raw and restart commands: deeper-search/partial-sprt-dec7/ |
| Dec 7 ~6 PM | Partial SPRT (stopped for usage limits), seed 0, 180+2 | `hybrid_all_deep` vs `hybrid_all`: 0.625 after 8 games; vs v6 `hybrid_rerank_refill`: 0.812 after 16 games (LLR +3.14). 0 game errors. Too few to conclude vs combined. Raw: deeper-search/combined-test/ |
| Dec 7 ~6 PM | Replay quiz, 39 Misty losses (`hybrid_all_deep`, seed 0) | 27/39 losing moves avoided (hybrid_all 26), earlier blunders fixed 22/36 (19), made worse 4 (3), escape 33/39; think 2.38 s mean / 5.15 s max; 0 errors |

## Dec 7 ~6:10 PM ET: hidden-danger check + king lookahead (hybrid_all_deep_hd), partial
- Code: /mnt/project-files/hidden-danger/ (bundle, branch `hidden-danger` on 8f4fa91). Agents hybrid_all_deep_hd (v8 candidate), hybrid_all_hd.
- Flags 4/5 lost pieces in the deep games and the f3/g4 pawn pushes in HYPOTHERMIA game 1 (verified offline).
- Local SPRT runs stopped early for usage: vs v7 2W-1L, vs hybrid_all_deep 2W-2L; 0 errors; min clock 97 s. Changes ~45% of moves (maybe too strong). Azure match to decide.
