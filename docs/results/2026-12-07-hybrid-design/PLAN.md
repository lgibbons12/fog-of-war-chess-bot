# A stronger hybrid bot: design plan (Dec 7, 2026)

Written for AJ (and Liam and JJ). This is a plan, not code. Nothing in the repo was changed.

Labels: **verified** means measured in a run we saved; **assumed** means read from code or inferred; **guess** means an estimate nobody has measured yet.

## The short version

- Our two bots fail in opposite ways. **Misty** keeps its pieces but loses track of the board in about 60% of games and then plays nearly blind. **β 10** (the particle bot) never goes blind and dodges hidden checks well, but it leaves pieces where hidden enemy pieces can take them.
- AJ's "mixture of experts" idea is right in spirit. The practical version for Dec 11 is a **hand-built switchboard**, not a trained gate: each part of the bot does the job it is best at, every move.
  1. **Belief (what the board might look like):** Misty's exact list of boards while it is healthy, refilled from β 10's guessed boards when it runs low or empties. The bot never plays blind again.
  2. **King safety:** β 10's worst-case check runs on every move, before Misty searches. Moves that leave the king open to a hidden piece are removed first.
  3. **Move choice:** Misty's look-ahead search picks among the safe moves, with β 10's "chance of losing the king" as an extra penalty.
  4. **Clock:** spend about 3 to 4 times more time per move than now, and spend it on search, not on more guessed boards.
- Do it in four small steps, each tested before the next. The first two steps take hours and could be on the arena by the Dec 8 target. The refill is the biggest win and takes about a day.
- Not now: a trained gate, JJ's older `moe_bot` (needs Stockfish, not tested), 128 particles, and scouts on their own.

## Why we lose today (the evidence this plan is built on)

| | Misty | β 10 |
|---|---|---|
| Score vs hunter, 600 games | 0.593 ± 0.037 | 0.616 ± 0.035 (verified; no real difference) |
| Head to head, 600 games | 0.528 [0.49, 0.57] for Misty (verified; about even) | |
| Pieces lost for nothing by ply 60 | **15** points | 22 points (verified, seed 0) |
| Hidden checks escaped | 48% | **75%** (verified, seed 0) |
| Plays blind (board list empty) | 57–63% of games, from about ply 31 | never; it rebuilds its guesses |
| Think time per move | 0.55 s (max 1.9 s) | 0.04 s (max 0.2 s) |

- **Misty's blind phase is where it loses** (verified, correlation): it scored **0.97** in games where its list never emptied and **0.45** where it did. 96% of its losses came in those games.
- **Why the list empties** (assumed, from `bot/misty_belief.py` in PR 3): Misty keeps at most 256 exact boards. When there are more, it drops some at random. If the real board was dropped, a later observation rules out every board it kept, and the list is empty. The code then never refills it (`update` skips when `_worlds` is empty). β 10's tracker does the opposite: when its guesses collapse, it rebuilds them from "where could each enemy piece be".
- **On the arena, Misty v3 lost 4 of 8 games the same way:** a hidden rook or knight gave check, and Misty didn't respond although 2 to 4 safe moves existed. Three of those four came after its list had emptied (verified from replays).
- **Across the whole arena, the attacker was hidden from the loser in 95% of lost games**, and the top teams win by keeping material and waiting for the opponent to blunder into fog (verified, 10,551 games).
- **Both bots leave most of the clock unused.** Top teams think about 4 s per move. We finished every arena game with 195 s or more left (verified).

## What "mixture of experts" means here

A classic mixture of experts learns a "gate" that decides how much to trust each expert in each position. We have neither the time nor the training data to fit a gate well by Dec 11, and the two failure modes are easy to tell apart without learning:

- "Is Misty's board list healthy?" is a number we already have (how many boards are left).
- "Is my king possibly in check from a hidden piece?" is a yes/no our possibility tracker already answers.

So the gate is a few `if` statements. That is easy to test and explain in the paper. If there is time after Dec 11, a learned gate is a good "future work" section.

JJ already has a research bot called `moe_bot/` on main (Nov 17). It needs Stockfish, imports the transformer bot, and isn't a submittable package. Its own README says it hasn't been tested under the arena limits. **Not recommended for Dec 11**, but it's worth citing in the paper.

## The hybrid, part by part

