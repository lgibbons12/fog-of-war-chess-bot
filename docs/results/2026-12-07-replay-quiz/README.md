# Replay quizzes on our arena losses (Dec 7, 2026)

Asked for by AJ on Dec 7 at about 2:55 PM ET. Thread: "Build replay quizzes and faster tests".

## What it is

A test that needs **no games**. For each of our 39 arena losses with Misty (v3), the quiz feeds a bot exactly the observations we got in that game and asks what it would play on **our last 5 moves**: the losing move and the 4 before it. After each answer it is told what we really played, so what it "knows" always follows the real game. Where it picks something different, both moves are checked against the true board (which only the test sees):

- **King**: can the opponent take our king right away?
- **Hang**: how much material can the opponent win with one capture, counting our recapture (pawn 1, knight/bishop 3, rook 5, queen 9)? "Hung 3+" means a piece or more for nothing.
- **Queen**: can our queen be taken for profit?

The score block:

- **Losing moves avoided**: on the final move, the bot picks a move that keeps the king safe.
- **Bad earlier moves fixed**: earlier moves that really hung 3+ points, where the bot's move keeps the king safe and hangs less.
- **Earlier moves made worse**: the bot's different move loses the king or hangs 3+ more than what we played.
- **Losses with an escape**: losing move avoided, or at least one bad earlier move fixed.

Takes about 4 to 6 minutes per bot on a 4-core cloud box (it replays the whole game so the bot's beliefs are built the same way as in a real game).

## How to run it

From a checkout that has the bot (for example the hybrid merge in `../hybrid-design/code/README.md`), copy `replay_quiz.py` into `harness/` (or apply `code/early-stop-and-replay-quiz.diff` with `git apply`), then (the learned-rebuild agent also needs `bot/data/rebuild_prior.json` from `../rebuild-prior/data/`):

```sh
D=/mnt/project-files/arena-loss-analysis/data
.venv/bin/python -m harness.replay_quiz AGENT --games $D/v3-games-part1.txt $D/v3-games-part2.txt --workers 4 --out /mnt/project-files/replay-quiz/runs
```

Options: `--window N` (how many of our last moves; default 5), `--seed 0 1 2` (several seeds; Misty-style bots depend on the seed and machine speed), `--ids ID ...` (only some games). Several bots in a row: `queue.sh AGENT1 AGENT2 ...` from the repo root. Results: `runs/<agent>_seed<S>.txt` (score block) and `.jsonl` (every quizzed move). Any other arena game list in the same one-line-per-game format works too (for example β 10's games once fetched).

## Results (verified; seed 0, 39 Misty v3 losses, 4-core cloud box)

| Bot | Losing moves avoided | Same losing move as the arena | Bad earlier moves fixed | Earlier moves made worse | Losses with an escape | Think (mean / max) |
|---|---:|---:|---:|---:|---:|---|
| `misty` (control: the arena bot itself) | 4/39 | 33/39 | 6/36 | 0 | 7/39 | 0.32 s / 2.2 s |
| **`hybrid_rerank_refill` (baseline)**, seed 0 | **20/39** | 9/39 | **16/36** | 12 | **25/39** | 1.06 s / 2.1 s |
| `hybrid_rerank_refill`, seed 1 (noise check) | 21/39 | 9/39 | 16/36 | 10 | 26/39 | 1.07 s / 2.4 s |
| `hrr_cautious` (extra caution after a rebuild) | 19/39 | 8/39 | 19/36 | 13 | 26/39 | 0.95 s / 2.0 s |
| `hrr_extra_safe` (caution + heavy-piece guard) | 21/39 | 7/39 | 17/36 | 7 | 28/39 | 0.91 s / 2.1 s |
| `hybrid_rerank_refill_rp` (learned rebuild) | 21/39 | 8/39 | 18/36 | 6 | 27/39 | 1.09 s / 2.4 s |
| `hrr_rewind` (rewind up to 10 snapshots) | 24/39 | 5/39 | 18/36 | 7 | 29/39 | 1.14 s / 2.4 s |
| `fix_all_refill` (all five arena-loss fixes) | **25/39** | 5/39 | **20/36** | 6 | **31/39** | 2.51 s / 4.6 s |

By how the game was lost (losing moves avoided, verified):

| How we lost | `misty` | `hybrid_rerank_refill` |
|---|---:|---:|
| Ignored a check from a hidden piece | 1/23 | 9/23 |
| Walked the king into a hidden attacker | 2/9 | 7/9 |
| Moved a piece that shielded the king | 1/4 | 3/4 |
| King took a checker guarded by a hidden piece | 0/3 | 1/3 |

**Findings**

- **The control behaves as it should** (verified): Misty repeats its own losing move in 33 of 39 games. The 6 differences come from a different random seed and machine speed. So the quiz reproduces the arena faithfully.
- **The baseline would have avoided half of Misty's losing moves** (verified): 20 of 39, and it finds an escape in 25 of 39 losses. Walk-into-attack and unshielding losses are mostly fixed (10 of 13). Hidden checks are the hard part: only 9 of 23.
- **It changes most earlier moves (112 of 153) and fixes 16 of 36 earlier blunders, but makes 12 earlier moves worse** (verified). Several of those leave the queen where a hidden piece takes it (for example game sbz2m0be, `f7g6` three times). That matches the known weakness: the hybrid still loses material to hidden pieces.
- **Variants (verified, one seed each):** every variant is at least as good as the baseline. `fix_all_refill` (25 of 39) and `hrr_rewind` (24) look best, and four of the five make about half as many earlier moves worse (6 to 7, against 10 to 12 for the baseline; `hrr_cautious` made 13). **But** the baseline moved by 1 between two seeds, and with 39 losses a difference of about 4 is within luck (assumed, rough binomial range). So the quiz says: none of these variants breaks anything, and `fix_all_refill` and `hrr_rewind` are worth a match against the baseline first (with `--stop sprt`).
- **Limit** (assumed): after the bot picks a different move, the quiz still continues with the real game, because we can't know how the opponent would have answered. "Fixed" means better on the spot, not "the game would have been saved."

Decision record: ADR 0031 (in the patch). Early stopping for matches: [EARLY-STOPPING.md](EARLY-STOPPING.md).
