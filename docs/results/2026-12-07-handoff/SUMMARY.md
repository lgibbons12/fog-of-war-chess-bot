# Fog of War Chess bot: where we are (Dec 7, 2026, evening)

One plain-language overview of the NeuMan bot for the Dec 13 report. Team: AJ Sachwitz, Liam Gibbons, JJ Detweiler (MIT 6.7980). Every number below comes from a saved run; the folder is given so the report can cite it. Folders are in the project files unless they start with `docs/`, which means the repo.

**How to read a score.** Points per game: win 1, draw ½, loss 0. 0.50 is even. The range in brackets is the 95% confidence interval; if it doesn't include 0.50, the difference is real. "Paired Δ" compares two bots against the same opponent on the same seeds.

## 1. The short story

1. **v1 (particle bot) went 0–30 on the arena.** Every loss was our own move leaving the king capturable to a piece we couldn't see. The bot underestimated that risk about 6×.
2. **β 10 added a learned "what do strong players play" prior** to our own move choice. Locally it was much better than v1 (0.655, and 0.688 on fresh seeds), but it still gave away pieces to hidden defenders.
3. **JJ's Misty (arena v3)** searched several moves deep over a list of possible boards. It was even with β 10 locally, but on the arena its board list ran empty by about ply 25, and then it played "blind". 34 of its 39 arena losses came after that.
4. **The hybrid** keeps Misty's search, adds our worst-case king check, reranks Misty's top 3 moves by particle risk, and **refills Misty's board list from β 10's particles** so it never goes blind. That refill was the big step: 0.787 against β 10 over 200 games. It became the baseline and arena v6.
5. **The combined bot `hybrid_all` (arena v7, uploaded Dec 7 evening)** stacks every fix that leaned positive on top of v6. It beat v6 0.711 [0.552, 0.830] in an early-stopped match and avoids more of our real arena losing moves (26 of 39 vs 20–21).

The design principle held throughout: **worst-case reasoning decides king safety; probabilities rank the safe moves.** The lesson of the last two days is that **beliefs that stay full** (refill, top-up) matter more than any single clever filter.

## 2. Bot lineage

| Arena version | Agent | What it is | Arena result | Local headline |
|---|---|---|---|---|
| v1 | `particle_ev100` | 64 weighted guessed boards (particles) + worst-case king check, λ 100 (ADR 0019) | 0–0–30 in the first 30 games | 0.762 vs baseline, 0.998 vs random |
| v2 | feature opponent model | better model of the opponent's moves | never played rated games; not shipped (ADR 0023) | 0.504 vs v1 (no gain) |
| v3 | `misty` (JJ, PR 3) | Misty search over an exact board list, capped at 256 boards | 13–2–39 (54 games), Elo ~1036; 13–0–7 vs teams under 1250, 0–2–32 vs the rest | 0.528 vs β 10 (even) |
| v4 | `particle_ev100_prior10` (β 10) | v1 + the move prior | passed its test games, **no rated games** before it was replaced | 0.655 [0.628, 0.682] vs v1 |
| v5 | `particle_ev100_prior10_diag` | β 10 + per-move stderr diagnostics | **no rated games** before it was replaced | plays identically to β 10 (24 games, same moves) |
| v6 | `hybrid_rerank_refill_diag` | Misty + safety filter + top-3 rerank + particle refill | 2–0–6 (beat only Czechmate), Elo 1037, rank 61 of 65 | 0.787 [0.726, 0.839] vs β 10 (200 games), ~0.77 vs Misty (92) |
| **v7** | **`hybrid_all_diag`** | v6 + all fixes + extra caution + learned rebuild + top-up (below) | **uploaded Dec 7 ~5:20 PM ET; no games yet** | 0.711 [0.552, 0.830] vs v6 (SPRT, 38 games) |

**What `hybrid_all` contains** (each switch is in `bot/agents/hybrid_misty_agent.py`):
- **Refill:** when Misty's list drops under 8 boards, it is topped up from the particles.
- **Top-3 rerank:** Misty's best 3 are re-ordered by particle risk of losing the king.
- **Heavy-capture guard:** don't take a cheaper piece with the queen or rook if the boards say the square is guarded.
- **Lowest-risk pick:** when no move is fully safe, keep only the moves with the lowest chance of losing the king.
- **Calm king:** no aimless king moves or unshielding when the king isn't threatened.
- **Spend the clock:** about 2.5 s a move (Misty used ~1 s; top teams ~4 s), with 16 search boards.
- **Random ties:** stops the alphabetical shuffles that caused repetition draws.
- **Extra caution after a rebuild:** for 8 moves, or whenever there are under 8 boards, the king-risk weight goes to 300 and queen/rook captures are blocked at 10% guarded.
- **Learned rebuild:** when the particles must be rebuilt, hidden pieces are placed by a table learned from ~7,900 public arena games instead of uniformly.
- **Top-up:** whenever fewer than 32 particles remain, add fresh history-weighted ones, with a time budget that depends on the clock.

