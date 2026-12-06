# 0023. Don't upload the v2 feature opponent model: it fails the gate and doesn't improve arena beliefs

- **Status:** Accepted (accepted by Liam 2026-12-06)
- **Date:** 2026-12-05
- **Step:** 4
- **Decided by:** Claude Code, applying the Part F gate rule; accepted by Liam
- **Source:** `docs/results/2026-12-05-opponent-fit/`, `docs/results/2026-12-05-v2-starter-gate/`, `docs/results/2026-12-05-arena-belief-check/`; `docs/log.md` § Step 4

## Context

ADR 0020 bet that v1's arena losses came mainly from the uniform opponent model, and that fitting the model to arena replays would fix them. Step 4 built that model (`bot/opponent_model.py`, `features`) and the gate to judge it.

## Decision

- **v2 (`particle_ev100_features`) is not uploaded.** It passes the offline check, fails the gameplay gate, and the arena belief check shows no improvement.
- **The feature model, its tools and the hunter stay in the repo.** The model is a good predictor of arena moves, which may still be useful elsewhere (see Consequences), and the hunter is the strongest cheap test opponent we have.

## Alternatives considered

- **Upload v2 anyway, as an arena experiment:** nothing local or arena-offline predicts a gain, so it would mostly spend an upload slot. If the team wants an arena probe, a variant with some measured local edge is a better use of it.
- **v2 with a larger λ (300 or 1000):** a small significant gain against the hunter (+0.026 and +0.029), but a loss against the capture agent (−0.010 and −0.022). It fails the gate too.

## Evidence

All **verified**; 200 pairs × seeds 0–2 = 1,200 games per gameplay row.

- **Offline (gate item 1, passes):** held-out nll 2.851 against 3.318 for uniform, Δ −0.467 [−0.475, −0.459], over 2,234 games. Top-1 accuracy 21.0% against 4.2%.
- **Head to head against v1 (item 2, fails):** 0.504 [0.475, 0.532], with the starter weights.
- **Harder opponents (item 3, fails):** paired Δ against v1 was +0.016 [−0.005, +0.038] vs the hunter and −0.008 [−0.030, +0.014] vs the capture agent.
- **Arena belief check (712 NeuMan games):**
  - Moves rated 1–5% risk lost 9.3% of the time (v1) against 9.4% (v2).
  - The attacker had zero particle weight in 227 losses (v1) against 220 (v2), out of 554.
- **v1 loses to the 2 ms/move hunter:** 0.467 [0.439, 0.495].

## Consequences

- **The opponent-model hypothesis is rejected as the main lever** (ADR 0020 decision item 3). The paper gets a clean negative result: a large gain in predicting moves gave no gain in belief quality or in play.
- **Candidate levers for the remaining days,** for the team to choose from (unverified):
  1. **Coverage:** 41% of arena losses had the attacker missing from every particle. More particles (n = 256 measured +0.030 in Step 3, but over budget), or model-aware regeneration and diversity.
  2. **Move choice:** v1 loses to a bot that just plays what strong arena players play. Using the feature model as *our* move prior, with safety and `p_loss` kept as they are, is a decision-rule change. It needs a spec amendment.
  3. **Earlier warning:** 32% of losses came with no safe move left.
- **AJ's Part D work needs redirecting.** Further improvements to the offline score are unlikely to show up in play.
