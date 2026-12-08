"""Local-testing tools (Dec 8): the quiz's "loses next turn" score, the oracle attacker, compact game files."""
from __future__ import annotations

import json
from pathlib import Path
import tempfile
import unittest

import chess

from bot.agents import REGISTRY
from harness.agents import ALL
from harness.arena_compact import compact_line
from harness.game import play_game
from harness.oracle_agent import HARNESS_AGENTS, OracleAttacker
from harness.replay_quiz import classify, judge, load_games
from referee import FowBoard, fow_moves, observation

FIXTURES = Path(__file__).parent / "fixtures" / "arena-v7"
NEUMAN = "2495f56711c3fd61a6b981c4fea890b4"


def board_before(game_id: str, ply: int) -> tuple[FowBoard, list[chess.Move]]:
    """True board before ``ply`` of a fixture replay, and the full move list."""
    frames = json.loads((FIXTURES / f"{game_id}.json").read_text())["frames"]
    moves = [chess.Move.from_uci(f["move"]) for f in frames[1:]]
    board = FowBoard()
    for move in moves[:ply]:
        board.push(move)
    return board, moves


class LostNextTurnTests(unittest.TestCase):
    def test_v7_deciding_moves_are_king2_but_not_king(self):
        """gxh6 (1kxlrcov ply 9) and fxg4 (11k8pihf ply 18) pass the old checks but lose next turn."""
        for game_id, ply, us in (("1kxlrcov", 9, chess.BLACK), ("11k8pihf", 18, chess.WHITE)):
            board, moves = board_before(game_id, ply)
            verdict = judge(board, moves[ply], us)
            with self.subTest(game=game_id):
                self.assertFalse(verdict["king"])
                self.assertTrue(verdict["king2"])

    def test_known_escapes_are_not_king2(self):
        """The true-board analysis found e6 (game 1, ply 9) and Bg2 (game 2, ply 18) survive."""
        for game_id, ply, us, uci in (("1kxlrcov", 9, chess.BLACK, "e7e6"),
                                      ("11k8pihf", 18, chess.WHITE, "f1g2")):
            board, _ = board_before(game_id, ply)
            verdict = judge(board, chess.Move.from_uci(uci), us)
            with self.subTest(game=game_id):
                self.assertFalse(verdict["king"])
                self.assertFalse(verdict["king2"])

    def test_judge_leaves_board_unchanged(self):
        board, moves = board_before("11k8pihf", 18)
        fen = board.fen()
        judge(board, moves[18], chess.WHITE)
        self.assertEqual(board.fen(), fen)

    def test_classify_counts_king2_fixes(self):
        row = {"final_ply": 20, "quiz": [
            {"ply": 18, "same": False, "real_judge": {"legal": True, "king": False, "king2": True, "hang": 0},
             "agent_judge": {"legal": True, "king": False, "king2": False, "hang": 0}},
            {"ply": 20, "same": True, "real_judge": {"legal": True, "king": True, "king2": True, "hang": 0}},
        ]}
        verdict = classify(row)
        self.assertEqual((verdict["king2_earlier"], verdict["king2_fixed"], verdict["king2_made"]), (1, 1, 0))
        self.assertTrue(verdict["escape2"])
        self.assertFalse(verdict["final_avoided2"])


class OracleAttackerTests(unittest.TestCase):
    def test_finds_the_forced_king_capture_from_game_one(self):
        """After 5...gxh6 the oracle (White) plays Bxf7+ or Qxf7+, both forcing a king capture."""
        board, _ = board_before("1kxlrcov", 10)
        agent = OracleAttacker(chess.WHITE, 180.0, 2.0, 0, strict=True)
        replay = FowBoard()
        frames_moves = [m for m in board.move_stack]
        for move in frames_moves:
            agent.observe(observation(replay, chess.WHITE))
            if replay.turn == chess.WHITE:
                agent.record(move)
            replay.push(move)
        agent.observe(observation(replay, chess.WHITE))
        agent.see_true_board(replay.copy(stack=False))
        move = agent.choose_move(170.0)
        self.assertIn(move.uci(), {"c4f7", "f3f7"})
        self.assertEqual(agent.last_decision["oracle"], "forced")

    def test_games_are_legal_deterministic_and_never_self_lose(self):
        """In harness games the oracle never leaves its own king capturable, and seeds reproduce games."""
        for seed in range(4):
            for white, black in (("oracle_attacker", "random"), ("safety_v2", "oracle_attacker")):
                with self.subTest(seed=seed, white=white):
                    a = play_game(white, black, seed, seed + 50, max_plies=300)
                    b = play_game(white, black, seed, seed + 50, max_plies=300)
                    self.assertEqual([f["move"] for f in a["frames"]], [f["move"] for f in b["frames"]])
                    oracle_white = white == "oracle_attacker"
                    oracle_lost = a["result"] == ("0-1" if oracle_white else "1-0")
                    if oracle_lost:
                        # It can only lose if every move it had left the king capturable.
                        self.assertIn(a["frames"][-1]["decision"] and a["frames"][-1]["decision"].get("oracle"),
                                      {None, "lost"})

    def test_oracle_is_harness_only(self):
        self.assertNotIn("oracle_attacker", REGISTRY)
        self.assertIn("oracle_attacker", ALL)
        for name, factory in REGISTRY.items():
            agent = factory(chess.WHITE, 180.0, 2.0, 0)
            with self.subTest(agent=name):
                self.assertFalse(hasattr(agent, "see_true_board"))
            close = getattr(agent, "close", None)
            if close:
                close()
        self.assertEqual(set(HARNESS_AGENTS), {"oracle_attacker"})


class CompactGameTests(unittest.TestCase):
    def test_compact_lines_load_as_losses(self):
        lines = [compact_line(json.loads((FIXTURES / f"{g}.json").read_text()), NEUMAN)
                 for g in ("1kxlrcov", "11k8pihf")]
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "games.txt"
            path.write_text("\n".join(lines) + "\n")
            games = load_games([str(path)])
        self.assertEqual([g["id"] for g in games], ["1kxlrcov", "11k8pihf"])
        self.assertEqual([g["white"] for g in games], [False, True])
        self.assertEqual(len(games[0]["moves"]), 12)
        self.assertEqual(len(games[0]["thinks"]), 12)
        self.assertTrue(all(t >= 0 for g in games for t in g["thinks"]))


if __name__ == "__main__":
    unittest.main()
