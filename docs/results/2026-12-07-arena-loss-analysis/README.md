# Why we lose on the arena: every NeuMan v3 loss (Dec 7, 2026)

> The `data/` folder (arena game records, per-game rows) is not committed; it stays in the project's shared folder. `scripts/analyze.py` is the analysis script.

Asked for by AJ on Dec 7 at about 12:53 PM ET. Data pulled at about 1 PM ET from the arena's public API (`/api/games`, `/api/games/{id}`, `/api/leaderboard`), read through AJ's desktop browser because the cloud can't reach the arena.

Labels: **verified** means computed from the replays with the referee's own rules; **assumed** means inferred from reading code or from timing.

## The short version

- **v3 (JJ's Misty) has played 54 games: 13 wins, 2 draws, 39 losses. β 10 has not played yet** (no v4 games in the archive). Against teams rated below 1250 we're 13-0-7. Against everyone rated 1250 or higher we're **0-2-32**.
- **Almost every loss happens after Misty "goes blind."** Misty keeps a list of possible boards. On the arena that list empties at a median of ply 25, and then Misty plays the rest of the game with a simple rule that only looks at the pieces it can see. **34 of 39 losses were decided while blind.** Games where Misty went blind scored 0.17; games where it never did scored 0.58. (Verified from move times: thinking drops to 0.0 s and stays there. Assumed that this means the board list is empty, because it's the only path in the code that does that.)
- **The blind rule makes three specific mistakes, and they are how we lose:**
  1. **It ignores checks from pieces it can't see.** 23 losses (59%). In 22 of them a safe move existed, usually only 1 to 3 of them.
  2. **It grabs material with its queen and rooks without knowing what's guarding the square.** Our queen was taken right after it moved 39 times, in 28 of our 39 losses. 32 of those happened while blind, and every capturer was hidden. Most often the queen took a pawn (16) or a knight or bishop (11).
  3. **It walks the king or unblocks it into hidden pieces** when there were many safe moves (13 losses, median 14 safe moves).
- **Nobody beat us with a clever plan.** Every one of the 39 finishing attackers was hidden from us. The finishers were queen 17, rook 13, knight 7 and bishop 2. Only 2 losses were real traps with no safe move.
- **We also use far less time than the opponents.** We think 1.1 s per move on average and about 0 s while blind. Opponents rated over 1250 average 3 to 4 s.

## How the 39 losses ended (verified)

| How we lost | Losses | Blind at the time | Safe moves available (median) |
|---|---:|---:|---:|
| Ignored a check from a hidden piece | 23 | 20 | 2 |
| Walked the king into a hidden attacker | 9 | 7 | 14 |
| Moved a piece that was shielding the king | 4 | 4 | 18 |
| King captured the visible checker, but a hidden piece guarded that square | 3 | 3 | 1 |
| **Total** | **39** | **34** | 37 of 39 had at least one safe move |

- All 39 ended with "king capturable." There were no timeouts and no crashes.
- Over all 54 games, we faced 33 checks from hidden pieces and escaped only **10 (30%)**. We escaped 22 of 25 visible checks. Locally, Misty escaped about 50% of hidden checks and β 10 escaped 72–79%.

## By opponent strength (verified)

| Opponent rating | Games | W-D-L | Material at ply 40 (avg) | Pieces lost for nothing by ply 60 | Blind from ply (median) | Opponent think per move |
|---|---:|---|---:|---:|---:|---:|
| below 1250 (Bit Gambit, Czechmate, baseline.py, 441A, TA Baseline P) | 20 | 13-0-7 | +4.3 | 12.6 | 49 | 0.5 s |
| 1250–1500 (Shadow Strategy, TA Baseline A, Beyond Visibility, Apricot Squad, Prickly Bush, Odin) | 20 | 0-2-18 | −4.5 | 15.1 | 26 | 3.9 s |
| 1500+ (Unicorns, smusebots, baby there's no plane, IDK, minseok, Fogbreakers, Instructors) | 14 | 0-0-14 | −7.6 | 17.5 | 28 | 3.1 s |

- **Against weak teams, Misty stays sighted longer** (median ply 49) and wins on material. **Against stronger teams it goes blind by about ply 26**, starts losing material, and then misses a hidden check. (Assumed: stronger opponents play less predictable moves, so Misty's capped 256-board list loses the true board sooner.)
- **The 5 losses where Misty was never blind** were all against teams rated 1300 or higher: Apricot Squad in 4 plies, baby there's no plane in 17, TA Baseline A in 46, Prickly Bush in 53, and minseok in 72. Three of the five were ignored hidden checks. So even Misty's full search doesn't put king safety first. Its "can my king be taken?" filter only looks at visible pieces.

## Why the blind mode plays this way (assumed, from reading `bot/agents/misty_agent.py` on PR 3)

When the board list is empty, Misty plays `roots[0]`. That is the first move after sorting by:

1. whether a **visible** piece can take the king;
2. the highest **visible** material gain;
3. the fewest exposed squares;
4. **alphabetical order of the move text.**

That explains everything above:

- It can't see hidden checkers, so it ignores them.
- It loves captures, so its queen takes a pawn that a hidden piece is guarding.
- The alphabetical tie-break gives the odd rook and knight shuffles (`a1a2 a2a1`, `b1a3 a3b1`). We counted 89 shuffle moves across 11 games. They waste moves and caused both draws (threefold repetition).

## Material (verified)

- Pieces lost for nothing by ply 60 averaged 16.3 per game in losses and 10.2 in wins. Earlier field figures for comparison: top teams 9–11, v1 28.
- **88%** of that material was a piece we had just moved onto a square where a hidden enemy piece took it on the very next move.
- Material at ply 20 is about even in losses (−0.9). The damage comes between plies 20 and 40 (−4.7 by ply 40), which is exactly when blind mode takes over.

## Every loss

"Material at ply 40" is our material minus theirs (pawn 1, knight and bishop 3, rook 5, queen 9). It's the final value for games shorter than 40 plies.

| Game | Opponent (rating) | Color | Plies | How we lost | Finished by | Safe moves we had | Blind from ply | Material at ply 40 |
|---|---|---|---:|---|---|---:|---:|---:|
| rq7mmv99 | 441A (1129) | Black | 66 | Ignored hidden check | rook (hidden) | 2 of 18 | 64 | +14 |
| yeeym71r | 441A (1129) | White | 103 | King took the checker; a hidden piece guarded it | rook (hidden) | 4 of 10 | 67 | +6 |
| 7z3a9dws | 441A (1129) | Black | 66 | Ignored hidden check | rook (hidden) | 3 of 22 | 50 | +1 |
| 52tpaytz | 441A (1129) | White | 57 | Ignored hidden check | knight (hidden) | 2 of 15 | 15 | -2 |
| 4w0p4x0k | TA Baseline P (1237) | Black | 60 | Moved a piece that was shielding the king | rook (hidden) | 10 of 16 | 30 | -11 |
| 83g2tgl2 | Beyond Visibility (1384) | White | 65 | Walked king into hidden attack | queen (hidden) | 18 of 23 | 29 | -6 |
| 56fzxr61 | TA Baseline A (1305) | White | 29 | Ignored hidden check | knight (hidden) | 3 of 22 | 25 | -11 |
| 7n9oyujn | TA Baseline A (1305) | Black | 46 | Ignored hidden check | knight (hidden) | 3 of 16 | never | -11 |
| 3m2ycgb5 | minseok and friends (1639) | White | 41 | Ignored hidden check | queen (hidden) | 1 of 18 | 21 | -13 |
| sbz2m0be | minseok and friends (1639) | Black | 72 | Walked king into hidden attack | rook (hidden) | 22 of 26 | never | +0 |
| zuevbsb3 | Prickly Bush (1426) | Black | 32 | Walked king into hidden attack | bishop (hidden) | 18 of 20 | 16 | -12 |
| eph4nzwv | baby there's no plane (1543) | White | 17 | Ignored hidden check | queen (hidden) | 2 of 23 | never | -2 |
| 2cp4uyn4 | baby there's no plane (1543) | Black | 54 | Ignored hidden check | rook (hidden) | 1 of 20 | 32 | +1 |
| aupdr89e | Beyond Visibility (1384) | Black | 52 | Ignored hidden check | knight (hidden) | 1 of 9 | 32 | -14 |
| 7njz5nfp | Beyond Visibility (1384) | White | 67 | Ignored hidden check | queen (hidden) | 1 of 18 | 19 | -1 |
| pjhix6p5 | Prickly Bush (1426) | White | 53 | Walked king into hidden attack | rook (hidden) | 35 of 38 | never | +2 |
| ibcucap9 | Prickly Bush (1426) | Black | 84 | King took the checker; a hidden piece guarded it | knight (hidden) | 1 of 18 | 18 | +0 |
| j8cj9k0j | smusebots (1525) | Black | 36 | Ignored hidden check | rook (hidden) | 1 of 18 | 8 | -15 |
| w2e5hsps | smusebots (1525) | White | 47 | Ignored hidden check | queen (hidden) | 5 of 14 | 27 | -9 |
| c2d9e2d2 | Unicorns (1515) | Black | 76 | Walked king into hidden attack | queen (hidden) | 9 of 13 | 32 | -4 |
| e259p9uf | Unicorns (1515) | White | 139 | Ignored hidden check | queen (hidden) | 3 of 17 | 29 | -8 |
| wy84q3xl | Odin (1486) | Black | 18 | Moved a piece that was shielding the king | queen (hidden) | 25 of 26 | 14 | -1 |
| 56avf21n | Odin (1486) | White | 45 | Ignored hidden check | queen (hidden) | 1 of 14 | 21 | -5 |
| aw0pn5nl | Prickly Bush (1426) | Black | 48 | Walked king into hidden attack | rook (hidden) | 11 of 13 | 28 | +4 |
| j6hfdt4p | Prickly Bush (1426) | White | 61 | Walked king into hidden attack | queen (hidden) | 11 of 13 | 27 | -5 |
| on4qx4d2 | Fogbreakers (1653) | Black | 30 | Moved a piece that was shielding the king | queen (hidden) | 16 of 26 | 18 | -4 |
| 9erbu945 | Fogbreakers (1653) | White | 75 | Ignored hidden check | knight (hidden) | 2 of 13 | 59 | +0 |
| eescqd8g | IDK (1550) | White | 55 | Ignored hidden check | rook (hidden) | 2 of 15 | 33 | -6 |
| olf9etvg | IDK (1550) | Black | 46 | Ignored hidden check | queen (hidden) | 2 of 14 | 24 | -15 |
| r6gxmqxm | baseline.py (1000) | Black | 54 | Ignored hidden check | rook (hidden) | 2 of 6 | 10 | +2 |
| az8k8w02 | Apricot Squad (1397) | Black | 4 | Ignored hidden check | queen (hidden) | 6 of 29 | never | +1 |
| iy9281qb | Apricot Squad (1397) | White | 23 | Moved a piece that was shielding the king | bishop (hidden) | 20 of 25 | 21 | -2 |
| xdys6hb9 | TA Baseline P (1237) | White | 41 | Walked king into hidden attack | rook (hidden) | 14 of 17 | 23 | +0 |
| y7utqkpo | Shadow Strategy (1252) | Black | 56 | Ignored hidden check | rook (hidden) | 0 of 19 | 18 | -1 |
| tvud2gaw | Shadow Strategy (1252) | White | 77 | Walked king into hidden attack | queen (hidden) | 13 of 15 | 33 | -12 |
| 5qlvq0nb | Odin (1486) | White | 31 | King took the checker; a hidden piece guarded it | knight (hidden) | 0 of 18 | 19 | -5 |
| ehg9ir86 | Odin (1486) | Black | 52 | Ignored hidden check | queen (hidden) | 4 of 15 | 26 | -7 |
| cael34wf | Instructors (1657) | Black | 34 | Ignored hidden check | queen (hidden) | 1 of 15 | 10 | -24 |
| 8zv9x2ho | Instructors (1657) | White | 51 | Ignored hidden check | queen (hidden) | 1 of 13 | 15 | -8 |

## Fix ideas to brainstorm, ranked by expected gain for the effort

1. **Never play blind (biggest lever; already in progress).** The belief-refill thread rebuilds Misty's board list from β 10's particles. Evidence: 34 of 39 losses were blind, and blind games scored 0.17 against 0.58. A cheaper stopgap if the refill slips: when the list is empty, pick the move with β 10's ranking (worst-case king veto, then lowest chance of losing the king, then material) instead of `roots[0]`.
2. **Stop heavy pieces from grabbing guarded material.** This is small. When the queen or a rook captures, require that the target is worth at least as much as our piece, or that our particles say the square is very likely unguarded. It targets 39 queen losses (in 28 of 39 losses) and 26 rook losses. It helps in blind mode and in search mode alike.
3. **Treat hidden checks as likely.** This is medium effort. After every opponent move, use the particles to estimate the chance that our king is attacked. If that chance isn't tiny, pick among the moves that lower it (the "lowest p_loss when nothing is clean" rule from the hybrid test). It targets 23 losses, 22 of which had a safe move. β 10 already escapes 72–79% of hidden checks locally; Misty escapes about 30% on the arena.
4. **Don't move the king, or unblock it, without a reason.** This is small. Add a penalty for non-castling king moves and for moving a piece off the line between our king and a square that could hold a hidden enemy queen or rook, unless we're in check. It targets 13 losses with a median of 14 safe moves, so the fix rarely costs anything.
5. **Spend the clock.** This is small, but only after 1 to 3. We end games with about 200 s left; opponents use 3 to 4 s per move. More time only helps a bot that is still searching.
6. **Break ties randomly (or by a cheap score), not alphabetically.** This is tiny. It removes the `a1a2 a2a1` shuffles and the threefold draws they caused.

**What to watch when β 10 (v4) plays:** β 10 has no blind mode, so it should do better on #1 and #3. But locally it loses more material for nothing (about 22 per game vs Misty's 15), so #2 matters even more for it. Re-run `scripts/analyze.py` once it has 20 or more games.

## Files

- `data/v3-games-part*.txt`: one line per game (id | time UTC | our color | opponent | opponent version | result | reason | UCI moves | think times per ply in tenths of a second, both sides).
- `data/ratings.json`: leaderboard ratings at pull time.
- `data/per-game-rows.jsonl`: one row per game with every number above.
- `data/heavy-piece-blunders.json`: each queen or rook taken right after moving.
- `scripts/analyze.py`: rebuilds `per-game-rows.jsonl`. Run `python scripts/analyze.py out.jsonl` with `REPO` pointing at a checkout that has `referee.py` and with `chess==1.11.2` installed.
