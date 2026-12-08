# 0050. `misty_sf`: Misty's exact Rust belief + Stockfish board scoring; ablation set `msf_*`

- **Status:** Proposed
- **Date:** 2026-12-08
- **Step:** Obscuro / Track B (experimental, no approved step spec)
- **Decided by:** Claude Code (asked for by AJ); this record written by Claude Code from the
  code on this branch and the reports listed under Evidence
- **Source:** branch `misty-sf-dec8` (commits eccf74e … e3727af, built in a cloud session and
  brought to the repo as a git bundle); `bot/agents/misty_sf_agent.py`; ADRs 0037 (upstream Misty
  as `obscuro`, this branch), 0040 (`sf_all` Stockfish scoring); results in
  `docs/results/2026-12-08-misty-sf/`

## Context

By Dec 7 night three ideas had each tested well on their own:

1. **Exact belief.** Upstream Misty (an open-source Obscuro reimplementation, vendored as
   `bot/vendor/fow_chess` + the prebuilt `fow_rust` extension, ADR 0037) keeps the exact set P of
   boards consistent with every observation, in Rust. Our own port (v3–v7) capped beliefs at 256
   particles and lost track of the true board in many arena losses.
2. **Stockfish scoring on sampled boards** (`sf_all`, ADR 0040, the StrangeFish2 recipe from
   reconnaissance blind chess): every legal move is scored on sampled boards, combined as
   0.7 × mean + 0.3 × worst. It beat v7 locally by a wide margin.
3. **v8's opening book** (`bot/opening_book.py`).