### 1. Belief: Misty's list, refilled from particles

- Run β 10's particle tracker alongside Misty all game. It costs about 0.04 s per move (verified), so it's nearly free.
- **When Misty's list is empty**, rebuild it from the particle boards: take the distinct boards, most likely first, up to 64, and continue Misty's exact tracking from there.
- **When Misty's list is small** (say under 8 boards, or its last update hit the time limit), add particle boards that aren't already in it. This catches the case where the list is "alive" but has lost the true board.
- One detail to handle (assumed): Misty tracks repeated positions per board for draw rules. Refilled boards start with empty repetition counts, so the bot may misjudge a threefold draw once in a while. That's a small cost.

This is the biggest expected gain: it removes the blind phase that 96% of Misty's local losses come from. **Guess:** if refilled games score even halfway between 0.45 and 0.97, Misty's overall score rises by about 0.15.

### 2. King safety: a worst-case filter before the search

- Before Misty searches, drop every move that our possibility tracker says *could* leave the king capturable, if at least one move is clean. This is the "conservative" filter JJ already wrote in `harness/misty_guard_test.py::defend`. In JJ's replay test it fixed 4 of 9 king losses and caused none (verified by JJ).
- Also apply it in blind mode, and put it **before** the search instead of after it. Then Misty spends its time comparing safe moves instead of picking a move that gets vetoed.
- Add β 10's chance-of-losing-the-king, `p_loss`, as a penalty on each first move in the search (λ = 100, the value β 10 uses).

This targets the 58% of Misty's losses that come from ignoring a hidden check (verified, gauntlet), and all 4 of its arena losses.

### 3. Move choice: Misty's search, with one fix for hidden attackers

- Keep Misty's look-ahead. It's the reason Misty loses 15 points of material instead of 22.
- If search ever has no boards at all (should be rare after part 1), use β 10's ranking, not Misty's "visible pieces only" fallback.
- Optional: add a penalty for moving a piece to a square where a hidden piece could take it, estimated from the particles. This only matters for the β 10 fallback.

### 4. Clock: spend about 2 to 2.5 s per move, not 0.55 s

- Budget about 180 s + 2 s per move. A 60-move game gives about 5 s per move; a 150-move game gives about 3 s. Top teams use about 4 s.
- **Plan:** aim for about 2 s on a normal move and up to 5 s when the king is possibly threatened or the list was just refilled. Keep a 30 s safety reserve. Below 20 s, play fast (about 0.2 s).
- **Spend the time on search**, not on more guessed boards. Raise Misty's search boards (8 → 16) and its expansion limit (240 → about 600). The 128-particle test showed that more guesses alone bought nothing (paired Δ −0.012, verified).
- Misty's current `misty` agent stops at 2.4 s per move (the `max_seconds` cap). That explains its arena think times (assumed).
- The arena machine may be slower than ours. Earlier we measured about 10 times slower per move for the particle bot (assumed from Nov 29 timing). Use clock-based limits, never fixed counts, so a slow machine just searches less.

## What to build, ranked by gain per hour

| # | Change | Build time | Expected gain | Why |
|---|---|---|---|---|
| 1 | **Hidden-check filter in Misty**, applied before search and in blind mode | 2 h | medium-high | 58% of Misty's losses; all 4 arena losses. Code mostly exists. |
| 2 | **Test `misty_combined` vs `misty`** before re-uploading | 1 h of runs | unknown | JJ saw 0.81 vs 0.375 against v1, but on very few games, and our 600-game run had `misty` at about 0.69 vs v1 (verified). Its wider board list may empty less often, but it uses only 0.2 s per move. Test, don't assume. |
| 3 | **Refill Misty's list from particles** | 1 day | high (guess +0.10 to +0.15) | Removes the blind phase behind 96% of Misty's losses. |
| 4 | **`p_loss` penalty in Misty's search** | 3 h | small-medium | Uses particles to rank among moves the filter lets through. |
| 5 | **Spend the clock** (search boards 16, expansions about 600, 2 s target) | 2 h + a long test | unknown until tested | Only helps once 1 and 3 are in. Must show that more time wins games before shipping. |
| 4b | **Final rerank of Misty's top 3 moves** (or those within about a pawn of its best) by `p_loss` and the β 10 move prior. Added Dec 7 at AJ's suggestion; same shape as the approved top-K double check | 3 h + test | unknown | The prior's +14 points came on top of a weak ranking; it may add less on top of real search. It only breaks near-ties, so it can't overrule a clear material result. Test: Misty with the rerank vs Misty without it. |
| 4c | **Soft pre-filter by the move prior** (alternative to 4b, tested head to head against it): always keep captures, king escapes and moves out of attack, then keep only the top 10–15 other moves by the prior, so Misty searches deeper in the same time. A hard prior cut is not recommended, because the prior can't see material and would hide winning moves from the search. | 3 h + test | unknown | Typical positions have 30–40 legal moves, so search depth could roughly double (guess). |
| 6 | Hidden-hanging penalty for the β 10 fallback | half a day | small | Only used when the search has no boards. |