## 3. Key results

### Shipped steps (local harness, 180+2 clock)

| Result | Games | Score [95% CI] | Folder |
|---|---:|---|---|
| β 10 vs v1 (seeds 0–2) | 1,200 | 0.655 [0.628, 0.682]; paired Δ vs v1 +0.156 (hunter), +0.140 (capture) | `step4b-partB/2026-12-07-beta10-sweep/` |
| β 10 vs v1, fresh seeds 3–5 | 1,200 | 0.688 [0.661, 0.713] | same |
| β 3 / β 30 vs v1 | 1,200 each | 0.654 / 0.639; neither beats β 10 | `step4b-partB/2026-12-06-beta3-sweep/`, `step4b-beta30/` |
| Misty vs β 10 | 600 | 0.528 [0.491, 0.565] (even) | `misty-test/` |
| Misty when its list never empties / when it does | 1,800 | 0.95 / 0.47 | `misty-vs-particle-analysis/` |
| Top-3 rerank vs Misty | 400 | 0.560 [0.511, 0.608] | `hybrid-design/RESULTS.md` |
| **Refill (`hybrid_rerank_refill`) vs β 10** | 200 | **0.787 [0.726, 0.839]** | `hybrid-design/refill-runs/` |
| Refill vs Misty | 92 | 0.766 [0.67, 0.84] | same |
| **`hybrid_all` vs refill (v6)**, SPRT 0.50 vs 0.60 | 38 (19 pairs) | **0.711 [0.552, 0.830]**, 26/2/10, 0 errors, 2.6 s mean / 4.55 s max per move | `hybrid-design/combined/sprt/` |

### Replay quizzes (no games; feed the bot the exact observations from our real arena losses)

| Quiz | Misty (v3) | v6 (refill) | v7 (`hybrid_all`) | `hybrid_all_deep` |
|---|---|---|---|---|
| Misty's 39 arena losing moves avoided | 4/39 | 20–21/39 | **26/39** | (running in another thread) |
| v6's 6 arena losses: final losing move avoided | – | 1/6 | 3/6 | 2/6 |
| v6's 6 losses: a better path exists | – | 3/6 | 5/6 | 4/6 |
| Tiger games (2) | – | 1/2 | 1/2 | – |

Folders: `replay-quiz/`, `v6-arena-analysis/`. With 6 to 39 losses, gaps of 1 to 4 are within luck.

### Parts that leaned positive but were not proven alone (each vs v6, 50 games unless noted)

| Variant | Score [95% CI] | Status |
|---|---|---|
| `fix_all_refill` (fixes 2–6) | 0.570 [0.433, 0.697] | in v7 |
| `hrr_extra_safe` (extra caution) | 0.600 [0.462, 0.724] | in v7 |
| `hybrid_rerank_refill_rp` (learned rebuild), 100 games | 0.500 [0.404, 0.596] | in v7 (belief gain is large, see below) |
| `hrr_history` (history-weighted rebuild) | 0.500 [0.36, 0.64] | its top-up form is in v7 |
| `hrr_rewind` (rewind 10 snapshots) | 0.560 [0.423, 0.688] | **left out of v7** |

### Belief studies (replayed on 150 of our arena games; no games played)

- **Learned rebuild:** right after a rebuild, hidden pieces on the right square 35% → 54%; true board among the guesses 1% → 13%; a third fewer full rebuilds. `rebuild-prior/`
- **History rebuild + top-up + learned table:** collapses 426 → 200; our moves with under 8 boards 27% → 3%. `rebuild-study/`
- **Rewinding further back** doesn't help: the saved sets are tiny, so it replays the same wrong guess. `rebuild-study/`, `hybrid-design/rewind-replay/`

### Earlier steps (repo `docs/results/`)
Step 1 safety_v2 vs baseline 0.675 [0.648, 0.701]; Step 2 possibility tracker failed its gate (0.512); Step 3 particles beat safety_v2 0.617 [0.589, 0.644] at λ 100; v2 opponent model 0.504 vs v1 (not shipped). Full list: `TEST-LOG.md`.

## 4. Shelved, and why

| Idea | Result | Why shelved | Where |
|---|---|---|---|
| β 10 with 128 particles | 0.503 [0.475, 0.531] vs β 10 (1,200 games); paired Δ vs hunter −0.012 | no gain, twice the think time (ADR 0033) | `step4b-b10-n128/` |
| β 10 + 128 particles + 16 "danger scouts" | 0.523 [0.495, 0.551]; paired Δ +0.009 | not significant, twice the time (ADR 0035). Scouts did halve "true attacker missing" (227 → 111) in replays | `step4b-b10-n128-scouts/`, `scouts/` |
| Worst-case filter on Misty, alone | 0.501 vs Misty (400) | silent on every losing move where a safe move existed: it rated every move "possibly exposed" | `hybrid-design/RESULTS.md` |
| Soft pre-filter | 0.519 vs Misty (400) | no difference | same |
| Fixes 2–6 without the refill | 0.570 vs Misty, 0.450 vs β 10 | no gain while Misty still went blind; more repetition draws | `misty-fixes/` |
| Rewind (snapshots up to 10 back) | 0.560 vs v6; beliefs barely better | replaced by top-up in v7 | `hybrid-design/rewind-replay/` |
| Exponential rewind (1, 2, 4, 8, 16 plies) | rescued 10 of 418 collapses | saved sets too small to help | `rebuild-study/` |
| Bigger step-back (32 boards), Misty list cap 1,000/2,000 | no gain | | `hybrid-design/rebuild-replay/`, `belief-replay/` |
| Top-K reply check on β 10 | never built | the hybrid line overtook β 10 | `step4b-partB/step-4b-part-e-reply-check.md` |

