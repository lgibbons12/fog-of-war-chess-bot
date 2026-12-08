# Stockfish-scored belief boards vs v7 (2026-12-07)

`sf_all` and `sf_top8` (`bot/agents/stockfish_agent.py`): v7 (`hybrid_all`) unchanged up to its final
pick, then Stockfish 19 (bundled Linux binary, 1 thread, node-limited) scores candidate moves on up to
16 particle boards sampled by weight. Score = 0.7 x weighted mean + 0.3 x worst board of the win
probability after the move (king capture = 1, king left capturable = 0). `sf_all` scores every
filtered root (300 nodes/eval, Misty gets 30% of the budget); `sf_top8` scores Misty's top 8 (500 nodes,
50%).

Machine: AJ's Windows laptop (12 threads, shared with other matches, ~99% CPU load), Windows build of the
same Stockfish 19. In-process harness, 180 s + 2 s budgets, 1000-ply cap. Azure had no free quota.

| Run | Command | Result (A = Stockfish agent) |
|---|---|---|
| SPRT, seed 7 | `python -m harness.cli sf_top8 hybrid_all_diag --pairs 100 --seed 7 --workers 4 --stop sprt --min-pairs 20` | 0.800 [0.652, 0.895], 40 games, W/D/L 32/0/8 (`sf_top8_vs_v7.txt`) |
| SPRT, seed 7 | same with `sf_all`, `--workers 3` | 0.950 [0.835, 0.986], 40 games, W/D/L 38/0/2 (`sf_all_vs_v7.txt`) |
| Fixed 100 games, seed 8 | `python -m harness.resume_match <A> hybrid_all_diag --pairs 50 --seed 8 --replays replays/<A>_fixed/seed8` | **sf_all 0.880 [0.802, 0.930]**, W/D/L 87/2/11; sf_top8 0.845 [0.761, 0.903], W/D/L 84/1/15 (100 games each; `*_fixed50.txt`, `*_seed8.jsonl`) |

Findings:
- **Verified:** both agents beat v7 in every run so far; SPRT (0.50 vs 0.60) accepted H1 after 20 pairs each. SPRT-stopped scores are biased upward; the fixed-length seed-8 runs are the unbiased estimate.
- **Verified:** fixed 100-game runs (seed 8): sf_all 0.880 [0.802, 0.930], sf_top8 0.845 [0.761, 0.903]. Caveats: the seed-8 runs were interrupted and finished with `harness.resume_match`; an orphaned copy of the sf_top8 run also kept going and reported 0.875 over its own 100 games in the same replay folder. 5 games include multi-minute stalls from the laptop sleeping (excluded from the clock check; lowest clock otherwise 110 s / 70 s).
- **Verified:** time is safe: mean ~2.1 s/move, slowest move 7.1 s, lowest simulated clock 145 s (`clock_check.py`).
- **Verified:** Stockfish changes v7's move on 68% (`sf_top8`) / 76% (`sf_all`) of moves; median 13 / 6 boards per move.
- **Verified:** one Stockfish crash in an early seed-8 attempt (cause unknown; three-checker positions were ruled out). Since commit cd0547b the bot logs the FEN, restarts the engine and never crashes on it; no crashes since.
- **Verified:** after the background-thread start, `ready` arrives in ~1 s (one earlier measurement on the loaded laptop was 14.8 s, just under the 15 s limit).
- **Unverified:** behaviour on the arena's Linux machine (no Linux available locally); only v7 as an opponent.

Replays are under `replays/` (gitignored). ADR: [0040](../../adr/0040-stockfish-belief-scoring.md).

## v8_sf and v8_sf_book (Dec 8)

`sf_all` rebuilt on the live arena v7 settings (top-up recovery, `live=True`), plus fixes from the v7
arena review (sf_all left ~150-199 s unused and lost to unseen checks): spend the spare clock
(0.9 x inc + (clock - 30 s) / 30, cap 4 s, 5 s after a rebuild), up to 32 boards, a hidden-checker
penalty (1.0 x king-loss probability over all particles + 0.05 per exposed hidden square), 0.5 mean +
0.5 worst for queen and rook moves, and a hidden-check override (if a hidden piece could be checking
us, play the best fully king-safe move unless the best move is > 0.25 better). `v8_sf_book` adds the v8
opening book (`bot/opening_book.py`), no hidden-danger penalty, no deep search. Not done: treating a
square last seen with an enemy piece as still possibly occupied (review item 3).

Timing (verified, 5 smoke games on the loaded laptop): Stockfish loop ends within its deadline
(median 0.1 s spare), median 13-15 boards a move, lowest clock 131 s. A first version overspent
(~6 s a move, clock down to 28 s) because every candidate's penalty swept all particles; penalties are
now computed by exact branch-and-bound (median one sweep a move). Strength vs v7: not yet measured;
they join the round-robin.
