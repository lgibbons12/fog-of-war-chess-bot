# Plan and roles (to Dec 11 / Dec 13)

**Deadlines:** the bot is due **Thu Dec 11, 11:59 pm**; the project report is due on Gradescope **Sun Dec 13, 11:59 pm**.

## Calendar

| Dates | What happens |
|---|---|
| Nov 29 (done) | **Diagnosis:** were our losses caused by bad guesses about hidden pieces? Yes, largely (see [Where we are](01-where-we-are.md)). |
| Nov 30 – Dec 1 | Liam + Claude Code: download the replays, build the data split and scoring tool, and write a first rough set of v2 weights. JJ starts the arena data pipeline. |
| Dec 2 – 6 | **AJ builds the v2 opponent model,** fit to arena replays. Liam + Claude Code build the harder test opponents and the gate, and run the gate on Dec 6. |
| Dec 7 | **Upload v2** if it passes the gate below. About 100+ arena games will have come in by Dec 9. |
| Dec 8 – 10 | One more iteration if needed: possibly **v3**, JJ's transformer as the opponent model. Final upload by Dec 10. |
| Dec 11 – 13 | Writing only. No bot changes after Dec 11. |

## Who does what

- **Liam and Claude Code:** the diagnosis of the 0–30, the data and scoring tools, a starting set of v2 weights, the harder local test opponents, the gate, and packaging and uploads.
- **JJ:** point the transformer work at arena replays as training data (see [Arena data](02-arena-data.md)), aiming at v3.
  - **The interface to meet:** a class with `weights(board, moves) -> list[float]`, where `board` is a `referee.FowBoard` with the full board, and the weights are relative probabilities for the opponent's legal moves. The existing examples are `UniformModel` and `CaptureModel` in `bot/particles.py`.
  - Register it in `bot.particles.MODELS`, and the Step 4 scoring tool will score it on the same held-out games as v2.
  - The bot may now use PyTorch, NumPy, JAX or ONNX Runtime (ADR 0021).
  - **The catch is speed.** The model is called for every particle's legal moves on every opponent turn, and the arena CPU measured about 10× slower than our laptops.
- **AJ:** the **v2 opponent model**, from Dec 2 (`docs/step-4-opponent-model.md` § Part D). In plain terms: teach the bot how real arena opponents move, instead of assuming they move at random.
  1. **Pick features that describe a move:** is it a capture, what does it capture, does it attack our king, does it bring a piece closer to our king, and so on.
  2. **Fit one weight per feature on the arena replays,** using the oldest 80% of downloaded games. Each weight says how much more (or less) likely real opponents are to make moves with that feature.
  3. **Paste the weights into `bot/opponent_model.py`.** The particle tracker then uses them in place of the uniform guess.
  4. **Check them with the scoring tool,** on the newest 20% of games. The weights must predict real moves better than uniform before we run the gameplay gate on Dec 6.
  - **Ready for you on Dec 2:** downloaded replays in `data/arena/`, the scoring tool, and a first rough set of weights to improve on.
  - **AJ's idea:** start with one specific opening, study and fit how opponents play there, then broaden from that.
- **Report skeleton:** the outline, related work, and the method sections for Steps 0–3. Owner to be confirmed.
  - Steps 0–3 are fully documented: start from `docs/adr/` (each ADR's Context, Alternatives and Evidence sections map onto paper sections) and `docs/log.md`.

## The gate before we upload again

Full version: `docs/step-4-opponent-model.md` § Part F. A new version goes up only if:

1. **Its opponent model predicts real arena moves better than "uniform",** on the most recent replays, which it never saw during fitting.
2. **It beats v1 head to head** locally.
3. **It does better than v1 against harder local opponents,** including a "hunter" bot built to attack the king.
4. **Nothing breaks:** no timeouts or fallbacks, all tests pass, and the package check passes.

For v3, the same gate applies with v2 as the reference instead of v1.

## The story for the paper

Our local tests said we were strong, and the arena said we weren't. The paper tells how we found out why, and what changed when we used real opponents' data. The arena results before and after the change are a central part of that story, the 0–30 start included.
