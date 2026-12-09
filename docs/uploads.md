# Arena upload history (team NeuMan)

One section per arena version, for the final report: what we uploaded, what changed from the previous upload, why, the evidence we had beforehand, and how it did on the arena. **Every future upload adds a section here** (AGENTS.md), together with its ADR.

## How to read this

- **Arena record:** W-D-L for that version over every game the public API lists. That includes games against staff and external bots. The records were fetched on Dec 8 at about 19:30 UTC from `https://6s890.lids.mit.edu/api/games?white=NeuMan&colors=any`, which lists 976 games. Raw games and per-version counts are in [`results/2026-12-08-arena-by-version/`](results/2026-12-08-arena-by-version/README.md).
  - Rated-only counts may differ. For example, v1's first 30 rated games were 0-30 (ADR 0020).
- **Elo:** the public API does not report Elo. Every Elo below is "unknown" unless a saved record states it.
- **First arena game:** the earliest game the API lists for that version. The upload itself happened at or before that time.
- **ADR links:** ADRs 0037–0053 live on branch `adr-dec8` and are not on this branch yet (`git show origin/adr-dec8:docs/adr/<file>`).

## Summary

| Version | Agent (registry) | Uploaded / first game (UTC) | Arena W-D-L (score) | Main ADRs |
|---|---|---|---|---|
| v1 | `particle_ev100` | first game Nov 29 21:43 | 178-10-636 (0.222) | [0019](adr/0019-ship-particle-ev100.md), [0020](adr/0020-post-arena-plan.md) |
| v2 | unknown | unknown | no games listed | unknown |
| v3 | `misty` (JJ's port, PR 3) | first game Dec 7 04:29 | 13-2-43 (0.241) | [0025](adr/0025-misty-core-experiment.md)–[0027](adr/0027-misty-phase-clock.md) |
| v4, v5 | `particle_ev100_prior10_diag` (β 10) | unknown | no games listed | [0024](adr/0024-move-choice-prior.md), [0028](adr/0028-prior-agent-implementation.md) |
| v6 | `hybrid_rerank_refill_diag` | first game Dec 7 20:04 | 2-0-6 (0.250) | [0036](adr/0036-hybrid-line-and-v7.md) |
| v7 | `hybrid_all_diag` | first game Dec 7 22:30 | 9-0-15 (0.375) | [0036](adr/0036-hybrid-line-and-v7.md), 0043 |
| v8 | assumed a first `sf_all` build | unknown | no games listed | 0046 |
| v9 | `sf_all` | first game Dec 8 04:21 | 3-0-3 (0.500) | [0040](adr/0040-stockfish-belief-scoring.md), 0046 |
| v10 | `misty_sf` | uploaded ~04:31, first game 04:45 | 11-1-2 (0.821) | 0047, [0050](adr/0050-misty-sf-exact-belief-stockfish.md) |
| v11 | `msf_cd` | first game Dec 8 08:17 | 30-0-12 (0.714) | 0053, [0055](adr/0055-msf-cd-book-king-check.md); no upload ADR |
| v12 | `msf_cd_bc` | uploaded Dec 8 ~19:30 | in progress | [0057](adr/0057-no-engine-fixes-msf-cd-bc.md), [0060](adr/0060-upload-msf-cd-bc-arena-v12.md) |

Arena Elo is unknown for every version except v11: 1282, from the leaderboard rating field at about 19:20 UTC Dec 8 (checked by the coordinator session).

## v1 — `particle_ev100` (Nov 29)

- **What:** the Step 3 particle-filter bot. It keeps 64 weighted full boards filtered with the referee's `observation()`, with a uniform opponent model. Moves are sorted by known loss, then material − 100 × p_loss, then exposure.
- **Changed vs previous:** first upload. It replaced the Step 1–2 `safety_v2` bot, which was never uploaded.
- **Why:** it passed the Step 3 gate.
- **Evidence beforehand (ADR 0019):**
  - 0.617 [0.589, 0.644] vs `safety_v2` and 0.762 vs baseline, 1,200 games each.
  - Max 1.46 s per move.
- **Arena:**
  - 0-30 in its first 30 rated games (ADR 0020, [`results/2026-11-29-arena-first-30/`](results/2026-11-29-arena-first-30/README.md)).
  - 178-10-636 over all 824 listed games.
  - Lesson: its belief missed the attacker in about half of its losses, which led to the Step 4 opponent model.

## v2 — unknown

- The Step 4 v2 feature model (`particle_ev100_features`) was **not** uploaded (ADR [0023](adr/0023-v2-feature-model-not-shipped.md)).
- What arena version 2 held is **unknown**. The API lists no games for it.

## v3 — `misty` (Dec 7)

- **What:** JJ's adaptation of the open-source Misty bot (PR 3). It keeps a list of possible boards and runs a search over them (ADRs 0025–0027).
- **Changed vs v1:** a completely different belief and search, replacing the particle filter.
- **Why:** it was a stronger line than the particle bot in local tests.
- **Evidence beforehand:** [`results/2026-12-06-misty/`](results/2026-12-06-misty/README.md) and [`results/2026-12-06-misty-tuning/`](results/2026-12-06-misty-tuning/README.md). The exact upload-decision numbers are unknown, because there is no upload ADR.
- **Arena:** 13-2-43. In 34 of its 39 early losses, the board list had emptied first ([`results/2026-12-07-arena-loss-analysis/`](results/2026-12-07-arena-loss-analysis/README.md)).

## v4, v5 — `particle_ev100_prior10_diag` (β 10)

- **What:** `particle_ev100` with the arena-fitted move prior, β = 10 (ADRs 0024, 0028).
- **Why:** 0.528 [0.491, 0.565] vs Misty over 600 games, and it fails differently from Misty (ADR 0036).
- **Arena:** no games listed. It was replaced by v6 before playing.

## v6 — `hybrid_rerank_refill_diag` (Dec 7)

- **What:** Misty plus a top-3 rerank by particle risk, with Misty's board list refilled from β 10's particles when it runs low.
- **Changed vs v3/v5:** combines the two lines.
- **Why:** 0.787 [0.726, 0.839] vs β 10 (200 games) and about 0.77 vs Misty (92 games). AJ chose it as the baseline (ADR 0036).
- **Arena:** 2-0-6.

## v7 — `hybrid_all_diag` (Dec 7)

- **What:** v6 plus a heavy-capture guard, lowest-risk pick, calm king, clock spending, random ties, extra caution after rebuilds, the learned rebuild table and a clock-aware top-up.
- **Why:** 0.711 [0.552, 0.830] vs v6 (SPRT, 38 games). In a quiz on Misty's 39 arena losing moves it avoided 26, against 20–21 for the baseline (ADR 0036).
- **Arena:** 9-0-15. It lost all 9 games against teams rated 1487 or higher, and 91% of the material it lost went to unseen pieces (ADR 0043).

## v8 — unknown (assumed a first `sf_all` build)

- No games are listed. ADR 0046 **assumes** this was a first `sf_all` upload, replaced before play by a rebuild that answers "ready" in about 1 s.

## v9 — `sf_all` (Dec 8)

- **What:** v7's belief and candidate moves, then Stockfish 19 scores each filtered move on up to 16 sampled boards (ADR 0040).
- **Changed vs v7:** Stockfish scoring instead of material.
- **Why:** 0.880 [0.802, 0.930] vs v7 over 100 games (ADR 0046).
- **Arena:** 3-0-3. All three losses were to unseen checks: it kept v7's belief blind spot. It was replaced within the hour.

## v10 — `misty_sf` (Dec 8, ~04:31 UTC)

- **What:** Misty's exact Rust belief, with Stockfish scoring sampled boards, the opening book and a known-board search (ADR 0050).
- **Changed vs v9:** an exact belief instead of particles.
- **Why:** it won 6 of its first 7 round-robin games, and v9 had started 1-3 (ADR 0047).
- **Arena:** 11-1-2. The draw was a won ending repeated into threefold, which led to the mate fix.

## v11 — `msf_cd` (Dec 8)

- **What:** `misty_sf` plus the mate fix, clock management and deep evaluations, without king-first.
- **Why:** it led the Dec 8 round-robin. HANDOFF-dec8 on `adr-dec8` recommended it, and ADR 0053 has the standings. **No upload ADR was written.**
- **Arena:** 30-0-12. One loss (`pv4hte4u`) was played without Stockfish (ADR 0057).

## v12 — `msf_cd_bc` (Dec 8, ~19:30 UTC / 2:30 PM ET)

- **What:** `msf_cd` with three changes:
  - book moves checked for king safety on up to 2000 belief boards (ADR 0055);
  - a 1M belief cap instead of 200k;
  - the no-engine fixes: Stockfish restart and a capture-aware fallback score (ADR 0057).
- **Why:** each change targets a v11 arena loss: `9ltddqm7`-style hidden-queen openings, `fm9b4pkb` (the cap dropped the true board) and `pv4hte4u` (no Stockfish).
- **Evidence beforehand (Azure wave 2, ADR 0060):**
  - vs `msf_cd`: 0.583 [0.457, 0.699], 60 games.
  - vs `msf_clock`: 0.550 [0.342, 0.742], 20 games.
  - vs `misty_sf`: 0.400 [0.219, 0.613], 20 games.
  - None is significant. 0 errors, and the package check confirmed Stockfish was running.
- **Zip:** sha256 `44543a9d25019a6305ea3367586435877668becc8cf95edf9dce50a4c6f0ba6a`, 82,184,837 bytes.
- **Arena:** 22-2-14 in 38 games Dec 9 07:49-16:22 UTC (arena review thread, /mnt/project-files/v16-games/).

## v13 — `msf_om2` (Dec 8, ~21:40 UTC / 4:40 PM ET)

- **What:** v12 (`msf_cd_bc`) with three changes (ADRs 0061, 0062):
  - **Soft king veto** (`veto_soft=4`). The old `wide_veto` was a hard filter: it played the best-scored move among those with the fewest king-capturable boards out of 512, whatever it cost. That is how v12 played Rb2 (2nr57fh8) and Bf5 (cnbwa9qa) into *visible* pawns: they had 14 and 0 risky boards against 30 and 10-22 for the sound moves. Now each move's score is scaled by `1 - 4 x risky share` and the best scaled move is played.
  - **Model king check** (`om_king=2000`). King checks (the wide veto and the book king check) also run on the 2,000 boards the opponent model ranks most likely, on top of the uniform boards, so coverage never shrinks. Scan cost 0.03-0.08 s.
  - **Opponent model picks 64 of the 96 Stockfish boards** (`msf_om1`), with the linear model refit on 1,182 arena game-sides (ADR 0061); the other 32 stay uniform.
- **Why (ADR 0062):**
  - Replay test on our own v11/v12 losses, judged on the true board: on 27 turning moves (true eval fell 200+ cp), `msf_om2` avoided the game move 16 times vs 7 for v12, and its choice was better on the true board in 11 vs worse in 3.
  - Sanity match vs v12 (`msf_cd_bc`): **8-0** (4 as White, 4 as Black), no errors, mean 2.4 s/move, max 5.7 s.
  - Package check passed (beat baseline as both colours).
- **Not yet measured:** a 60-game match vs v12 (running in the cloud), the 111-item quiz, false blocks in normal play.
- **Zip:** sha256 `b95b6db2bf5812ec412b22f4781391732d6cb97e6d8e84f1191dcc6c9610e47a`, 82,148,488 bytes, built in the cloud with `scripts/package.sh msf_om2` from commit 135b8a0. Copy at `/mnt/project-files/opp-model-dec8/msf_om2.zip`. AJ uploaded it from the laptop.
- **Arena:** 12-8 after 20 games (Dec 9 ~01:00 UTC). Of 8 losses, the true board had dropped out of the belief in 4 (the 1M cap trim, ADR 0066), q7i5634v was the castling bug (fixed in v14), and lv6nmh6f played moves 2-4 without Stockfish.

## v14 — `msf_om2c` (Dec 9, ~02:00 UTC / 9:00 PM ET Dec 8)

- **What:** v13 (`msf_om2`) plus the arena castling rule on every belief board (`FowRulesBoard`, ADR 0063). Nothing else changed: same trial weights, soft veto, model king check and board selection.
- **Why (ADR 0065):** v13 lost q7i5634v because belief boards could not castle into check, so the castle into a hidden bishop was never scored. A stricter king veto (`msf_om4`) lost 13.5/36 to this build and was dropped.
- **Evidence:** package check passed. No separate match vs v13 (the fix only adds a legal move to belief boards).
- **Zip:** sha256 `925f15868a29d90d628387987a0b22e880bee29599d2e4703f8bb73292782ed2`, 82,150,412 bytes, built with `scripts/package.sh msf_om2` from 6bd8ef6 (`run.sh` runs agent `msf_om2`; the castling fix is in the shared code). Copy at `/mnt/project-files/opp-model-dec8/msf_om2c.zip`. AJ uploaded it from the laptop.
- **Arena:** 22-2-14 in 38 games Dec 9 07:49-16:22 UTC (arena review thread, /mnt/project-files/v16-games/).

## v15 — `msf_om2t` (uploaded Dec 9, ~03:50 UTC / 10:50 PM ET Dec 8)

- **What:** v14 (`msf_om2`, castling fix) plus the model-ranked belief trim (ADR 0066). When the belief passes 1M boards, keep the 800k the linear model ranks highest plus 200k at random, instead of a uniform 1M. **Correction:** it also carries the interim weights (2,687 games) instead of v14's trial weights (1,182 games); see the ADR 0066 addendum.
- **Why:** in 4 of v13's 8 arena losses the uniform trim dropped the true board. Over 352 cap events in 83 replayed game-sides, the true board survives the trim 86% of the time with 80/20 vs 38% with uniform, and through a whole game 73% vs 21%. 100/0 is slightly higher on average but always loses the board when the model ranks it outside the top 1M (43 of 352 events), so AJ chose a 20% random slice.
- **Evidence:** move quality on our 5 capped loss games unchanged (king captures 5 vs 4, same mean eval); sanity 4-0-4 vs v14 (8 games, no errors, max 6.8 s/move); package check passed. Stockfish-startup fix NOT included (tested separately next).
- **Zip:** sha256 `cd6de427243eeae5a8678716275e87371361710b4c28c4d6698fef979be21738`, 82,151,168 bytes, `scripts/package.sh msf_om2t`. Copy at `/mnt/project-files/opp-model-dec8/msf_om2t.zip`.
- **Arena:** uploaded by AJ Dec 9 ~03:50 UTC (10:50 PM ET Dec 8). 2-4 by 05:15 UTC; lost tn0r416f on time (belief-update spikes of 12-22 s, ADR 0068).

## v16 — `msf_om2tg_rust` (uploaded Dec 9, ~07:10 UTC / 2:10 AM ET)

- **Why:** v15 lost tn0r416f on time (12-22 s moves; ADR 0068). A profile of a 1M-board move found ~20 s: belief updates ~10 s, model trim ~2 s (mostly Python plumbing), and the Python king-safety check 2.5 s past the move deadline.
- **Changes vs v15 (exactly three):**
  1. **Rust ports (ADR 0069), NO decision change:** the king-safety / hanging check (`_risk`) and the trim's keep step run in Rust. Evidence: Rust = Python on 2.02M board-move checks (0 mismatches); beliefs identical after every trim on two replayed games; replayed move choices differ Rust-vs-Python no more than Python-vs-Python (Stockfish noise). Speed: king check 18.8 s -> 0.14 s per game; trim 2.6-5.0 s -> 1.0-3.4 s.
  2. **Low-clock guard (ADR 0068), a BEHAVIOUR change only when low on clock:** under 90 s left the model trim is skipped (uniform trim at 1M, v14 behaviour); under 60 s the belief is cut to 200k boards before each update. Above 90 s nothing changes.
  3. **Weights:** unchanged from v15 (interim, 2,687 games). Note v15 already differed from v14 here (ADR 0066 addendum).
- **Evidence:** package check passed; sanity vs v14 3-0-1 (4 games, max 5.4 s/move, think 56-141 s per game).
- **Zip:** `msf_om2tg_rust.zip`, sha256 `d7b57869aef80803eef070c25fa6be7def08827c5689362d114b467944887993`, 82,158,782 bytes, runs agent `msf_om2tg`. Copy at `/mnt/project-files/opp-model-dec8/msf_om2tg_rust.zip`. AJ uploaded it from the laptop.
- **Arena:** 22-2-14 in 38 games Dec 9 07:49-16:22 UTC (arena review thread, /mnt/project-files/v16-games/).

## v17 — `msf_om2tg_blend` (uploaded by AJ Dec 9, before 21:35 UTC; confirmed by AJ 21:38 UTC)

- **Why:** AJ wants a more cautious move key that uses the model's board probabilities and penalises hanging pieces (ADR 0070 variants A and B, blended). ADR 0073.
- **Change vs v16 (exactly one):** the move key is 0.25 x mean + 0.25 x prob-weighted mean + 0.5 x prob-weighted CVaR 10% - 0.05 x hang share (512 uniform boards) x net pawns lost. It replaces 0.7 mean / 0.3 worst 3. Everything else is byte-identical to v16: soft king veto, repetition, book, clock, low-clock guard, 80/20 trim, Rust ports and interim weights. File diff vs the v16 zip: `bot/agents/misty_sf_agent.py` and `bot/agents/__init__.py` (new options, off unless set), new `bot/move_features.py`, and `run.sh` (agent `msf_om2tg_blend`).
- **Evidence:**
  - 31,507 overnight positions: -6.9 cp regret vs v16 [-8.2, -5.6].
  - v16's 38 arena games: neutral (+2.3 [-3.7, +8.5]); slightly worse in won games (+5.8 [-0.8, +13.4]).
  - Avoids 4 of 18 turning blunders in v16's 14 losses, outright (pf669qkl Bg5, fbxynffx Nh5, zhm5ncno Nh5, jz16a152 Re4), and reduces 2 more.
  - Sanity vs v16: 2-4 in 6 games (2-2 at 3+2, 0-2 at a 40 s start). No errors, no time losses, max move 4.7 s. Blend cost 0.012 s/move.
  - Package check: fresh unzip, build.sh and a game all OK.
- **Zip:** `msf_om2tg_blend.zip`, sha256 `827c0fae381539c884ceb83d06a6775fedf55f83e78394382410e322e370e406`, 82,093,377 bytes. Built from the v16 zip plus the changed files. Copy at `/mnt/project-files/v17/msf_om2tg_blend.zip`.
- **Arena:** 0-2 (AJ confirmed upload); replaced by v18 (LightGBM) ~21:35 UTC. Compare against v16's 22-2-14. Revert by re-uploading `msf_om2tg_rust.zip`.

## v18 — `msf_om2tg_ms` (uploaded by AJ Dec 9, ~21:35 UTC; arena version 18)

- **Why:** the board-count grid (ADR 0072) showed the LightGBM move scorer best at every board count. At 96 boards its held-out regret was -12.7 cp vs v16 [-19.3, -6.9], and it avoided 9/14 of v16's loss turning moves (v16 5, blend 7). AJ chose it over the blend (ADR 0073 addendum).
- **Change vs v16 (exactly one):** the LightGBM lambdarank scorer (207 trees, NumPy walker, `bot/move_scorer.py` + `bot/data/move_scorer.json`, features `bot/move_features.py`) replaces the 0.7 mean / 0.3 worst 3 key. Scores are min-max scaled per position. It uses the same 96 boards, the soft king veto is unchanged, and any scorer error falls back to v16's key. The rest is byte-identical to the v16 zip. Added files: move_scorer.py, move_scorer.json, move_features.py. Changed: misty_sf_agent.py, agents/__init__.py, run.sh (agent `msf_om2tg_ms`).
- **Evidence:**
  - Offline -14 cp vs v16 on 31.5k positions (ADR 0071).
  - 199-game cloud match: 52.9% vs v16, 52.1% vs variant A, not significant. No errors or time losses.
  - Package check: fresh unzip, build.sh and a 40-ply game vs v16 passed. The scorer ran every move; max move 4.8 s; overhead 0.03-0.2 s/move.
- **Zip:** `msf_om2tg_ms.zip`, sha256 `27645dcd55bb47f51f1026f38d26c79c80d5efb7c9ed33189b0267858547e128`, 82,229,195 bytes. Copy at `/mnt/project-files/v17/msf_om2tg_ms.zip`.
- **Arena:** 1-5 (6 games, no crashes/timeouts, max think 12.8 s); AJ reverted to v16 Dec 9 ~23:00 UTC. Replay of the losses: the scorer caused 1 of 7 turning moves (aldkpuyq Qxh7, where v16's key mates); see ADR 0073 addendum.

## v16 restored — `msf_om2tg_rust` (re-uploaded by AJ Dec 9, ~23:00 UTC)

- **Why:** v17 went 0-2 and v18 went 1-5. Neither the replay nor the 199-game match shows a real-play gain over v16 (ADR 0073 addendum).
- **Zip:** same as v16, sha256 `d7b57869aef80803eef070c25fa6be7def08827c5689362d114b467944887993`.

## v19 — `msf_om2tg_hang` = variant A (uploaded by AJ Dec 9, ~23:34 UTC; AJ called it "v18", arena number to confirm)

- **What it tests:** whether a tail-heavier move key with a soft hanging-piece penalty beats v16 in real play. The key is 0.5 x mean + 0.5 x mean of the worst 10 boards - 0.05 x hang share (512 uniform boards) x net pawns lost (ADR 0070 variant A). It uses no model probabilities and no learned scorer.
- **Change vs v16 (exactly one):** the move key; it replaces 0.7 mean / 0.3 worst 3. Everything else is byte-identical to v16: soft king veto, 96 boards, trim, guard, Rust ports, weights. File diff vs the v16 zip: `misty_sf_agent.py` and `agents/__init__.py` (options off unless set), new `bot/move_features.py` (unused by this agent), `run.sh` agent `msf_om2tg_hang`.
- **Evidence (ADR 0070, 0073):**
  - 245 loss positions: -21 cp [-40, -5].
  - 31,507 overnight positions: -6.2 cp [-7.3, -4.8] vs v16.
  - v16's 38 arena games: +3.2 [-2.1, +9.5] (neutral).
  - Replay of the 8 v17/v18 arena games (ADR 0073 addendum): best of all keys on v18's games, 93.7 cp vs v16 99.6, LightGBM 101.8, blend 100.4. Where A and v16 differ (53 positions), A is better by >50 cp in 20 and worse in 8.
  - Turning moves: avoids aldkpuyq Qxh7 and Qc1, kn6mf4f7 Qg4 and 2uvezihk Qd4. Misses uqmxh1rp Ke4.
  - Earlier: 2-0 sanity vs v16; 199-game cloud match vs LightGBM 47.9% (ADR 0071).
  - Package check: fresh unzip, build and a 40-ply game passed.
- **Zip:** `msf_om2tg_hang.zip`, sha256 `56300eb7b5b2afa312d0f8ed9fa95aafe6a2ba095c64bce0abcc73b3930dfa14`, 82,093,376 bytes. Copy at `/mnt/project-files/v17/msf_om2tg_hang.zip`.
- **Arena:** baseline is v16's 22-2-14. v17 blend went 0-2 and v18 LightGBM went 1-5.
