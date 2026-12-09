# 0067. Rank the next fixes by where arena games are actually lost (v11-v14 review)

- **Status:** Accepted (analysis record; the fixes it ranks need their own ADRs)
- **Date:** 2026-12-09
- **Step:** Misty line / opponent model (ADRs 0055, 0057, 0058, 0062, 0063, 0065, 0066)
- **Decided by:** Claude Code (analysis), at AJ's request; fix order is a recommendation for AJ
- **Source:** public arena API (`/api/games`, `/api/games/<id>`, `/api/leaderboard`), fetched through the laptop browser; `docs/results/2026-12-09-arena-review/` (README = full review, move lists, `curves.json` / `v13curves.json` / `v14curves.json`, scripts `sfcurve.py`, `turn.py`, `an.py`, `swing.py`)

## Context

- Every upload since v11 performs around 1660-1690 Elo against its arena opponents. That is well above the leaderboard rating (K = 8 over all 1,000+ team games, with v1's 178-10-636 still weighing it down).
- The team needed to know where games are lost, not only the final move: AJ asked whether we were usually fine until a blunder, whether the king check helps, and what went wrong in v13 and v14.

## Method

- **Record by band:** W-L against opponents grouped by current leaderboard rating. Performance rating solved so expected score = actual score (**verified**, `perf.py`).
- **True-board eval:** Stockfish 16, 0.12 s per position, on the real board after every ply, from our side (pawn = 100, mate = ±2000) (**verified**, `sfcurve.py`). This is a full-information eval: it says who stands better, not what we could see.
- **Turning move:** our move with the biggest eval drop around the point after which the eval stays at or below -300 (`turn.py`). "Hidden" = the punishing piece was not visible in our observation before the move (referee `observation()`).
- **Health:** think time per move from the clock frames, lowest clock, and fast early non-book moves (a sign Stockfish was missing).
- **Belief membership** (true board in the belief or not) comes from the opponent-model thread's belief replay of all 20 v13 games (**verified there**, not re-run here).

## Findings

**1. Record (all games end "King capturable"; no draws, timeouts or forfeits in v11-v14).**

| Version | W-L | Performance | Below 1600 | 1600-1799 | 1800+ |
|---|---|---|---|---|---|
| v11 `msf_cd` | 30-12 | ~1690 | 28-4 | 2-6 | 0-2 (duck 2041) |
| v12 `msf_cd_bc` | 4-6 | ~1680 | 3-1 | 1-5 | - |
| v13 `msf_om2` | 12-8 | ~1675 | 9-3 | 3-1 | 0-4 (Strongly Invisible 1873) |
| v14 `msf_om2c` (to 03:45 UTC Dec 9) | 6-2 | - | 6-0 | - | 0-2 (Troup 1854) |

We beat the middle of the field reliably and lose to the top-15 teams. Black loses more often: 8 of 12 v11 losses and 6 of 8 v13 losses.

**2. We are usually not lost before the blunder.** Of 13 v11/v12 losses to 1600+ teams, 7 were level or better until one late move (3 clearly winning: a forced mate, +7.6 and +6.4). 4 were slow slides and 2 were lost in the opening (**verified**, `curves.json`). The final king capture never decided a game except one won ending thrown into a draw.

**3. v13 losses (8):**

| Class | Games |
|---|---|
| Material lost to an unseen capture (queen/rook/knights walking into hidden pieces) | 3: 0nnjr153 Qa5, fnr3y7lt Qf6 from +4.75, r65rwdjw knights |
| King move | 3: q7i5634v castling bug; qvrrk3t0 and ahj33tsz had no safe move at the end, and the real error was Rg8 one move earlier |
| Visible endgame misjudgment | 1: rbs61z20 Bxe4 into a lost pawn ending |
| Stockfish missing at start | 1: lv6nmh6f, moves 2-4 played by the material fallback in 0.1-0.6 s, -6.3 by ply 10 |

The true board was missing from the belief in 4 of 8 losses and in none of the 12 wins (opponent-model thread replay). ahj33tsz lost it to the 1M cap trim (the 17.9 s move).

**4. The king check is not the bottleneck.** In the 3 king-move losses, the check was blind to castling (fixed in `msf_om2c`), or no safe move existed. In qvrrk3t0 the true board wasn't even in the belief. The hard veto lets fewer king captures through on replay items (29-32 vs 36-38 of 68), but lost 13.5/36 to the soft veto in play (ADR 0063 addendum).

**5. v14 losses (2, both to Troup 1854):**
- obirccc5 (W): level until ply 37, when Ra4-a7 put the rook on the diagonal of an unseen queen on c5 (-0.7 → -6.0).
- bzpn9hdh (B): level (-0.3) to ply 32, slid to -1.2 by ply 50, then ply 56 Ne4 into an unseen pawn on f3 and ply 58 Rxb2 into an unseen knight on d3 (-6.4).
- Health: no crash or engine-less start. bzpn9hdh used 10.8-13.5 s on moves 20-23 and fell to 28 s on the clock (lowest of any v11-v14 game). It didn't time out, but this is the thinnest margin yet.

## Decision (fix order, by losses each addresses)

1. **Keep the true board in the belief:** trim the 1M cap by opponent-model score instead of the current trim, and log dropped-true-board events in replays. 4 of 8 v13 losses. **Shipped:** the model-scored trim is recorded in ADR 0066 and is in the v15 candidate.
2. **Soft hanging check for queen/rook moves** on uniform + model-top boards, the same form as the soft king veto. 3 v13 losses plus obirccc5 and bzpn9hdh in v14.
3. **Stockfish ready before move 1:** block during the 15 s init until `readyok`; on a miss, retry on the next move, not after 6 plies. 1 v13 loss, and cheap.
4. **Castling under arena rules:** done (`msf_om2c`, ADR 0063).
5. **Two-move king check with the soft veto:** fixes 1 of 2 horizon losses in replay (ADR 0063 addendum).
6. **Clock guard:** cap a single move at ~8 s when the clock is under 60 s (bzpn9hdh reached 28 s).

## Alternatives considered

- **Tighten the king check (hard veto):** lowers king captures on replay items but loses games in play (13.5/36). Rejected for now.
- **Keep testing only on our own round-robin:** our bots don't play like the 1800+ teams that beat us. The arena games are the only sample of those opponents.

## Consequences

- Each fix needs its own replay test plus head-to-head match before upload (ADR 0045 ranking).
- Samples are small: 8 v13 losses and 2 v14 losses. Rankings by count are indicative, not significant.
- `docs/uploads.md` should note that game `9ltddqm7` (ADR 0055's motivating loss) is a v10 game per the API, not v11.
