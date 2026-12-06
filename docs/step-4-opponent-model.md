# Step 4 Spec: Opponent Model Fit to Arena Replays

> **Status: Approved** by Liam on 2026-11-29 (drafted by Claude Code the same day). Open questions are resolved at the end. The plan behind it is ADR 0020 (Accepted); the dependency change is ADR 0021 (Accepted).

> **Amended 2026-12-06** by `docs/step-4b-move-prior.md` (move-choice prior; Approved, ADR 0024). ADR 0023 (Accepted) records that v2 failed the Part F gate.

**Goal.**
- Replace the particle tracker's `uniform` opponent model with one fit to how arena opponents actually move.
- Judge it on data that predicts the arena: the most recent arena replays, held out from fitting, plus harder local opponents.

**Why.** v1 (`particle_ev100`, uniform model) passed every local gate and then went 0–30 on the arena (`docs/results/2026-11-29-arena-first-30/`). Every loss came from our king being exposed to hidden squares, never from a known loss.

**Parts.**
- **A.** Arena data: download, split, load.
- **B.** Diagnosis of the 0–30. This must finish before C starts, and its result may change C.
- **C.** The scoring tool for opponent models.
- **D.** The v2 feature model and agent.
- **E.** Harder local opponents.
- **F.** Gate and upload.