**Not now:** a trained gate; `moe_bot` (needs Stockfish); 128 particles (no gain, twice the time, ADR 0027); scouts on their own (better guesses but not better moves at λ = 100). Scouts could come back later as a source for refilling Misty's list, because they cover the hidden attackers Misty misses.

## Test plan

Same machine for every row of a comparison. 100 pairs × 3 seeds (600 games) per row unless noted. Opponents: `hunter` (our arena-style test bot), `particle_ev100_prior10` (β 10), and `misty` (what's on the arena now).

| Gate | Test | Pass if |
|---|---|---|
| A | Offline replay of our arena games with the filter (`misty_guard_test.py`) | Fewer king losses, no new ones |
| B | `misty_combined` vs `misty`, head to head and vs hunter | Better head to head, CI above 0.5 |
| C | Misty + filter vs `misty` | Score above 0.5, hidden-check escape rate up from 48% toward 75% |
| D | + refill vs C's winner | Score above 0.5; "blind" share of moves falls from about 40% to under 5% |
| E | + `p_loss` penalty vs D | Score at or above 0.5 (keep only if not worse) |
| F | Clock sweep: 0.5, 1, 2 s targets vs D/E | More time wins; worst move under 8 s; no clock losses |
| G | Package check (`scripts/check_package.sh`) and 20 games vs `baseline.py` through the real referee | 0 errors, 0 forfeits |

**Cost (assumed from today's runs):** 100 pairs of Misty games take about 16 minutes on 4 cores. At 2 s per move, games take about 4 times longer, so gate F takes about 1 hour per 100 pairs. Run gate F on AJ's laptop or with fewer pairs (50 × 2 seeds).

Each gate gets an ADR (Proposed) and a results folder, per AGENTS.md.

## Schedule to Dec 11

- **Dec 7 (today):** gates A and B (filter + `misty_combined` check). Build the filter.
- **Dec 8 (upload target):** gate C. If it passes, upload Misty + filter (plus `misty_combined` settings if B passed).
- **Dec 8–9:** build the refill (part 1) and the `p_loss` penalty; gates D and E.
- **Dec 10:** clock sweep (gate F), then package check (gate G). Upload.
- **Dec 11:** freeze by midday; watch the arena; only roll back, don't add features.

## Things to settle first

1. **Misty's code is JJ's (PR 3, not merged yet).** The hybrid builds on it. Either merge PR 3 first or build on JJ's branch. JJ should agree to the changes to `MistyAgent`.
2. **The repo rules say each step needs a spec Liam approves.** This plan is ready to become a "Step 5: hybrid" spec.
3. **What's on the arena now.** Think times suggest plain `misty` (assumed). Confirm with JJ from the uploaded zip's `run.sh`; PR 3's `run.sh` says `--agent misty` (verified).
4. **Licensing:** Misty is GPL-3.0. That's fine for the course; credit it in the paper.

## Note on the 128-particle and scout tests (for later)

- 128 particles: even head to head with 64 (0.503), paired Δ vs hunter −0.012, about twice the think time. Not adopted (ADR 0027 draft, `/mnt/project-files/step4b-b10-n128/`).
- Scouts: cut "attacker missing from every guess" from 227 to 111 on our 712 arena games, but the bot's own bad picks barely moved unless λ rose to 300 (583 → 473). The game test was stopped early (`/mnt/project-files/step4b-b10-n128-scouts/`, `/mnt/project-files/scouts/`).
- Revisit idea: use scouts as extra boards when refilling Misty's list.