`obscuro` itself (Misty's GT-CFR search with Stockfish leaves) was strong against v7 but had
unbounded move times (one 24 s move) and a slow start on a busy machine.

## Decision

### Architecture (`MistySfAgent`, default parameters = `misty_sf`)

- **Belief:** Misty's `PEnumerator` with the Rust state (`use_rust_state=True`), `p_max_size`
  200 000. Boards are drawn uniformly from P. No particles, no hand-written filters.
- **Move choice:** every legal move is scored on up to `sf_boards` = 32 boards from P. Value of
  move m on board b, from our side, in [0, 1]: 1 if m captures the enemy king; 0 if the enemy
  can then capture ours; else the logistic win probability of Stockfish 19's score after
  `sf_nodes` = 400 nodes (more, up to `max_nodes` = 2000, when P is small). Score =
  `w_mean` (0.7) × mean + 0.3 × worst board. Boards are scored whole, one at a time, until the
  move's time budget (`spend` = 1.0 of the clock allocation, capped at `max_move_s` = 5 s) is spent.
- **Known board:** when |P| = 1, Stockfish runs a normal timed search and its move is played.
- **Opening book:** the book's next move is played without scoring while it is safe on the
  sampled boards (king never capturable; moved piece hanging on at most `book_hang` = 25%).
- **Always:** a visible enemy king that can be captured is captured.
- **Left out on purpose:** Misty's CFR search, v8's deep search, the hidden-danger penalty and
  v7's hand-tuned filters. Stockfish's scores already price those risks.

### Robustness fixes (on in every variant)

- **Empty belief (P = ∅).** When an observation cannot be matched (a translation gap), the
  belief is **repaired** instead of abandoned: old sample boards get our move applied, every
  visible square forced to the observation, displaced enemy pieces moved to random hidden empty
  squares (material kept), a missing enemy king re-placed. Approximate, but play continues with
  a sensible belief (commit 68b1899). Before this, the cloud thread saw the cap drop the true
  board in large uncertain positions, after which the bot played blind (thread report).
- **Impossible boards.** `stockfish_ok()` skips boards Stockfish 19 refuses ("too many pieces":
  more pieces than the pawns could have promoted to, or an invalid status) instead of crashing
  the engine (commit 68b1899).
- **Engine failures:** if Stockfish is missing or dies, material on the sampled boards is used.
- **Fallback:** if the belief fails outright, an observation-only move for the rest of the game.

### Ablation set (`msf_*`, commit fa59530)

All `msf_*` include the **mate fix** (`tiebreak=True, convert=True`); each then adds exactly one
change from the v2/v3 line, and `msf_all` adds all of them.

| Agent | Change vs `misty_sf` |
|---|---|
| `msf_mate` | Mate fix only: when every move is a near-certain win, rank by Stockfish raw score / mate distance (tie-break), penalize repeated placements while ahead (no third repetition), deeper Stockfish full-search candidates on ≤ 16 boards when every board is a clear win (`_convert_move`: lead ≥ 4, ≤ 3 enemy pieces, 5000 nodes), 50-move guard |
| `msf_clock` | + spend the clock: 96 boards × 500 nodes, 90% of the budget; worst case = mean of the worst 1/32 of boards (so more boards don't make the score more pessimistic) |
| `msf_king` | + king safety first: keep only moves whose chance of leaving our king capturable is within 0.02 of the lowest, unless an excluded move scores ≥ 0.25 better |
| `msf_heavy` | + cautious queen and rook moves: worst-case weight 0.5 instead of 0.3 |
| `msf_repair` | + jittered belief repair (~400 varied boards when P empties) |
| `msf_deep` | + deeper evals when few boards remain (`max_nodes` 4000 instead of 2000) |
| `msf_all` | all of the above |

Earlier lines on this branch (`misty_sf_v2`, `misty_sf_v3`, `misty_sf_nobook`) are kept for
reference; the ablation replaced them as the way to decide which changes help.

### Proposed choice

Pending the full round-robin: **keep the mate fix, king-first, clock spending and deeper evals**
(`msf_king`, `msf_clock`, `msf_deep` are the top three; `msf_all` combines them but did not beat
them individually so far); **drop the heavy-piece caution and the jittered repair** (both below
`misty_sf`). The next build to test is mate fix + king-first + clock + deep without heavy/repair.

## Alternatives considered

- **`obscuro` (Misty's own GT-CFR search):** comparable strength to `misty_sf` in the round-robin
  (Elo −31 vs +4, overlapping CIs) but with unbounded move times. Not chosen as the base.
- **Stockfish scoring on our particle belief (`sf_all`, `v8_sf`):** the belief is the weak part.
  `v8_sf2` / `v8_sf_book2` (sf scoring on v8's particles) are last in the round-robin (Elo −247 /
  −299).
- **Keeping v7's filters on top of Stockfish:** rejected on design grounds (they second-guess
  the engine); not measured separately.

## Evidence

Labels: **verified** = run by the author of the cited report; numbers below were not re-run for
this ADR.

1. **Round-robin ablation (verified by the round-robin cloud thread; interim, 12:35 AM ET Dec 8,
   176 games, 0 failures).** Raw table: `docs/results/2026-12-08-misty-sf/interim-0535utc.txt`.
   Bradley–Terry Elo, mean 0, 95% bootstrap CI, W-D-L:

   | Agent | Elo | 95% CI | W-D-L |
   |---|---:|---|---|
   | `msf_king` | +206 | [+75, +409] | 21-0-6 |
   | `msf_clock` | +164 | [+25, +312] | 22-0-8 |
   | `msf_deep` | +134 | [+9, +299] | 22-0-10 |
   | `msf_all` | +109 | [−22, +267] | 21-1-9 |
   | `msf_mate` | +29 | [−101, +193] | 15-0-12 |
   | `misty_sf` | +4 | [−99, +104] | 16-2-16 |
   | `obscuro` | −31 | [−138, +69] | 15-1-17 |
   | `msf_repair` | −34 | [−168, +97] | 16-0-19 |
   | `msf_heavy` | −35 | [−163, +83] | 15-0-21 |
   | `v8_sf2` | −247 | [−394, −132] | 5-3-26 |
   | `v8_sf_book2` | −299 | [−467, −186] | 3-3-27 |

   End reasons: king capturable 171, threefold repetition 5. Only 27–36 games per agent, so the
   middle of the table (`msf_mate` to `msf_heavy`) is not separated; the top three are above 0 at 95%.

2. **Mate-fix endgame tests (reported by the "Build Misty plus Stockfish combo" thread, 05:13 UTC
   Dec 8).** Against a perfect bare-king defender, the original `misty_sf` **drew all 6** KQ-vs-K
   and KR-vs-K games (repetition or 50-move rule). `msf_mate` **won 3 of the first 4** finished;
   one KR game hit the 50-move rule and one KQ game was lost. More endings were still running.
   Small sample: it shows the failure mode is real and the fix mostly works, not a rate.

3. **Arena (reported by the v7-review thread; details in
   `docs/results/2026-12-08-v7-review/v10/` on branch `v7-review-dec7`).** `misty_sf` uploaded
   ~11:31 PM ET Dec 7: **5 wins, 1 draw, 0 losses** against Shadow Strategy (1215, four games) and
   TA Baseline P (1227, two games); our rating 1098 afterwards. In 5 of 6 games it ended 5 to 15
   points of material ahead; one win by mate, two from unseen checks the opponent missed, one
   (tflmr8g6) from 4 points down. No losses to unseen checks, no crashes or timeouts, ~2 s per
   move, 149–188 s left at the end. **The draw is the mate-fix case:** R+B+B+N vs a bare king,
   17 points up, 3–4 possible boards; every move scored 1.000, so it shuffled the rook h7–g7
   into threefold repetition. Opponents were weak (1215–1227); this shows robustness, not strength.

4. **Speed (round-robin and arena reports):** under 1 s per move in the round-robin's early
   games, ~2 s per move on the arena, no timeouts.

5. **Liam's oracle-attacker test** (true-board opponent, `harness/oracle_agent.py`): `misty_sf`,
   `msf_king`, `msf_clock`, `msf_deep` and `msf_all` were queued on Azure (40 games each, seed 10)
   when this was written; results go in `docs/results/2026-12-08-round-robin/` on `roundrobin-dec7`.

## Consequences

- `misty_sf` replaces the particle belief with Misty's exact belief. It depends on the vendored
  GPL-3 Misty code and a prebuilt manylinux `fow_rust` (Linux only: it cannot run on the Windows
  laptop) plus a bundled Stockfish 19 binary; `scripts/package.sh` bundles Stockfish and a
  `build.sh` for `misty_sf*` / `msf_*` agents.
- Open: confirm the ablation with the full round-robin (more games per agent) and the oracle test;
  build the combined winner without heavy/repair; keep testing won endings.

## Addendum (Dec 8, 01:20 ET): second-round variants and standings

After the first ablation dropped `msf_heavy`, `msf_repair` and mate-only, the cloud session built
(commits 1bd61d5 … 7e477e8; it also merged `obscuro-dec7` up to ad46c7c):

| Agent | What it is |
|---|---|
| `msf_kcd` | king-first + clock (96 boards × 500 nodes, 90% of budget, worst 1/32) + deep (`max_nodes` 4000) + mate fix; king/hang safety over 512 boards in conversion; wide king veto |
| `msf_kcd_clock2` | `msf_kcd` with a bigger clock: 160 boards × 700 nodes, budget (remaining − 10) / 25 + 1.6 s, cap 6.5 s |
| `msf_kcd_wide` | `msf_kcd` with twice the boards at half the nodes (192 × 250) |
| `msf_kcd2` | `msf_kcd` + fog-of-war endings: underpromotions score 0.3; reaching K+R vs bare K scores 0.6 (KR vs K is not a forced win in fog of war; KQ and KRR vs K are) |
| `msf_cd` | clock + deep + mate fix + wide veto, **no king-first** |
| `msf_cd_tm` | `msf_cd` + time management: base (remaining − 20) / expected moves left + increment; ×0.3 when forced, up to ×2 when critical, up to 3× (12 s ceiling) while the top two moves are close; up to 256 boards |
| `msf_cd_deepnodes`, `_2t` | deep instead of wide at `msf_cd_tm`'s time: 32 boards × 4000 nodes (`max_nodes` 8000), 1 or 2 Stockfish threads |
| `hybrid_v1`, `hybrid_v1_m10` | Obscuro proposes, msf verifies (`bot/agents/hybrid_agent.py`); `_m10` uses a 0.10 margin |

**Standings, active pool, 01:20 ET** (round-robin session; raw games and tables on branch
`adr-dec8` in `docs/results/2026-12-08-roundrobin/`, ADR 0053):

| Bot | W-D-L | Games | Score |
|---|---|---|---|
| `msf_cd` | 23-1-12 | 36 | **65%** |
| `msf_clock` | 26-0-19 | 45 | 58% |
| `msf_kcd_wide` | 20-1-15 | 36 | 57% |
| `msf_king` | 26-1-21 | 48 | 55% |
| `msf_deep` | 21-0-19 | 40 | 52% |
| `msf_kcd` | 21-1-24 | 46 | 47% |
| `misty_sf` | 20-2-27 | 49 | 43% |
| `msf_kcd2` | 18-0-24 | 42 | 43% |
| `msf_kcd_clock2` | 13-0-26 | 39 | 33% |

Reading (unverified, small samples, roughly ±16 points at 36–49 games): clock + deep without the
king rule (`msf_cd`) leads; king-first helped alone in the first ablation but every king+clock+deep
build is below `msf_cd`, so **the proposed choice above changes to `msf_cd`** (no king-first),
pending more games and `msf_cd_tm` / `msf_cd_deepnodes`. `obscuro` was dropped from the active pool
at 22% (0.314 over its 102 games against `misty_sf` / `msf_*` in the raw file; one time forfeit;
out of memory at 10.4 million boards in the Azure oracle suite, so its belief needs a cap).
