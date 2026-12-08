# v7's first two arena losses (both vs HYPOTHERMIA, rated 1817)

Where were arena v7's (`hybrid_all_diag`) first two games decided, what did v7 believe at those moments, and what does that say about our local tests?

**Machine:** Windows 11 dev laptop, Python 3.11 (`.venv`). **Data:**
- the public replays `1kxlrcov.json` (we're Black, lost in 12 plies) and `11k8pihf.json` (we're White, lost in 21 plies);
- our stderr logs (`*.stderr.txt`), fetched 2026-12-07 with the team token.

## Command (repo root)

```sh
PYTHONPATH=. python docs/results/2026-12-07-v7-first-losses/analyze.py   # -> output.txt
```

- **Part 1** checks every one of our moves on the true board (harness only). `survives2` means the opponent has no reply after which every move of ours loses the king.
- **Part 2** replays `hybrid_all` on our real observations, feeding it the real moves, and counts how many of its boards hold the real attackers at the deciding moves. Seeds 0 and 1, with a full 180 s clock.

**Caveat:** v7 searches to a deadline, so its exact picks vary between runs and machines. The belief counts are what matter here.

## Results (verified)

### Game `1kxlrcov`, we're Black: a Scholar's-mate pattern

Moves: 1.d4 Nh6 2.e4 Ng8 3.Bc4 Nh6 4.Qf3 Nc6 5.Bxh6 **gxh6??** 6.Bxf7+ Kxf7 (forced; the queen on f3 then takes the king).

- **Ply 9, gxh6, decided it.** Recapturing the bishop let White play Bxf7+, after which every Black move loses the king. Six moves would have survived: e6, d6, d5, f6, f5 and Ne5.
- **Our beliefs never held the attacking setup:** 0 of 22–24 particles and 0 of 256 Misty worlds had the queen on f3 and the bishop on c4. v7 replays gxh6 on both seeds.
- **Our opening shuffled the same knight back and forth** (Nh6–g8–h6) while White set up the attack in four moves.

### Game `11k8pihf`, we're White: the e1–h4 diagonal opened to a hidden queen

Moves: 1.Na3 d5 2.b3 Nc6 3.h4 Nf6 4.g3 g6 5.Bb2 Bg7 6.Bxf6 Bxf6 7.Rb1 Qd6 **8.f3?** Bf5 **9.g4?** Bxg4 **10.fxg4??** Qg3 11.Bg2 (any move loses: the queen takes on e1 through f2).

- **Ply 14 (f3), ply 16 (g4) and ply 18 (fxg4)** each allowed a forced king capture: Qxg3 or Qg3 down the e1–h4 diagonal. Black only took the third chance. At ply 18, 12 of 22 moves would have survived.
- **Our beliefs barely held the attacker:** the black queen was on d6 in 0–6% of the particles' weight, and in 0–3 of up to 256 Misty worlds. v7 replays fxg4 on both seeds.
- **The opening was aimless again:** Na3, b3, h4, g3.

## Findings

1. **Both losses were decided one move before the king was taken,** by a move that lets the opponent force a king capture next turn. Two of the three deciding moves were **recaptures** (gxh6 and fxg4): material greed against a hidden attacker.
2. **Our beliefs didn't contain the attack at all.** That's the coverage failure again (ADR 0023: 41% of v1's losses), now in v7's top-up particles and in Misty's capped list. A strong opponent's most natural plan (Bc4 + Qf3 against f7; a queen raid on the king's diagonal) gets tiny or zero weight, because the trackers spread their boards evenly over all the opponent moves consistent with what we saw.
3. **Our local tests can't see either problem:**
   - **The replay quiz** (`harness/replay_quiz.py`) scores moves that lose the king *right away* or hang material. All three deciding moves here pass both checks, because the king is lost only after the opponent's next move.
   - **Our local opponents** (v1, β 10, hunter, Misty, the hybrids) are all our own bots. None of them plays a fast, aimed attack like these. So no local match punishes a bot that ignores one.
4. **Our openings are random-looking** (knight shuffles, Na3/b3/h4), while the field opens with direct attacks.

## Suggested local-testing changes (unverified until built)

- **Quiz: add a "loses next turn" score (`king2`),** the `survives2` check above, computed on the true board. It takes well under a second per position.
- **A harness-only "oracle attacker" opponent:** it sees the true board, plays any move that forces a king capture, and otherwise plays like `hunter`. It stands in for strong teams whose beliefs are good, and it punishes exactly finding 1. It's allowed because it runs only in the harness and never ships.
- **Opening-attack opponents:** scripted fast-attack lines taken from the arena's top teams (for example Bc4 + Qf3/Qh5 against f7), falling back to `hunter` once the script ends.

## Used by

- (none yet)
