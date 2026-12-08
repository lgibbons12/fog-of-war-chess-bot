# sf_all (arena v9) first 4 rated games, Dec 8 2026 ~04:21 UTC

Fetched with `scripts/fetch_private_logs.py --limit 30` (our stderr) and `../fetch_replays.py --version 9`;
analysed with `../analyze_losses.py --replays data/arena-v9` and `../material_events.py data/arena-v9`.
Files: `games.tsv`, `losses.jsonl`, `v7-games.txt` (compact quiz format, despite the name).

| Game | Color | Opponent (rating) | Result | Plies | Our mean / max think | Clock at end |
|---|---|---|---|---|---|---|
| rboyypx8 | W | TA Baseline P (1241) | **W** | 40 | 1.05 / 1.8 s | 199 s |
| 3zgz6v4d | B | TA Baseline P (1241) | L | 68 | 1.66 / 4.1 s | 191 s |
| n0dyqpdi | W | Next (2064, #3) | L | 67 | 1.53 / 2.6 s | 196 s |
| mu5hpaj4 | B | Next (2064, #3) | L | 66 | 1.61 / 5.3 s | 193 s |

Findings (verified from replays and logs unless marked):

- **No crashes, no timeouts, no Stockfish errors.** The stderr has no `stockfish:` fallback lines in any game,
  only "particle tracker depleted" notes (3 to 5 a game). Assumed: the engine ran on the arena's Linux.
- **Same failure as v7.** All 3 losses end in an unseen check (knight Nf7, knight Nf5, rook Rc1). In 2 of the 3
  an escape existed (1 safe move of 8, 1 of 5) and the bot didn't take it, so its boards didn't contain the
  checking piece. 58 of 60 net points of material lost in the losses went to captures by pieces it couldn't see
  before its previous move (v7: 255 of 280).
- **New and better: openings.** Normal development and castling (Nf6, Nc6, e5, Be7, O-O / Nf3, Nc3, d4, e4),
  not v7's Na3/h4/g4/f3 openings that walked into early mates.
- **New problem: it uses about 1.6 s a move and finishes with more clock than it started with** (191 to 199 s of
  180 s + 2 s/move). v7 used about 2.4 s. Around 150 s per game are never spent.
- **Expected score.** At 1064 vs 1241 the Elo formula expects about 0.27 a game, vs 2064 about 0.003, so ~0.55 wins
  from these 4; 1 win is at or above expectation. Four games can't separate sf_all from v7.
