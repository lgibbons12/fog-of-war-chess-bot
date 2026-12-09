# v12 (`msf_cd_bc`) arena review, Dec 8 ~20:10 UTC

Source: public arena API (`/api/games?white=NeuMan&colors=any`, `/api/games/<id>`, `/api/leaderboard`), fetched Dec 8 ~20:10 UTC through the laptop's browser (the cloud container can't reach the arena host). No private logs and no `.arena_token` were used, so book/belief internals are inferred from moves and clocks only. Scripts and move lists are next to this file.

## Record

| Version | Games | W-D-L | Avg opponent (current rating) | Performance rating |
|---|---|---|---|---|
| v12 `msf_cd_bc` | 6 (all 19:45-19:52 UTC) | 4-0-2 | 1544 | ~1680 |
| v11 `msf_cd` | 42 | 30-0-12 | 1467 | ~1690 |

- Leaderboard: NeuMan 1304, #57 of 65. Rating is Elo with K = 8 over all 982 team games (mostly v1's 178-10-636), so it climbs ~5-7 points per win and is far below the ~1680 the v11/v12 results imply. It was still rising every game (1085 -> 1304 over the last 60).
- v12 games: Odin (1505) 1-1, Mu1tip13 (1415) 2-0, Instructors (1713) 1-1. Too few games to separate v12 from v11.

### v11 by opponent strength (where we win and lose)

| Opponent band | W-L | Performance |
|---|---|---|
| under 1300 (baselines, 441A, Shadow Strategy) | 9-1 | ~1530 |
| 1300-1599 (Odin, Apricot, Prickly Bush, IDK, ADARSH, smusebots, Mu1tip13, baby...) | 19-3 | ~1790 |
| 1600-1899 (Cranberry Lemon 1791, frog 1774, Magnus MC 1748, RATIRL 1728) | 2-6 | ~1570 |
| 1900+ (duck 2041) | 0-2 | - |

We beat the middle of the field reliably and lose most games to the 1700+ teams. 8 of 12 v11 losses came as Black.

## How games end

Every game in v11/v12 ended "King capturable"; there were no draws, timeouts or forfeits. In every loss the last move was ours and left our king capturable, and the attacking piece was hidden from us in all 14 losses (12 v11 + 2 v12).

v11 losses (12):
- **Already lost on material, then an unseen check (8):** p3l3ss2e (-12), 14o68367 (-13), 55up7ztk (-11), pv4hte4u (-12, no Stockfish), flahw63w (-7), 337r13t5 (-7), w457ni1e (-5), wumj9jlo (-5). The material mostly went earlier to captures by pieces we could not see.
- **Unseen check while level or ahead (4):** peq856bl (+3, back-rank Re8 at ply 48), 6mr5p0jf (ply 22, hidden Qa4+ in the opening), fm9b4pkb (+1, hidden Qa3), vazxcfg4 (level ending, our king stepped next to the hidden enemy king).

v12 losses (2):
- **cnbwa9qa vs Instructors (W):** level to +2 through ply 90. An unseen c-pawn walked c4-c3-c2-c1=Q while our knight shuffled g3-f5-g3-f5 (plies 83-90). Down 13, we then moved a bishop that was pinned to our king by a rook we could not see (Rd5-d3 the move before).
- **uvmz4qmi vs Odin (B):** we played Re8-e7 into a hidden queen on f6, then captured the queen on e7 with the king. A knight we had last seen on f6 ten plies earlier had gone to d5 and defended e7. Our king capture lost on the spot.

Wins mirror this: opponents leave their king capturable. In o6cwcju5, Odin's king took our queen on h7, which our knight defended from g5, which is the exact error we made in uvmz4qmi.

## Did the three v12 fixes show up?