**Out of scope.** Stockfish, search beyond one ply, and changes to the safety layer. v3 (JJ's transformer) is only covered by the interface it must meet (C, D) and its own gate (F).

## Facts this step relies on

- **Replay format** (verified from fetched replays and the API docs at `https://www.mit.edu/~6.7980/fow/api.html`).
  - `GET /api/games/<id>` returns `frames`. Frame `p` has the true `board` (64 chars, same encoding as observations), the `white` and `black` observations shown before ply `p`, `move` (the UCI move of ply `p−1`; `null` for frame 0), and `clocks`.
  - Team IDs and versions are in `whitePlayerId`, `blackPlayerId`, `whiteVersion` and `blackVersion`.
- **API pace:** at most one request per second, sequential, with pages of 100 (verified, API docs). `transformer_bot/download_replays.py` already does this and caches replays.
- **Archive size:** 311,304 completed games on 2026-11-30 (verified).
- **The interface already exists** (verified, `bot/particles.py`): `OpponentModel.weights(board: FowBoard, moves: list[chess.Move]) -> list[float]`. `ParticleTracker._expand` calls it once per particle per opponent ply, over all of that particle's `fow_moves`. The weights don't need to be normalized.
- **Rebuilding boards:** a replay's 64-char `board` can't rebuild castling rights or en passant on its own. The scorer replays the `move` list from the start position on a `FowBoard` and asserts that each resulting board matches the frame's `board` string. Verified for our 30 replays: all 1,687 frames match on `board` and on both `observation()` strings (2026-11-29).

## Part A: Arena data (`harness/arena_data.py`)

- **Download:** use JJ's `transformer_bot.download_replays` (`--output data/arena/`; `data/` is gitignored). We won't write a second downloader. Target 10,000 recent games, about 3 hours at the documented pace.
- **Load:** `load_replays(dir) -> list[dict]`. Skip any replay that has `failedSide`, has fewer than 2 frames, or fails the board-match check above. Return the count of skipped replays and the reason for each.
- **Split:** `split_by_time(replays, held_out_fraction=0.2)`. Games are sorted by `createdAt`, with ties broken by `id`. The newest 20% are held out, and the rest are used for fitting. This mirrors how the model will be used: fit on the past, play next week's arena. Games involving our own team (NeuMan) are always held out, whatever their date, so the fit never sees our games.
- **Determinism:** the same files and seed always produce the same split and the same move order.

## Part B: Diagnosis (`harness/arena_diagnose.py`)

For each of our arena games (any count, at least the first 30), feed our side's observations to a fresh `ParticleTracker` with the v1 configuration and a fixed seed. Our actual moves come from the replay. For each of our moves, record:
- `p_loss` for the move we played, plus the minimum `p_loss` over moves that weren't known losses;
- whether the move actually left our king capturable (from the true board);
- the attacker's square and type in the true board, and whether any particle had an enemy piece of that type on that square.

Output and report:
- calibration of `p_loss` on arena moves, using the same buckets as `docs/results/2026-11-27-step3-ablations/`;
- the same table for our local games against `baseline`, for comparison;
- how often the losing attacker was absent from every particle. That's a coverage failure, which a better opponent model fixes. If instead the bot saw the risk but every alternative was worse, the problem is the decision rule, and C/D would need rethinking.

**Stop and report to Liam after Part B** before starting D.

## Part C: Scoring tool (`harness/opponent_score.py`)

`score(model, replays, split) -> dict`. For every **held-out** move, the board before the move is rebuilt as in Part A. The tool reports:
- `nll`: mean −log p(actual move), where p = weight / sum(weights) over `fow_moves(board)`;
- `top1`: the fraction of moves where the actual move had the highest weight;
- `n_moves` and `n_games`;
- a 95% CI for `nll`, from a bootstrap over games, so moves within one game aren't treated as independent.

It also reports the same numbers for `uniform` on the same moves, and a paired bootstrap difference against `uniform`.

The CLI is `python -m harness.opponent_score --model <name> --data data/arena --seed 0`. A model name comes from `bot.particles.MODELS`. v3 registers there the same way, so it's scored on identical moves.

## Part D: v2 feature model (`bot/opponent_model.py`, stdlib only)

**Owner: AJ, from 2026-12-02.** Before then, Claude Code provides the data (A), the scorer (C), the fitting script, and a first-pass weight set, so that Part D starts from a working baseline. AJ's proposed approach is to start with one specific opening, fit and inspect the model there, then broaden. If the opening-specific fit helps, record that in an ADR.

- **`FeatureModel(weights: dict[str, float])`:** the weight of a move is `exp(w · f(board, move))`.
  - **Initial feature set** (Claude Code's proposal; Part B results may change it):
    - captures;
    - the value of the captured piece;
    - check (the move attacks the enemy king's square);
    - distance to the enemy king before and after the move;
    - pawn push;
    - castling;
    - the moved piece's type (one-hot);
    - retreat versus advance (rank change from the mover's side).
  - "Enemy king" here means *our* king, since the model predicts the opponent's moves, and its square is known in every particle.
  - Every feature must be computable from `board` and `move` with `python-chess` calls. No calls to `referee.py` rule functions, and no rules reimplemented.
- **Fit:** `harness/fit_opponent_model.py`.
  - Maximizes log-likelihood on the fitting split by plain gradient ascent with L2 regularization, standard library only.
  - It prints the weights as a Python dict literal, which is pasted into `bot/opponent_model.py` as `V2_WEIGHTS`.
  - It also writes the fit log to `docs/results/<date>-opponent-fit/`.
- **Register** `MODELS["features"] = lambda: FeatureModel(V2_WEIGHTS)`, and the agent `particle_ev100_features`, which is the same as `particle_ev100` except for the model. The λ grid isn't searched again unless Part F shows a need.
- **Time:** the model is called for every move of every particle on each opponent ply.
  - Locally, the maximum per-move time for `particle_ev100_features` must be at most 1.5× v1's (v1 measured 1.462 s, ADR 0018).
  - The arena measured about 10× slower than local on median time per move, but the clock was never in danger.

## Part E: Harder local opponents

- **`hunter`:** at each move, this agent ranks its legal moves by `V2_WEIGHTS` features. It evaluates them on its own observation, treating hidden squares as empty and our king as "last seen, or the home square". It picks the highest-weighted move, with ties broken by `rng`.
  - The point is to approximate the arena's king-hunting opponents. It's a test opponent, not a candidate.
  - Like every agent, it sees observations only.
- **`particle_ev100_capture`** already exists; it's used as an opponent.

## Part F: Gate and upload

v2 (`particle_ev100_features`) is uploaded only if **all** of these hold:
1. **Offline:** the held-out `nll` beats `uniform`, with the paired-difference CI excluding 0.
2. **Head to head:** v2 vs v1 scores a pooled lower bound above 0.5, over 200 pairs × seeds 0–2.
3. **Harder opponents:** v2 scores higher than v1 against both `hunter` and `particle_ev100_capture`, with the CIs reported. v1's numbers come from the same seeds.
4. **Safety and time:** no `time_guard` or `error` decisions; the time check from Part D passes; the full test suite passes on Linux; `scripts/check_package.sh` passes.

If the harder opponents aren't ready by Dec 6, gate on items 1, 2 and 4, and record the gap in an ADR.

**v3** (JJ) uses the same gate against v2 in place of v1. It must also have a maximum per-move time on the arena-like local run within the Part D bound, and it must load within the 15 s initialization limit.

## Tests

1. The split is deterministic. Every held-out game, other than NeuMan games, is at least as new as every fitting game, and no NeuMan game is in the fitting set.
2. Board rebuild: every frame of the 30 saved NeuMan replays (`replays/arena-2026-11-29/`) matches its `board` string.
3. On a fixture, `uniform`'s `nll` equals the mean of log(number of legal moves).
4. `FeatureModel` with all-zero weights gives exactly uniform weights. Its weights are positive and finite for every move in 200 harness games.
5. The particle tracker's invariant tests (spec 3, tests 1–4) still pass with `features` as the model.
6. `hunter` and `particle_ev100_features` pass the existing protocol and determinism tests.

## Report back

- The Part B diagnosis tables, and the go/no-go for D.
- `nll`/`top1` for `uniform`, `capture` and `features` on held-out moves, with CIs, plus the fitted weights.
- The gate table from Part F, and the timing.
- The arena record after upload, with game counts.

## Resolved questions (Liam, 2026-11-29)

1. **Held-out set:** the most recent 20% of games, not a set of held-out teams. Rationale: it's closer to "how will the arena play next week."
2. **Weighting:** none for v2. Every fitting move counts equally.
3. **Download size:** 10,000 games for v2. JJ may download more for v3.
