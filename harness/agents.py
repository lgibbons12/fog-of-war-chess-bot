"""Every agent the harness can run: the submittable ``bot.agents.REGISTRY`` plus harness-only opponents.

Harness-only agents (``harness.oracle_agent.HARNESS_AGENTS``) may see the true board
through ``see_true_board``; they can never be packaged, because ``bot/`` doesn't import them.
"""
from __future__ import annotations

from bot.agents import REGISTRY
from harness.oracle_agent import HARNESS_AGENTS

overlap = set(REGISTRY) & set(HARNESS_AGENTS)
if overlap:
    raise RuntimeError(f"harness agent names clash with bot agents: {sorted(overlap)}")

ALL = {**REGISTRY, **HARNESS_AGENTS}  # a snapshot, for CLI choices


def lookup(name: str):
    """The agent factory for ``name``, read from ``bot.agents.REGISTRY`` at call time.

    Looking up the live registry (not the ``ALL`` snapshot) keeps tests that patch
    ``bot.agents.REGISTRY`` working. Harness-only agents come second.
    """
    if name in REGISTRY:
        return REGISTRY[name]
    return HARNESS_AGENTS[name]
