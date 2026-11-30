# Arena: first 30 rated games of `particle_ev100` (team NeuMan, v1)

The first 30 rated arena games after the upload on 2026-11-29 (ADR 0019, `docs/log.md` § Arena upload). Fetched 2026-11-30 at about 03:30 UTC.

## How it was fetched

- **Arena API:** `https://6s890.lids.mit.edu`, the default service address in the public site's bundle at `https://www.mit.edu/~6.7980/fow/`.
- **Game list:** `GET /api/games?player=2495f56711c3fd61a6b981c4fea890b4&colors=any&limit=50&sort=played&order=desc`, which is public.
- **Replays:** `GET /api/games/<id>`, also public. These are full frames with the true board, both observations, moves and clocks. They are saved in `replays/arena-2026-11-29/` (gitignored, 548 KB).
- **Bot stderr:** `GET /api/games/<id>/logs` with `Authorization: Bearer $TEAM_TOKEN` from `.env`. It keeps the last 16 KiB per bot.

## Files

- `games.csv`: one row per game. `opponent_rating_at_fetch` is the leaderboard rating at fetch time. `max_move_s` is the largest per-move clock charge, computed as clock before − clock after + 2 s increment. `depletions` is the count of "particle tracker depleted" lines.
- `stderr_logs.jsonl`: the raw `/logs` response for each game.

## Findings

- **Record: 0 W / 0 D / 30 L** (verified). Rating went from 1500 to 1413.1, 42nd of 54 rated players.
  - The 15 opponents, two games each, were rated 1275–1886. Six were rated under 1500: TA Baseline P, Shadow Strategy, TA Baseline A, smusebots, Troup and ADARSH.
  - `baseline.py` is rated 1000 on the arena. Locally we score 0.762 against it, which would put us at roughly 1200 (assumed: Elo isn't transitive across these opponents). Even from that rating, losing all 30 games would be unlikely, at about 0.2% (unverified, a rough calculation by hand).
- **Every game ended with our move leaving our king capturable** (verified, "King capturable" on our own final ply).
  - Replaying our observations through `bot.safety.king_safety`, no move in any game was a *known* loss by our own check. Every loss came from a king exposed to hidden squares.
  - In 8 games, the final move was one of only 1–3 moves that weren't known losses (e.g. `7d0ae521`: 1 of 18; `ncti5fz4`: 1 of 22). In other words, by then the king was already boxed in.
- **Stderr is clean** (verified). The only lines are 116 "particle tracker depleted", across all 30 games. There were no `particles off` lines, no tracebacks, and no arena warnings. The time guard and the error fallback never fired.
- **The arena is about 10× slower per move than our local referee games** (verified from the clocks). Over 836 of our moves, the median was 0.281 s, p95 0.889 s and max 4.65 s, with 14 moves over 1.5 s. Locally (`docs/log.md` § Step 3 Part B, Final checks), the median was 0.026 s and the max 0.283 s. The clock was never in danger: our final clock was 195 s or more in every game.

## Open questions (unverified)

- Is the uniform opponent model the problem? Strong arena bots probably attack the king on purpose, while the uniform model spreads the opponent's moves evenly. That would make `p_loss` underestimate the risk.
- Does the arena's slower CPU matter for strength? Nothing in the bot depends on time except the 20 s guard, so probably not (assumed).

## Diagnosis (Step 4 Part B)

**Command** (repo root, Windows dev machine, about 3 min per seed):

```sh
python -m harness.arena_diagnose replays/arena-2026-11-29 --player 2495f56711c3fd61a6b981c4fea890b4 \
  --out docs/results/2026-11-29-arena-first-30/diagnosis --seed 0     # also --seed 1 / 2 into diagnosis-seed1 / -seed2
```

**Method.** A fresh `particle_ev100` agent is fed our side's observations from each replay. It scores every legal move exactly as v1 does, but the recorded move is what gets played, so its beliefs follow the real game. The arena ran unseeded, so these are v1-like beliefs, not v1's exact ones; three particle seeds check that the results are robust. The true board is used only to score the results. The raw records are in `diagnosis*/diagnosis.jsonl`, and the tables are in `diagnosis*/diagnosis.md`.

**Calibration on the arena vs locally** (verified). The chosen move's `p_loss` against whether it really lost, pooled over the 3 seeds. The local column is `particle_ev100`'s 1,200 gate games (`docs/results/2026-11-27-step3-ablations/`).

| Predicted `p_loss` | Arena moves | Mean predicted | Arena actual | Local actual |
|---|---|---|---|---|
| 0 | 2,120 | 0 | 0.0038 | 0.0033 |
| (0.01, 0.05] | 128 | 0.030 | **0.188** | 0.037 |
| (0.05, 0.2] | 166 | 0.110 | **0.163** | 0.070 |
| > 0.2 | 93 | 0.416 | 0.333 | 0.208 |

- **On the arena, low and middle risks are underestimated by roughly 6× and 1.5×.** Locally they were within about 1.5×. A move the bot rates at 3% actually loses about 19% of the time on the arena (verified; only 128 moves, so the arena rates are noisy).
- **`p_loss = 0` is as reliable on the arena as locally,** at 0.38% vs 0.33%.

**How the 30 losses break down** (verified; ranges are over seeds 0–2):

| Cause | Losses |
|---|---|
| **No truly safe move existed:** the king was already trapped, so the game was decided earlier. | 10 (all seeds) |
| **The true attacker had zero particle weight:** no particle had that piece on that square, a coverage failure. | 11–15 |
| **A truly safe move with lower `p_loss` existed,** and the bot took more risk (whether it was for material isn't checked yet). | 5–10 (that move had `p_loss` = 0 in 4–6) |

These categories overlap.

**Reading** (assumed; it's an interpretation of the numbers above):

- **The uniform opponent model is the main problem.** In about half the losses the belief never contained the attacking piece where it actually was, and risk is badly underestimated. Both are what we'd expect if real opponents move toward our king more often than uniformly.
- **The risk-for-material trades are partly the same problem.** With risk underestimated about 6×, λ = 100 prices a real 19% risk as a 3% one.
- **Trapped kings (10 losses) need earlier warning.** A better opponent model should help there too, by raising `p_loss` earlier as attackers converge.

**Go/no-go for Part D: go.** A cheap secondary check during Part F is a larger λ for the v2 agent (proposed).