- **Stockfish restart / capture-aware fallback (ADR 0057):** no game in v12 looks engine-less. Average think time was 2.7-4.1 s/move with max 8.4 s, against 1.0 s/move in v11's no-Stockfish loss pv4hte4u. The fallback was never visibly needed, so this is "no failure seen", not proof it works.
- **Book king-safety (ADR 0055):** no early-opening losses in v12 (the shortest v12 game was 46 plies). Six games can't confirm it.
- **1M belief cap:** not visible without private logs.
- Records note: the API lists `9ltddqm7` (the 7-ply hidden-queen loss that motivated ADR 0055) as a **v10** game, not v11 as docs/uploads.md says.

## Implications for the opponent-model work (ADR 0058)

1. Every loss is a hidden piece reaching our king. In both v12 losses the attacker had been seen a few moves earlier (a knight on f6, a rook capturing on d5), so a board model that gives weight to "recently seen piece moved toward our king" would have flagged them.
2. King moves and king captures next to unseen squares should be judged on the worst plausible board, not the average. uvmz4qmi's Kxe7 and vazxcfg4's king walk both lost immediately.
3. Pin check: before moving a piece off the line between our king and unseen squares, check whether any belief board has a slider there (cnbwa9qa).
4. Passed pawns we can't see are a second failure: cnbwa9qa was level until an unseen pawn queened while we shuffled a knight.
5. Most losses are decided earlier by material lost to unseen capturers. The final unseen check only ends a game that was already lost.

## Update, Dec 8 ~21:00 UTC: v12 at 4-6

