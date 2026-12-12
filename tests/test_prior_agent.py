"""Step 4b Part B tests: ParticleAgent with a move-choice prior (beta * s(m) added to material)."""
from __future__ import annotations

from functools import partial
import io
import unittest
from unittest import mock

import chess

import bot.agents
from bot.agents import REGISTRY
from bot.agents.particle_agent import ParticleAgent
from bot.move_prior import FeaturePrior
from harness.game import play_game
from referee import FowBoard, fow_moves, observation

# Decision-record fields that legitimately differ between two runs of the same game.
TIMING = ("update_seconds", "particle_update_seconds", "decision_seconds")
PRIOR_FIELDS = ("prior", "beta", "prior_score", "prior_off", "prior_seconds")


def comparable(frames: list[dict]) -> list[tuple]:
    """Each frame's move and decision record without timing and prior-only fields."""
    out = []
    for frame in frames[1:]:
        decision = dict(frame.get("decision") or {})
        for key in TIMING + PRIOR_FIELDS:
            decision.pop(key, None)
        out.append((frame["move"], sorted(decision.items())))
    return out


def started(name: str, strict: bool = True, seed: int = 5) -> ParticleAgent:
    agent = REGISTRY[name](chess.WHITE, 180.0, 2.0, seed, strict=strict)
    agent.observe(observation(FowBoard(), chess.WHITE))
    return agent


class BetaZeroIsV1Tests(unittest.TestCase):
    def test_beta_zero_plays_exactly_as_v1(self):
        """Spec 4b test 1: 20 harness games (seeds 0-9, both colors, vs hunter, 200-ply cap) give
        identical moves and identical decision records (so identical RNG use) for v1 and beta = 0."""
        zero = partial(ParticleAgent, lam=100, prior="features", beta=0.0)
        with mock.patch.dict(bot.agents.REGISTRY, {"prior0": zero}):
            for seed in range(10):
                for color in ("white", "black"):
                    with self.subTest(seed=seed, color=color):
                        games = []
                        for name in ("particle_ev100", "prior0"):
                            white, black = (name, "hunter") if color == "white" else ("hunter", name)
                            games.append(play_game(white, black, seed, seed + 100, max_plies=200))
                        v1, prior = games
                        self.assertEqual(comparable(v1["frames"]), comparable(prior["frames"]))
                        self.assertEqual((v1["result"], v1["reason"]), (prior["result"], prior["reason"]))
                        mine = 0 if color == "white" else 1
                        decisions = [f["decision"] for f in prior["frames"][1:][mine::2]]
                        self.assertTrue(decisions)
                        self.assertTrue(all("prior_score" in d and not d["prior_off"] for d in decisions))


