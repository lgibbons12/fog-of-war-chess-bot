"""Smoke game: the obscuro agent beats the random agent (Linux, needs Misty + Stockfish).

Guards against wiring bugs that silently replace Misty's search with a trivial
move (the agent must actually consult Misty: its move log shows search output).
"""
from __future__ import annotations

import unittest

import chess

from bot.agents import REGISTRY
from referee import FowBoard, fow_moves, observation


def _misty_available() -> bool:
    try:
        import sys
        from bot.agents.obscuro_agent import _VENDOR, _stockfish_path
        sys.path.insert(0, str(_VENDOR))
        from fow_chess import rust_health
        return rust_health.available() and _stockfish_path() is not None
    except Exception:
        return False


class ObscuroBeatsRandomTest(unittest.TestCase):
    def test_wins_as_white_against_random(self):
        if not _misty_available():
            self.skipTest("Misty / Stockfish unavailable on this platform")
        board = FowBoard()
        bots = [REGISTRY["obscuro"](chess.WHITE, 180, 2, 1, diag=False,
                                    time_env={"FOW_V2_TIME_HARD_CAP_S": "0.5"}),
                REGISTRY["random"](chess.BLACK, 180, 2, 2)]
        for _ in range(200):
            for i, side in enumerate((chess.WHITE, chess.BLACK)):
                bots[i].observe(observation(board, side))
            mover = bots[0 if board.turn else 1]
            move = mover.choose_move(150.0)
            self.assertIn(move, fow_moves(board))
            board.push(move)
            if board.king(chess.BLACK) is None or board.king(chess.WHITE) is None:
                break
        self.assertIsNone(board.king(chess.BLACK), "obscuro failed to capture the random king")
        self.assertFalse(bots[0].failed)


def _play(white, black, plies=120):
    board = FowBoard()
    bots = [white, black]
    for _ in range(plies):
        for i, side in enumerate((chess.WHITE, chess.BLACK)):
            bots[i].observe(observation(board, side))
        move = bots[0 if board.turn else 1].choose_move(150.0)
        assert move in fow_moves(board)
        board.push(move)
        if board.king(chess.BLACK) is None or board.king(chess.WHITE) is None:
            break
    return board


class ObscuroBeliefLimitsTest(unittest.TestCase):
    """The belief cap, its repair when it empties, and the memory guard keep the agent
    playing (no fallback mode) instead of failing or running out of memory."""

    def setUp(self):
        if not _misty_available():
            self.skipTest("Misty / Stockfish unavailable on this platform")

    def test_tiny_cap_repairs_instead_of_failing(self):
        # With |P| capped at 3 boards the true board is soon dropped and an update
        # empties P; the agent must rebuild the belief and keep searching.
        agent = REGISTRY["obscuro"](chess.BLACK, 180, 2, 3, diag=False, p_max_size=3,
                                    time_env={"FOW_V2_TIME_HARD_CAP_S": "0.3"})
        _play(REGISTRY["random"](chess.WHITE, 180, 2, 4), agent)
        self.assertFalse(agent.failed)
        self.assertGreater(agent.repairs, 0)

    def test_repetition_guard_swaps_a_third_repeat(self):
        import types
        agent = REGISTRY["obscuro"](chess.WHITE, 180, 2, 7, diag=False,
                                    time_env={"FOW_V2_TIME_HARD_CAP_S": "0.3"})
        board = FowBoard()
        agent.observe(observation(board, chess.WHITE))
        moves = agent.tracker.legal_moves()
        view = agent.tracker.current
        e2e4, d2d4 = chess.Move.from_uci("e2e4"), chess.Move.from_uci("d2d4")
        agent._ensure_ready()
        eng = agent.strategy._engine
        eng.last_solution = types.SimpleNamespace(action_values_at_root={e2e4: 0.5, d2d4: 0.45})
        agent._placements = {agent._placement(view, e2e4): 2}
        got = agent._call(agent._avoid_repetition, e2e4, moves, view, eng)
        self.assertEqual(got, d2d4)
        # Not winning: keep the move.
        eng.last_solution = types.SimpleNamespace(action_values_at_root={e2e4: 0.0, d2d4: -0.1})
        agent._placements = {agent._placement(view, e2e4): 2}
        self.assertEqual(agent._call(agent._avoid_repetition, e2e4, moves, view, eng), e2e4)

    def test_memory_guard_shrinks_cap(self):
        from bot.agents import obscuro_agent as oa
        soft, floor = oa.MEM_SOFT, oa.MIN_P_CAP
        oa.MEM_SOFT, oa.MIN_P_CAP = 0, 50
        try:
            agent = REGISTRY["obscuro"](chess.WHITE, 180, 2, 5, diag=False,
                                        time_env={"FOW_V2_TIME_HARD_CAP_S": "0.3"})
            _play(agent, REGISTRY["random"](chess.BLACK, 180, 2, 6), plies=30)
        finally:
            oa.MEM_SOFT, oa.MIN_P_CAP = soft, floor
        self.assertFalse(agent.failed)
        self.assertGreater(agent.mem_guards, 0)
        self.assertLessEqual(agent.strategy._engine.enumerator.max_size, oa.P_MAX_SIZE // 2)


if __name__ == "__main__":
    unittest.main()
