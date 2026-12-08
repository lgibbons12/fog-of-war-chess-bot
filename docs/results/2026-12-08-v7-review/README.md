# v7 arena review and candidate check (Dec 8, 2026)

**Question (AJ, via the project):** what are v7's (`hybrid_all_diag`, arena v7) main weaknesses on the real
arena, why didn't local wins transfer, and does each candidate fix them? Also reviews the first arena games
of `sf_all` (v9, `v9/`) and `misty_sf` (v10, `v10/`).

Machine: AJ's Windows laptop, shared with other threads' matches (think times are slower than the arena's).
Python 3.13 + chess 1.11.2. Obscuro runs in Docker (`fow-run`, 2 CPUs) because its Rust core is Linux-only.

## Data and commands

```sh
ARENA_TOKEN=... python scripts/fetch_private_logs.py --out arena-logs --version 7 --limit 300   # our stderr, 24 games
python docs/results/2026-12-08-v7-review/fetch_replays.py --version 7 --out data/arena-v7       # public replays
python -I docs/results/2026-12-08-v7-review/analyze_losses.py          # games.tsv, losses.jsonl, v7-games.txt
python -I docs/results/2026-12-08-v7-review/material_events.py data/arena-v7 > material_events.txt
# replay quiz (harness/replay_quiz.py, ADR 0031), last 10 of our moves, seed 0, run on each candidate's branch:
python -m harness.replay_quiz <agent> --games v7-games.txt --window 10 --workers 2 --out quiz
```

`arena-logs/` and `data/` are gitignored; `v7-games.txt` holds every move and think time, so the quiz reruns without them.

## 1. v7 on the arena: 9-0-15 (verified)

| Opponent (rating) | v7 |
|---|---|
| Czechmate (882) | 4-0 |
| baseline.py (1000) | 2-0 |
| TA Baseline P (1244) | 2-4 |
| bigbacknobigbrain (1385) | 1-1 |
| Nightjar (1487), IGM (1629), Surprise! (1771), HYPOTHERMIA (1796), Knight Vision (1965) | **0-9** |

Every game ended "King capturable". No timeouts or crashes: v7 finished every game with 129 to 179 s left (max move 10 s).

### How it loses (15 losses, `losses.jsonl`, `material_events.txt`)

1. **It bleeds material to pieces it can't see, then gets mated.** In the losses, 255 of 280 net points (91%)
   went to captures by a piece on a square v7 couldn't see just before its previous move: 48 captures of 3+ points
   in 15 games. Material at the end: median -15 (range -27 to +2). In the 9 wins, net loss to hidden pieces was 35.
2. **The final blow is an unseen check.** 11 of 15 losses: our king was already capturable on the true board
   before our last move, by a piece we couldn't see. In 9 of those 11 every move lost, so the mistake came earlier.
   The other 4 were king walks into a hidden attacker in lost endgames (down 15 to 27). The attacker was hidden in
   all 15. v7 logged p_loss = 0 for its final move in 7 of 15: none of its boards had the attacker.
3. **Aimless openings that weaken the king.** 9 of 24 games had 2+ king-side pawn pushes (f3, g4, h4, h5, g5) in
   the first 8 moves; 10 of 24 put a knight on the rim early (Na3, Nh3, Nh6). Short losses are textbook early
   mates: 1kxlrcov (Nh6-g8-h6 shuffle, then Bxf7 and Qf3, 12 plies), 11k8pihf (h4, g3, f3, g4, then Qg3, 21 plies),
   kby9cg1f (f3, g4, Ke2 walk). Assumed cause: Misty's search scores material only.
4. **Half its clock is unused:** about 2.4 s a move, ending with ~150 s.

### Why local wins didn't transfer (assumed, from the above)

Local yardsticks were our own bots and `baseline.py`, which neither hunt the king nor hide attacking pieces. The arena
teams above 1450 do exactly that: they open lines to our weakened king and give checks we can't see. v6 (0.787
locally) went 2-0-6 and v7 (0.711 vs v6 locally) beat only teams at or below 1385. A local score against v7 says
little about the arena: `sf_all` scored 0.95 against v7 locally and still lost the same way on the arena (`v9/`).

## 2. Replay quiz on the 15 losses (verified, seed 0, one seed only)

Each candidate gets v7's real observations and is asked for a move on every one of our plies; the last 10 are scored on
the true board. Only **6 of the 15** final positions had any safe move, so 6 is the ceiling for "losing move avoided".

