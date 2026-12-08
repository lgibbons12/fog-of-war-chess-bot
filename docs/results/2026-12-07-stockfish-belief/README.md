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
| Fixed 100 games, seed 8 | `python -m harness.resume_match <A> hybrid_all_diag --pairs 50 --seed 8 --replays replays/<A>_fixed/seed8` | in progress; partial at push: sf_top8 0.849 [0.714, 0.927] (43 games), sf_all 0.889 [0.719, 0.961] (27 games) |

Findings:
- **Verified:** both agents beat v7 in every run so far; SPRT (0.50 vs 0.60) accepted H1 after 20 pairs each. SPRT-stopped scores are biased upward; the fixed-length seed-8 runs are the unbiased estimate.
- **Verified:** time is safe: mean ~2.1 s/move, slowest move 7.1 s, lowest simulated clock 145 s (`clock_check.py`).
- **Verified:** Stockfish changes v7's move on 68% (`sf_top8`) / 76% (`sf_all`) of moves; median 13 / 6 boards per move.
- **Verified:** one Stockfish crash in an early seed-8 attempt (cause unknown; three-checker positions were ruled out). Since commit cd0547b the bot logs the FEN, restarts the engine and never crashes on it; no crashes since.
- **Verified:** after the background-thread start, `ready` arrives in ~1 s (one earlier measurement on the loaded laptop was 14.8 s, just under the 15 s limit).
- **Unverified:** behaviour on the arena's Linux machine (no Linux available locally); only v7 as an opponent.

Replays are under `replays/` (gitignored). ADR: [0040](../../adr/0040-stockfish-belief-scoring.md).
