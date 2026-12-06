# Plan and roles (Dec 6 to Dec 11 / Dec 13)

**Deadlines:** the bot is due **Thu Dec 11, 11:59 pm**; the project report is due on Gradescope **Sun Dec 13, 11:59 pm**.

Revised Dec 6. Superseded plan: v2, a fitted opponent model, was supposed to fix our arena losses. It predicts real arena moves well but didn't make the bot play better ([Where we are](01-where-we-are.md) § Dec 5; ADR 0023). This plan replaces the old "upload v2 on Dec 7" calendar.

## What we're betting on now

There are two levers, each with evidence behind it:

1. **How we choose our own moves.** A 2 ms/move bot (`hunter`) that just plays what strong arena players tend to play beats our v1 (v1 scores 0.467 against it). The idea is to add that "what would a strong player play" score to v1's move choice, while keeping v1's safety check and risk penalty. **AJ and JJ, from two directions.**
2. **Better guesses about hidden pieces.** In 41% of our arena losses, none of the bot's 64 guessed boards had the attacker on the right square. **Liam + Claude Code.**

## Who does what, starting Dec 6

### AJ: the move-choice prior (v2's fitted model, reused for our own moves)

In plain terms: today v1 picks, among the moves it thinks are safe, the one that wins the most material. AJ's version also asks "how likely would a strong arena player be to make this move?", using the feature model AJ owns.

1. **Start from `bot/agents/hunter_agent.py`** (about 50 lines) and the `particle_ev100` agent's ranking key in `bot/agents/`.
2. **Build a new agent, `particle_ev100_prior`.** Its ranking adds `β × (feature-model score of our move)` to v1's key. Keep the known-loss check and the `100 × p_loss` risk term exactly as they are.
3. **Try a few values of β,** and gate each one locally (see "The gate" below). The commands to copy are in `docs/results/2026-12-05-v2-starter-gate/run.sh`. One gate run takes about 10–20 minutes.
4. **Optional follow-up, AJ's opening idea:** if the prior helps, fit separate weights for the opening (say, the first 10 moves) and see whether that helps more.

- **The spec is approved:** `docs/step-4b-move-prior.md`. Part B is yours (ADR 0024). Claude Code builds Part A, the shared `MovePrior` interface, on Dec 6; start from that.
- **Data:** you need the replays. Get the zip from Liam (see [Arena data](02-arena-data.md) § Getting the data).

### JJ: the transformer as a move-choice prior (v3)

The transformer in `transformer_bot/` already reads only observations and outputs a policy over our moves, which is exactly the shape of a move prior.

1. **Train its policy on the arena replays,** imitating the moves of the stronger players. Fitting on the oldest 80% of games and testing on the newest 20% matches how we tested v2 (ADR 0022).
2. **Plug it in like AJ's prior** (`docs/step-4b-move-prior.md` Part C): the same `particle_ev100` key, plus `β × log(policy probability)`. Agree on the interface with AJ so both priors drop into the same agent.
3. **Watch the speed.** The arena CPU measured about 10× slower than our laptops. Our budget is about 2 s per move, and v1 already uses about 0.3 s per move there. Measure the transformer's time per call early. Export to ONNX Runtime if PyTorch is too slow (allowed, ADR 0021).
4. **Gate it the same way,** against v1 and against AJ's best version.

### Liam (with Claude Code): beliefs, uploads, report

- **Dec 6:** share the replay zip (done: ADR 0023 accepted, Step 4b approved).
- **Better guesses (with Claude Code):** test more particles within the time budget, and smarter regeneration when all the guesses are ruled out. The one past gain was 256 particles (+0.030, Step 3), but that was over budget.
- **Uploads:** package and upload whichever candidate passes the gate (`scripts/package.sh`, `scripts/check_package.sh`), and pull its arena games for the paper.
- **Report skeleton:** the outline, related work, and method sections for Steps 0–3. Start from `docs/adr/`, where each ADR's Context, Alternatives and Evidence map onto paper sections, and from `docs/log.md`.

### Everyone: your own report section

Write up what you built and what the gate said, including negative results. v2 not helping is a real finding for the paper.

## Calendar

| Date | What happens |
|---|---|
| **Sat Dec 6** | AJ and JJ get the data and read this note. The spec amendment is approved (Step 4b). Claude Code builds Part A; then AJ starts the prior agent, JJ starts training. Claude Code starts the particle experiments. |
| **Sun Dec 7 – Mon Dec 8** | Gate runs. **Mon Dec 8 evening: pick the best candidate** that passes the gate, and upload it so it plays arena games through Dec 10. |
| **Tue Dec 9 – Wed Dec 10** | One more iteration: a combined prior + better-beliefs version, or JJ's v3 if it is fast enough. **Final upload by Wed Dec 10 night.** |
| **Thu Dec 11** | Bot deadline, 11:59 pm. No bot changes after this. |
| **Dec 11 – 13** | Writing only. Report due Sun Dec 13, 11:59 pm. |

## The gate before we upload again

A new version goes up only if, locally (200 pairs × seeds 0–2 = 1,200 games per comparison, same harness and statistics as Step 4):

1. **It beats v1 head to head:** the 95% CI is above 0.5.
2. **It doesn't do worse than v1** against `hunter` and the capture agent (paired comparison), and ideally does better against `hunter`.
3. **It stays inside the time budget,** remembering the arena is about 10× slower. Check its median and maximum time per move.
4. **Nothing breaks:** no timeouts or fallbacks, all tests pass, and the package check passes.

## The story for the paper

Our local tests said we were strong, and the arena said we weren't (0–30 to start). We found out why from 10,000 real arena games:

- **First fix: model how opponents move.** It predicted their moves much better but didn't help us play. That's a clean negative result.
- **What actually goes wrong:** our guesses miss the attacker, and our move choice is beaten by a bot that simply plays like strong players.

The final arena result, whatever it is, is the last chapter.