| Agent (branch) | Losing move avoided (of 6 possible) | Earlier moves that hung 3+ fixed (of 33) | Changed moves made worse | Losses with an escape | Mean think |
|---|---|---|---|---|---|
| v7 control `hybrid_all_diag` | 2 | 10 | 13 | 9 | 2.6 s |
| `sf_all` (stockfish-belief-dec7) | 3 | **17** | 11 | 11 | 1.5 s |
| `hybrid_all_deep_book` (v8-hdfix) | **4** | 16 | **6** | 10 | 2.1 s |
| `hybrid_all_sf` (sf-leaf-dec7) | 2 | 14 | 13 | **12** | 2.2 s |
| `obscuro` (obscuro-dec7 fb3edcf) | did not finish: killed twice (see below) | | | | |

**Obscuro quiz failed on memory (verified):** run in Docker (`fow-run`, 2 CPUs) the quiz process reached 8.2 GiB RSS (`docker stats`) and was killed with no output after about an hour; a rerun on 7 losses with `--memory=6g` was killed with exit 137. The quiz replays whole games without a clock limit on belief size, so this may overstate arena use, but the arena allows 4 GiB: check `obscuro`'s peak memory on long, uncertain games before uploading it (unverified that the arena build hits it).

The v7 control repeats its own move only 10 of 15 times on the final ply, because its search depends on timing and the
laptop is busy. Differences of 1 or 2 are noise. Per-loss rows: `quiz/*.jsonl`.

What the quiz says:
- **Every candidate fixes about half of the earlier blunders** (14 to 17 of 33, against 10 for v7). None fixes the
  unseen-check endings: in 9 of 15 the position was already lost.
- **`sf_all` walks its king into capture in lost endgames.** In b2fzf5cy it chose Kb2-a1 into check six times where v7
  played a pawn move (7 "made worse" moves in that one game; `hybrid_all_sf` does the same). Assumed cause: sf_all
  scores "king left capturable" as 0, and a lost position also scores about 0 as a win probability, so it can't
  tell "lose now" from "lose slowly".
- `deep_book` changes the fewest moves for the worse.

## 3. Arena games of the next versions

- `sf_all` (v9): 3-3. Losses to Next (2064) twice and TA Baseline P once, all ending in unseen checks (2 of 3 had an
  escape it didn't take). Wins: Czechmate twice, plus a swindle over TA Baseline P from 15 points down. See `v9/README.md`.
- `misty_sf` (v10): 5-1-0 against Shadow Strategy (1215) and TA Baseline P (1227). Mostly earned, +5 to +15 material.
  It drew a +17 ending by threefold repetition. See `v10/README.md`.

## 4. Ways to improve each candidate

**All of them:**
- **Hidden-check override.** Use the possibility tracker (worst case) to ask whether a hidden piece could be giving check
  now. If so, and a move exists that is king-safe on every possible board, play it unless the alternative wins big.
  This would have saved sf_all's loss to TA Baseline P (Kg8 instead of Nxh5).
- **Remember squares last seen occupied.** An enemy piece seen on a square that is now hidden should stay in the
  safety check until evidence removes it. Most hidden captures were by pieces seen a few plies earlier, especially
  after tracker rebuilds.
- **Spend the clock.** Every version finishes with 150 to 190 s unused. Scale the per-move budget to about
  (clock - 20 s) / 25 moves.
- **Open safely.** Use a book or a king-safety term for the first 10 moves, against f3/g4/h4 and rim knights.

**`sf_all` / `v8_sf`:** give "king capturable" a value below any legal position (-1, or a hard filter) instead of 0. Use
more worst-case weight (0.5) for queen and rook moves. Score more boards with the spare time (16 at 300 nodes leaves
over 1 s a move unspent).

**`misty_sf` (and v2):** once winning, score by raw centipawns or mate distance instead of a win probability that
saturates at 1.0, and penalise repeated positions. With 3 or 4 boards left, play Stockfish's mating line directly.

**Obscuro rebuild:** fix the move-time outliers (24 s at |P| ~ 7k) and the same won-ending draws (upstream Misty
issue 9) before it can ship. Its exact Rust belief set is the one approach that can contain the hidden attacker, so
it is the best long-term answer to finding 1.

**`hybrid_all_sf` (sf-leaf):** same lost-endgame king walks as sf_all. Its leaves still come from v7's 256-board cap,
so the hidden attacker is often missing from the search.

**`deep_book`:** the safest move-by-move in the quiz, but its scoring is still material-only. Add a Stockfish or
king-safety leaf term before relying on it against strong teams.

## 5. Azure leftover run

`replays/azure/leftover-180444/` exists only in the sf-leaf worktree and is **empty**. The shard results of that run were
never downloaded, so there is nothing to include. AJ approved clearing the group on Dec 8; the sf-leaf thread did it.