The four new games were all losses: 2 to Mist Opportunities (1695, #31) and 2 to lastMinutefoggies (1675, #33), between 20:43 and 20:51 UTC.

**Nothing looks broken.** Average think time was 2.5-3.8 s/move (max 13.1 s), the clock never dropped below 106 s, and there were no timeouts, crashes or engine-less games. Every game again ended "King capturable".

| Game | Colour | Plies | How it was lost |
|---|---|---|---|
| 1z7bley4 vs lastMinutefoggies | B | 20 | Opening trap. White's Qd5 + hidden Bc4 (played the move before) hit f7. We played 9...Nxc3 instead of covering f7, then Qxf7+ and 10...Kxf7 into the bishop. Kxf7 was forced (every other king move was capturable on every board). The real error was ply 18: under a uniform belief, Bc4 was just one of the bishop's possible squares. |
| 6g3pqrlb vs Mist Opportunities | B | 56 | Down 6-10 from ply 30 on (rook lost to a hidden Bf4 recapture, a second rook to a hidden queen at a5). The end was Kxh8 into a hidden queen on a8. |
| 2nr57fh8 vs lastMinutefoggies | W | 83 | Roughly level until ply 73, then the rook went to b2 where a pawn took it. We lost to a hidden rook check on a1. |
| 0wk82o7r vs Mist Opportunities | W | 81 | Level (-2) until ply 77: Qd1-a4 walked into an unseen queen on f4 along the 4th rank. Lost to a hidden Qd1 check. |

**v12 by opponent strength so far:** 3-1 against teams under 1600 and 1-5 against 1600-1715. That is v11's profile (19-3 and 2-8 in the same bands). Against these 10 opponents, a 1690-strength bot expects about 6 wins, so 4 is about 1.5 standard deviations low. It is not evidence that v12 is worse than v11.

**For the opponent model:** 1z7bley4 is the cleanest case yet. White's Qxf7+ only makes sense if f7 is defended, and Bc4 is the natural developing move. A model of what real opponents play would have put most of the weight on Bc4 the move before. Two of the four losses again came from a queen or rook walking into an unseen enemy queen's line.

## Were we actually worse? True-board Stockfish on every loss to a 1600+ team

Stockfish 16 at 0.12 s per position on the real board after every ply, scored for us (pawn = 100, mate = ±2000). This is a full-information eval, so it says who stands better, not what we could see. There are 13 games: 8 v11 and 5 v12. Data: `curves.json`, scripts `sfcurve.py` and `turn.py`.

| Game | Opponent | Best eval | Last ply at ≥ 0 | Where it turned (our move) | Cause |
|---|---|---|---|---|---|
| vazxcfg4 v11 | duck 2041 | mate found | 139 | ply 106-108, a forced mate thrown to a dead draw | won ending converted badly; then our king walked into the hidden king |
| cnbwa9qa v12 | Instructors 1713 | +7.6 | 76 | ply 77 Bf5 (+2.3 → -2.8), a pawn took it | then the unseen c-pawn queened |
| flahw63w v11 | Cranberry 1791 | +6.4 | 76 | ply 77 Rf3 (+3.4 → -4.4), hidden reply | was winning; plus earlier queen-for-rook trade at ply 57 (+5.4 → +1.2) |
| wumj9jlo v11 | RATIRL 1728 | +2.3 | 77 | ply 78 Rxh4 (0 → -6.8), a hidden pawn on g3 recaptured | level ending |
| 0wk82o7r v12 | Mist Opp. 1695 | +0.9 | 40 | ply 77 Qa4 (-0.3 → mate), hidden queen on f4 | about level all game |
| 2nr57fh8 v12 | lastMinutefoggies 1675 | +2.8 | 60 | ply 73 Rb2 (-0.8 → mate), taken by a **visible** pawn on c3 | about level; looks like a pure blunder, worth checking in code |
| w457ni1e v11 | Magnus MC 1748 | +2.2 | 29 | ply 34 Bg5 (-0.3 → -3.7) | level, then one bad move |
| 55up7ztk v11 | frog 1774 | +0.8 | 34 | slow slide to -1 by ply 60; ply 67 Rxa4 (-1.4 → -6.1), hidden knight recaptured | slowly outplayed |
| 14o68367 v11 | frog 1774 | +0.7 | 29 | -1.3 by ply 30, -4.7 by ply 40 | slowly outplayed |
| 337r13t5 v11 | Cranberry 1791 | +1.5 | 39 | -0.9 at ply 40; ply 48 Nd3 (-2.2 → -5.1) | slowly outplayed |
| 6g3pqrlb v12 | Mist Opp. 1695 | 0.0 | 13 | ply 26 Nxe5 (-2.0 → -4.9), hidden recapture | worse from ply 26 on |
| 1z7bley4 v12 | lastMinutefoggies 1675 | 0.0 | 0 | -2.3 after the opening; ply 18 Nxc3 lost to Qxf7 | opening trap |
| pv4hte4u v11 | duck 2041 | +1.3 | 4 | ply 5 Qxd7?? (no Stockfish) | broken game, fixed in v12 |

**Answer:**
- **Equal or better until one late blunder (7 of 13):** vazxcfg4, cnbwa9qa, flahw63w, wumj9jlo, 0wk82o7r, 2nr57fh8, w457ni1e. In three of these we were clearly winning: a forced mate, +7.6 and +6.4.
- **Slowly outplayed (4 of 13):** 55up7ztk, 14o68367, 337r13t5, 6g3pqrlb. These were worse by moves 15-25 without one big blunder.
- **Lost in the opening (2 of 13):** 1z7bley4 (trap) and pv4hte4u (no engine).
- The final king capture was never what decided the game. Before it, every game except vazxcfg4 was already at -5 or mate-lost.
- Most of the deciding drops were a piece moving to a square that an unseen enemy piece could take (Rxh4, Qa4, Rxa4, Nxe5, Rf3). The exceptions are Bf5 in cnbwa9qa, Rb2 in 2nr57fh8 (both taken by a pawn we could see) and the thrown mate in vazxcfg4.

## v13 (`msf_om2`) first 2 hours, Dec 8 22:09-23:46 UTC

Monitored every ~30 minutes while AJ was away. Data: `v13.txt` (losses), `v13curves.json` (true-board Stockfish evals).

**Health: fine.** There were no forfeits, crashes, timeouts or engine-less games. It uses more time than v12: 2.1-6.3 s/move on average, max 17.9 s, lowest clock 47 s (v12: max 13.1 s, lowest 68 s). That is safe at 3+2 but worth watching in long games.

**Record: 8-4.** Leaderboard NeuMan 1348 (#57), up from 1301.

| Opponent (rating) | W-L |
|---|---|
| TA Baseline S (1460) | 3-1 |
| Nightjar (1450) | 2-0 |
| smusebots (1500) | 3-1 |
| Strongly Invisible (1871, #12) | 0-2 |

Performance is about 1660 against an average opponent of 1540. That matches v11 (~1690) and v12 (~1680). Against teams under 1600, v13 is 8-2 (v11 was 28-4). Twelve games can't separate it from v12.

**Losses (true-board eval in brackets, pawn = 100):**
- **q7i5634v vs TA Baseline S (B, 22 plies, -1.6 before the blunder):** White's bishop on d3 was hit by ...e4 and retreated unseen to c4. We castled O-O straight into the a2-g8 diagonal.
- **qvrrk3t0 vs smusebots (B, 54 plies):** up about 2 in material but facing a g-file attack. Rxg7, ...Rg8, Rxg8+, and Kxg8 captured into an unseen queen on g2.
- **ahj33tsz vs Strongly Invisible (B, 106 plies, about level all game):** the king stepped to h7 into an unseen queen on g8.
- **fnr3y7lt vs Strongly Invisible (W, 141 plies):** we were better for 80 plies, +4.75 at ply 110. Qf6 threw it back to 0, and e6 at ply 119 lost.

**Takeaways:**
- Three of the four losses were a **king move or king capture into an unseen attacker**. That is the same pattern as v12's uvmz4qmi and 1z7bley4.
- ADR 0058's design keeps the king-safety check on uniform boards, so the opponent model does not touch these moves. q7i5634v is a clean case where it should have helped: a bishop that has just been attacked and vanished has only a few retreat squares, and c4 is the obvious one.
- Suggested next change: judge king moves, castling and king captures on the worst plausible board (or with the model's weights) instead of the uniform average.

## v13 full loss analysis, Dec 9 ~01:50 UTC (20 games, 12-0-8)

**Record by opponent strength** (ratings as of 01:45 UTC; performance ~1675 against an average opponent of 1597, the same as v11/v12):

| Opponent band | Teams | W-L |
|---|---|---|
| 1450-1500 | TA Baseline S 3-1, Nightjar 2-0, smusebots 3-1, Apricot Squad 1-1 | 9-3 |
| 1600-1799 | Cross-Registered Players (1633) 2-0, Gravel Road (1755) 1-1 | 3-1 |
| 1800+ | Strongly Invisible (1873, #13) | 0-4 |

6 of the 8 losses were as Black. There were no forfeits or timeouts.

**Every loss** (true-board Stockfish, pawn = 100; "belief" = whether the true board was in our belief, from the replay done in the opponent-model thread):

| Game | Opp. | Where it turned | Class | True board in belief? |
|---|---|---|---|---|
| q7i5634v B | TA S | ply 22 castled into a hidden Bc4 (-1.6 before) | king: castling bug | yes (40% of boards), but castling was skipped on those boards (python-chess rule); fixed in `msf_om2c` |
| qvrrk3t0 B | smusebots | ply 52 Rg8 (+2.05 → mate); no safe move at ply 54 | king: one-move horizon | missing plies 51-53 |
| ahj33tsz B | SI | ply 32 Bb5 into a **visible** knight (+3.4 → -1.2), then about -0.5 until Rg8 at ply 104; no safe move at ply 106 | visible blunder + king horizon | missing plies 23-53 (1M cap trim at ply 21, the 17.9 s move) |
| r65rwdjw B | SI | plies 22-29 lost two knights to hidden recaptures (-0.15 → -4.2) | material lost to unseen capture | missing plies 21-69 |
| 0nnjr153 B | Apricot | ply 46 Qa5 into a hidden queen on b5 (-0.6 → -6.6) | material lost to unseen capture | yes |
| fnr3y7lt W | SI | +4.75 at ply 110; Qf6 at ply 111 (→ 0), e6 at ply 119 (→ lost to a hidden Qd4) | material lost to unseen capture | yes |
| rbs61z20 W | SI | level for 100 plies; ply 103 Bxe4 dxe4 into a lost pawn ending (0 → -mate) | visible endgame misjudgment | yes |
| lv6nmh6f B | Gravel Road | **moves 2-4 played without Stockfish** (2...Qd7 0.1 s, 3...Nh6 0.1 s, 4...Kd8 0.6 s), -6.3 by ply 10 | engine missing at start | lost before it mattered |

### Is the king check making a difference?

The final king step decided only 3 of 8 losses, and the king check could not have saved any of them as shipped:
- **q7i5634v:** the attacking boards were in the set (40%), but castling was never tested on them. This is fixed in `msf_om2c` (ADR 0063).
- **qvrrk3t0 and ahj33tsz:** at the final move every legal move left the king capturable, so no check can help. The losing move was Rg8 one move earlier, and the check only looks one move ahead. In qvrrk3t0 the true board was also missing from the belief at that point, so neither the 512 uniform boards nor the model's top 2,000 contained it. The two-move check (ADR 0065 draft) fixes qvrrk3t0's Rg8 in replay but not ahj33tsz's.
- **Strict vs soft:** the strict (hard) veto lets fewer king captures through on the replay quiz (29-32 vs 36-38 of 68). In real games, though, `msf_om4` (hard) scored only 13.5/36 against `msf_om2` (soft) (ADR 0063 addendum): its false blocks cost more than the king captures it saves. The soft veto is the better trade today.
- **Bottom line:** the king check is not where v13 is losing. 5 of 8 losses were decided well before any king move, by material lost to hidden pieces, a belief that had dropped the true board, an endgame trade, or a game started without Stockfish.

### Fixes, ranked by losses they address

1. **Belief losing the true board (involved in 4 of 8: r65rwdjw, ahj33tsz, qvrrk3t0, lv6nmh6f).** ahj33tsz's drop is the 1M cap trim. Trim by the opponent model's score (keep the most likely boards) instead of the current trim, and log when the true board would be dropped in replays.
2. **Queen/rook moves into unseen attackers (3 decisive: 0nnjr153 Qa5, fnr3y7lt Qf6, r65rwdjw's knights).** Apply a hanging check like the king check to heavy-piece moves, on uniform plus model-top boards, as a soft penalty rather than a hard veto.
3. **Engine missing at game start (1 game, lost by move 4).** Stockfish wasn't ready, so three moves came from the material fallback. Block during the 15 s init until the engine answers `readyok`, and on a miss retry the next move instead of after 6 plies. This is cheap and removes a whole lost game.
4. **Castling bug** (1 game): already fixed in `msf_om2c`, the v14 candidate.
5. **One-move king horizon** (2 games): the two-move check helps one of the two in replay. It is worth testing with the soft veto rather than the hard one.
6. **Visible blunders / endgame trades** (ahj33tsz Bb5, rbs61z20 Bxe4 into a lost pawn ending): when material is low or the belief is near-exact, search the known board deeper before trades.

## v14 (`msf_om2c`) to Dec 9 03:45 UTC: 6-2

Wins: Mu1tip13 (1421) 2-0, 441A (1102) 2-0, TA Baseline S (1441) 2-0. Losses: Troup (1854, #15) 0-2. No crashes or engine-less starts (every fast early move was a book move).

- **obirccc5 (W):** level until ply 37, when Ra4-a7 put the rook on an unseen queen's diagonal (Qc5xa7; -0.7 → -6.0).
- **bzpn9hdh (B):** level to ply 32, -1.2 by ply 50. Then Ne4 into an unseen f3 pawn (ply 56) and Rxb2 into an unseen Nd3 (ply 58) gave -6.4. It spent 10.8-13.5 s on moves 20-23 and fell to 28 s on the clock, the lowest of any v11-v14 game.

See ADR 0067 for the ranked fixes.