class PriorAgentTests(unittest.TestCase):
    def test_registered_betas(self):
        for beta in (3, 10, 30):
            agent = REGISTRY[f"particle_ev100_prior{beta}"](chess.WHITE, 180.0, 2.0, 1)
            self.assertEqual((agent.lam, agent.beta, agent.prior_name), (100, beta, "features"))
            self.assertIsInstance(agent.prior, FeaturePrior)
            self.assertEqual(agent.particles.n, 64)

    def test_prior_needs_lam(self):
        with self.assertRaises(ValueError):
            ParticleAgent(chess.WHITE, 180.0, 2.0, 1, lam=None, prior="features", beta=10)

    def test_one_rng_call_per_legal_move(self):
        agent = started("particle_ev100_prior10")
        calls = []
        original = agent.rng.random
        with mock.patch.object(agent.rng, "random", side_effect=lambda: calls.append(1) or original()):
            agent.choose_move(180.0)
        self.assertEqual(len(calls), len(fow_moves(FowBoard())))

    def test_decision_record(self):
        agent = started("particle_ev100_prior10")
        move = agent.choose_move(180.0)
        decision = agent.last_decision
        self.assertEqual(decision["move"], move)
        self.assertEqual((decision["prior"], decision["beta"], decision["prior_off"]), ("features", 10, False))
        prior = FeaturePrior(chess.WHITE)
        prior.observe(observation(FowBoard(), chess.WHITE))
        expected = prior.scores(FowBoard().castling_rights, [move])[0]
        self.assertAlmostEqual(decision["prior_score"], expected)
        self.assertGreater(decision["prior_seconds"], 0.0)
        v1 = started("particle_ev100")
        v1.choose_move(180.0)
        self.assertNotIn("prior", v1.last_decision)  # v1's decision record is unchanged

    def test_beta_trades_prior_against_material(self):
        # Pretend e2e4 wins a pawn (10 units) and every other move scores 1 nat higher under the prior.
        target = chess.Move.from_uci("e2e4")
        material = lambda obs, cells, move, side: 10 if move == target else 0
        scores = lambda prior, rights, moves: [0.0 if m == target else 1.0 for m in moves]
        for name, picks_target in (("particle_ev100_prior3", True), ("particle_ev100_prior30", False)):
            with self.subTest(agent=name):
                agent = started(name)
                with mock.patch("bot.agents.particle_agent.material_score", material), \
                        mock.patch.object(FeaturePrior, "scores", scores):
                    move = agent.choose_move(180.0)
                self.assertEqual(move == target, picks_target)

    def test_prior_also_applies_in_time_guard_mode(self):
        target = chess.Move.from_uci("g1f3")
        scores = lambda prior, rights, moves: [5.0 if m == target else 0.0 for m in moves]
        agent = started("particle_ev100_prior10")
        with mock.patch.object(FeaturePrior, "scores", scores), mock.patch("sys.stderr", io.StringIO()):
            move = agent.choose_move(5.0)
        self.assertEqual(agent.last_decision["particle_mode"], "time_guard")
        self.assertEqual(move, target)


class PriorFailureTests(unittest.TestCase):
    def test_scores_error_gives_prior_off_and_v1_moves_outside_strict(self):
        """Spec 4b test 4: a raising prior switches off (s = 0) and plays v1's move; strict re-raises."""
        v1 = started("particle_ev100", strict=False)
        expected = v1.choose_move(180.0)
        for strict in (True, False):
            with self.subTest(strict=strict):
                agent = started("particle_ev100_prior10", strict=strict)
                with mock.patch.object(FeaturePrior, "scores", side_effect=RuntimeError("boom")), \
                        mock.patch("sys.stderr", io.StringIO()):
                    if strict:
                        with self.assertRaises(RuntimeError):
                            agent.choose_move(180.0)
                        continue
                    move = agent.choose_move(180.0)
                self.assertEqual(move, expected)
                self.assertTrue(agent.last_decision["prior_off"])
                self.assertEqual(agent.last_decision["prior_score"], 0.0)
                self.assertIsNone(agent.prior)
                self.assertEqual(agent.last_decision["particle_mode"], "particles")

    def test_observe_error_switches_prior_off_outside_strict(self):
        for strict in (True, False):
            with self.subTest(strict=strict):
                agent = REGISTRY["particle_ev100_prior10"](chess.WHITE, 180.0, 2.0, 5, strict=strict)
                obs = observation(FowBoard(), chess.WHITE)
                with mock.patch.object(FeaturePrior, "observe", side_effect=ValueError("bad")), \
                        mock.patch("sys.stderr", io.StringIO()):
                    if strict:
                        with self.assertRaises(ValueError):
                            agent.observe(obs)
                        continue
                    agent.observe(obs)
                self.assertTrue(agent.prior_off)
                agent.choose_move(180.0)
                self.assertTrue(agent.last_decision["prior_off"])

    def test_non_finite_scores_switch_prior_off(self):
        agent = started("particle_ev100_prior10", strict=False)
        with mock.patch.object(FeaturePrior, "scores", lambda p, r, moves: [float("nan")] * len(moves)), \
                mock.patch("sys.stderr", io.StringIO()):
            agent.choose_move(180.0)
        self.assertTrue(agent.last_decision["prior_off"])


if __name__ == "__main__":
    unittest.main()
