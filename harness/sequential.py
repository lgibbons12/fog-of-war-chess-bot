"""Early stopping for head-to-head matches: stop once the result is clear.

Used by ``harness.cli --stop sprt|ci``. Games come in color-swapped pairs (same seeds,
A White then B White), and every rule here looks at **pair scores** (the mean of the
two games, so 0, 0.25, 0.5, 0.75 or 1). Pairs cancel most of the first-move and seed
noise, and each pair is one independent sample.

Rules (checked after every finished pair, once ``min_pairs`` pairs are in; the match
always stops at ``max_pairs``):

- ``sprt``: a generalized sequential probability ratio test (the normal approximation
  used by chess-engine testing, e.g. fishtest). H0: A scores ``s0`` (default 0.50);
  H1: A scores ``s1`` (default 0.60, about +70 Elo; with our 50-100 pair budgets
  a 0.55 target almost never decides, see ``simulate``). It stops with "H1" (A is better
  by about s1 or more) or "H0" (A is not better than about s0). ``alpha`` is the chance
  of calling H1 when H0 is true, ``beta`` of calling H0 when H1 is true (both 0.05).
  Good for "is the new version better than the baseline?".
- ``ci``: stop when the confidence interval for A's pair score excludes 0.5 (a clear
  winner either way), or when it is narrower than ``2 * precision`` (a clear "about
  even"). ``z`` defaults to 2.8 rather than 1.96 because the interval is looked at
  after every pair; see ``simulate`` for the measured error rates.

Pure functions; the decision depends only on the pair scores in pair order, so a run
stops at the same pair no matter how many workers play it.
"""
from __future__ import annotations

from dataclasses import dataclass
import math
import random


@dataclass(frozen=True)
class StopRule:
    """Parameters of an early-stopping rule (see module docstring)."""
    kind: str = "sprt"            # "sprt" or "ci"
    min_pairs: int = 10
    s0: float = 0.50
    s1: float = 0.60
    alpha: float = 0.05
    beta: float = 0.05
    z: float = 2.8
    precision: float = 0.05


def _mean_var(scores: list[float]) -> tuple[float, float]:
    n = len(scores)
    mean = sum(scores) / n
    var = sum((x - mean) ** 2 for x in scores) / max(n - 1, 1)
    return mean, var


def sprt_llr(scores: list[float], s0: float, s1: float) -> float:
    """Log-likelihood ratio of H1 (mean s1) vs H0 (mean s0), normal approximation.

    ``n * (s1 - s0) * (2 * mean - s0 - s1) / (2 * var)``; 0 when the variance is 0
    (e.g. every pair drawn), so the test never stops on degenerate data.
    """
    if len(scores) < 2:
        return 0.0
    mean, var = _mean_var(scores)
    if var <= 0:
        return 0.0
    return len(scores) * (s1 - s0) * (2 * mean - s0 - s1) / (2 * var)


def decide(scores: list[float], rule: StopRule) -> str | None:
    """Return a stop reason for these pair scores, or None to keep playing."""
    n = len(scores)
    if n < max(rule.min_pairs, 2):
        return None
    mean, var = _mean_var(scores)
    if rule.kind == "sprt":
        llr = sprt_llr(scores, rule.s0, rule.s1)
        upper = math.log((1 - rule.beta) / rule.alpha)
        lower = math.log(rule.beta / (1 - rule.alpha))
        if llr >= upper:
            return f"SPRT accepts H1: A scores about {rule.s1:.2f} or more (LLR {llr:.2f} >= {upper:.2f})"
        if llr <= lower:
            return f"SPRT accepts H0: A is not better than about {rule.s0:.2f} (LLR {llr:.2f} <= {lower:.2f})"
        return None
    if rule.kind == "ci":
        half = rule.z * math.sqrt(var / n)
        if mean - half > 0.5:
            return f"CI clear: A better, pair score {mean:.3f} +/- {half:.3f}"
        if mean + half < 0.5:
            return f"CI clear: A worse, pair score {mean:.3f} +/- {half:.3f}"
        if half <= rule.precision:
            return f"CI narrow: about even, pair score {mean:.3f} +/- {half:.3f}"
        return None
    raise ValueError(f"unknown stop rule {rule.kind!r}")


def status_line(scores: list[float], rule: StopRule) -> str:
    """One-line progress summary (pairs, pair score, and LLR or CI half-width)."""
    n = len(scores)
    if n < 2:
        return f"{n} pairs"
    mean, var = _mean_var(scores)
    if rule.kind == "sprt":
        return f"{n} pairs, score {mean:.3f}, LLR {sprt_llr(scores, rule.s0, rule.s1):+.2f}"
    return f"{n} pairs, score {mean:.3f} +/- {rule.z * math.sqrt(var / n):.3f}"


def simulate(rule: StopRule, true_score: float, max_pairs: int, runs: int = 2000,
             draw_rate: float = 0.25, seed: int = 0) -> dict:
    """Monte Carlo of ``rule`` on synthetic matches (games independent; A wins with
    probability ``true_score - draw_rate / 2``, draws ``draw_rate``). Returns the share of
    each decision and the mean number of pairs played. For documentation only."""
    rng = random.Random(seed)
    win = true_score - draw_rate / 2
    counts = {"H1/better": 0, "H0/worse-or-even": 0, "max": 0}
    played = 0
    for _ in range(runs):
        scores: list[float] = []
        reason = None
        while len(scores) < max_pairs and reason is None:
            games = []
            for _ in range(2):
                u = rng.random()
                games.append(1.0 if u < win else 0.5 if u < win + draw_rate else 0.0)
            scores.append(sum(games) / 2)
            reason = decide(scores, rule)
        played += len(scores)
        if reason is None:
            counts["max"] += 1
        elif "H1" in reason or "A better" in reason:
            counts["H1/better"] += 1
        else:
            counts["H0/worse-or-even"] += 1
    out = {key: value / runs for key, value in counts.items()}
    out["mean_pairs"] = played / runs
    return out
