# Where we are (2026-11-29)

## The short version

- Our bot, `particle_ev100`, beat everything we tested it against locally. We uploaded it to the arena on Nov 29 as team **NeuMan**.
- **It lost all of its first 30 rated games.** Its rating went from 1500 to 1413, 42nd of 54.
- It didn't crash or run out of time, and it never made a move it knew was losing. Every loss came from moving into an attack by a piece it couldn't see.
- Our local tests only measured us against weak opponents: the course's `baseline.py`, which is rated 1000 on the arena, and our own earlier bots. The real field is much stronger and seems to hunt the king.
- The plan now is to learn how real opponents move from the arena's public replays (see [Arena data](02-arena-data.md)), and to test against that data before uploading again.

## How the bot works

We built it in steps; each step has a spec in `docs/`.

| Step | What it added | Result |
|---|---|---|
| 0 | Bot interface and a local referee-faithful test harness | done |
| 1 | **Safety rule:** never make a move that's known to lose. Otherwise prefer winning material. | beats baseline |
| 2 | **Possibility tracker:** for each enemy piece, the set of squares it could be on given everything we've seen. This is the worst-case check for king safety. | done; not shipped on its own |
| 3 | **Particle tracker:** 64 guesses ("particles") at the full hidden board, kept consistent with every observation. For each candidate move, the bot estimates `p_loss`, the fraction of guesses in which that move lets the opponent capture our king. | **0.617** vs the Step 1–2 bot, **0.762** vs baseline (1,200 games each) |

**The move rule.** Among moves that aren't known losses, pick the highest value of `material − 100 × p_loss` (ADR 0019).

**The assumption that likely broke.** To guess where hidden pieces went, the particle tracker assumes the opponent picks **any legal move with equal probability** (the "uniform" opponent model). Real opponents move their pieces toward our king on purpose, so our guesses are too optimistic about our king's safety.

**The check (Nov 29).** We reran the bot's belief tracker over the 30 arena games. A move the bot rated at about 3% risk actually lost about 19% of the time on the arena, against 4% in our local games. In about half the losses, none of the bot's 64 guesses had the attacking piece where it really was. Details are in `docs/results/2026-11-29-arena-first-30/README.md` § Diagnosis.

## What the 30 arena games showed

Details: `docs/results/2026-11-29-arena-first-30/README.md`.

- **The record was 0–30,** against 15 teams rated 1275–1886, including three staff baselines.
- **Every game ended on our own move.** In this ruleset, a move that leaves your king capturable loses immediately.
- **None of those moves was a known loss.** The danger always came from squares we couldn't see.
- **Moves were about 10× slower than on our machines:** median 0.28 s per move against 0.026 s. We still finished every game with more than 195 s on the clock.
- **The logs were clean:** no errors, and none of the emergency fallbacks fired.

## Decisions made on Nov 29 (ADRs 0020 and 0021)

- **v1 stays live on the arena.** It was our first upload, so there's nothing to roll back to, and its games are useful data.
- **Next step: an opponent model fit to arena replays,** not the originally planned Stockfish step.
  - v2 is a simple hand-built model.
  - v3 is JJ's transformer, if it beats v2.
- **The bot may now use NumPy, PyTorch, JAX and ONNX Runtime.** The arena preinstalls them. Before this, our own rule allowed only the standard library and `python-chess`.
- **The grade doesn't depend on arena rating,** but a better arena result makes a better paper.