## 5. Open weaknesses (from v3 and v6 arena games)

1. **Heavy pieces lost to defenders we already knew about.** In Tiger game 129vpdm5 we were up a queen (+10 to +12, plies 32–48) and gave it back: on ply 49 the queen recaptured on e7 into Tiger's bishop on g5, which the bot knew was there. The real mistake was two moves earlier, when the e7 bishop was attacked twice and we moved a rook instead. In game tvwwy1ll the queen took a knight on g4 guarded by a known bishop on c8. Cause: Misty's search builds only ~170–240 positions per move and averages the opponent's replies at first, so "queen takes knight" looks like +3 and a 4-ply exchange is invisible. v7's heavy guard and the deeper search target this; neither quiz fixes the e7 recapture.
2. **King walks on one wrong guess.** Both Tiger losses ended with the king walking onto a square a hidden piece covered (f1→e1; e7→e8→d8→d7), with the king risk rated 0% from a single surviving board. When every move looks "possibly exposed", the worst-case filter turns itself off and the rerank trusts that one board. v7's extra caution and top-up reduce thin-board moves (27% → 3% in replays) but don't remove this. Untested fix: when the filter is off or boards are thin, pick the move exposed to the fewest possible attackers.
3. **Hidden checks.** On the arena, v3 escaped only 10 of 33 checks from hidden pieces. The refill quiz still fails 14 of 23 hidden-check losses. In v6's losses, 2 of 6 ended by ignoring a hidden check and 3 by the king taking a piece guarded by something hidden.
4. **Material bleeds while the guesses are being rebuilt.** v6 lost a queen in 3 games, each right after a rebuild.
5. **Stronger opponents.** No version has won a game against a team rated 1250 or higher (v3 0–2–32, v6 0–0–6). Our think time (~1 s until v7) was well below theirs (3–4 s).

## 6. Next steps

1. **Watch v7's first arena games** (light monitoring in the upload thread; logs only when AJ asks).
2. **Deeper search (`hybrid_all_deep`, ADR 0032):** about 14× more positions per second (7k → 100k on two cores), depth 4–6 instead of 1–2. Strength is still unproven: a partial run was stopped at 4 games (vs v6 1–1, vs v7 1 win 1 draw), and on v6's losses it quizzes about the same as v7. One SPRT match against `hybrid_all` (`--stop sprt --min-pairs 10 --pairs 100 --workers 2`) decides it. Upload only if not worse.
3. **Cheap targeted fixes**, if there is time before the Dec 11 deadline: a static exchange check at the root (weakness 1), and "fewest possible attackers" when boards are thin (weakness 2). Check each one on the replay quiz first, then one SPRT match.
4. **Faster core (possible, not started):** the arena accepts compiled languages, so a Rust or C++ search core could multiply the node rate again. This is a large change for the time left; only worth it if the deeper search clearly wins.
5. **Report (Dec 13):** use ADRs 0019–0036 and this summary. The negative results (filter alone, 128 particles, scouts, rewind) belong in the paper.

## 7. How to test from here (lean)

- Fast screen first: `python -m harness.replay_quiz AGENT --games arena-loss-analysis/data/v3-games-part*.txt` (about 6 minutes, 39 losses).
- Then one match with early stopping: `python -m harness.cli A B --stop sprt --min-pairs 10 --pairs 100 --seed 0` (stops after about half the games). Use `--workers 2` for deep agents.
- Only test against the current arena bot (v7, `hybrid_all`). Older lines (β 10, Misty alone, v6 variants) are finished and don't need more games.
- Log every run in `TEST-LOG.md`.

## 8. Where things are

- **Code:** GitHub branch `hybrid-refill-dec7` has everything through `hybrid_all` (with rewind). The consolidation bundle in `consolidate/` adds the v7 configuration (no rewind, top-up), the deeper search, the ADR renumbering and this summary.
- **Arena zips:** `upload-combined/neuman-combined-diag.zip` (v7, sha256 2b8ab64a…), `upload-hybrid/` (v6), `upload-beta10/` (v4, v5).
- **Folder map:** `INDEX.md`. **Every test:** `TEST-LOG.md`.
