# 0074. Predict replies from the opponent's private history in V16

- **Status:** Proposed
- **Date:** 2026-12-09
- **Step:** V16 experiment
- **Decided by:** Claude Code
- **Source:** [V16 opponent-belief tree log](../log.md#v16-opponent-belief-tree)

## Context

V16 scores moves using sampled positions from its Rust belief. Those FENs discard the move sequences needed to reconstruct the opponent's observations.

## Decision

Register `msf_om2tg_hidden_tree` as a variant of V16's unchanged-view safety agent. Preserve a separate beam of 48 weighted histories from the initial position and retry once at width 144 if it depletes. Give the beam 150 ms per turn to catch up, including on opening-book turns. Weight hidden moves with the capture prior, normalize over legal moves, and filter by exact referee observations and terminal outcomes.

Rerank up to four closely scored V16 moves over up to six of our most probable histories. For each simulated opponent turn, rebuild a 24-world posterior from the opponent's full sequence of hypothetical views and own moves. Cache common prefixes and choose the legal reply with highest expected utility across that posterior. Evaluate our follow-up jointly for branches with identical new observations. Leaf utility uses material, one profitable capture estimated by static exchange, and referee terminal outcomes. Diagnostics report up to three predicted replies for the selected move, weighted by the mass of the search worlds that predict them.

Allow 650 ms for tree search when at least 90 seconds remain. Require a completed score for the baseline and an improvement of 0.05 on the Misty value scale. Check candidates against up to 2,048 boards from V16's broad belief and retain V16's choice if the candidate increases sampled king risk or hangs visibly.

## Alternatives considered

- Scoring each sampled board independently would allow the predicted reply to depend on enemy pieces hidden from the opponent.
- A full equilibrium solve would need deeper policy iteration and a larger search budget.

## Evidence

- **Verified** by focused tests for shared private histories, posterior normalization, legal tactical predictions, timeouts, and registration.
- **Unverified** for arena strength, prediction accuracy on held-out replays, and long-game history coverage.

## Consequences

Limited beams can lose all compatible histories. The agent then uses V16's existing choice. This variant estimates a best reply under its finite model and evaluation heuristic.
