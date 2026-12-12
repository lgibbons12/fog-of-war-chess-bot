from random import Random
from time import perf_counter
from unittest import TestCase
from unittest.mock import patch

import chess

from bot.agents import REGISTRY
from bot.agents.hidden_safety_agent import HiddenSafetyAgent
from bot.agents.opponent_tree_agent import BeliefSnapshot, OpeningTreeAgent, OpponentTreeAgent
from bot.opponent_belief_tree import (OpponentBeliefTree, PlyBudgetExhausted, SearchExpired, World, advance,
                                      common_moves, evaluate, initial_belief, private_history)
from referee import observation


class OpponentBeliefTreeTest(TestCase):
    def test_identical_private_histories_share_a_prediction_over_alternatives(self):
        deadline = perf_counter() + 5
        root = initial_belief()[0]
        first = root.push(chess.Move.from_uci("a2a3"), keep_history=True)
        second = root.push(chess.Move.from_uci("h2h3"), keep_history=True)
        first_history = private_history(first.board, chess.BLACK, deadline)
        second_history = private_history(second.board, chess.BLACK, deadline)
        self.assertEqual(first_history, second_history)

        tree = OpponentBeliefTree(chess.WHITE, deadline, width=24)
        prediction = tree.predict(first_history)
        self.assertIs(prediction, tree.predict(second_history))
        placements = {world.board.board_fen() for world in prediction.worlds}
        self.assertIn(first.board.board_fen(), placements)
        self.assertIn(second.board.board_fen(), placements)
        self.assertGreater(len(placements), 2)
        self.assertAlmostEqual(sum(world.weight for world in prediction.worlds), 1)
        self.assertIsNotNone(prediction.move)
        self.assertTrue(all(world.board.is_pseudo_legal(prediction.move) for world in prediction.worlds))

    def test_prediction_prefers_a_profitable_capture(self):
        deadline = perf_counter() + 5
        world = initial_belief()[0]
        for uci in ("e2e4", "d7d5", "h2h3"):
            world = world.push(chess.Move.from_uci(uci), keep_history=True)
        history = private_history(world.board, chess.BLACK, deadline)
        prediction = OpponentBeliefTree(chess.WHITE, deadline).predict(history)
        self.assertEqual(prediction.move, chess.Move.from_uci("c8h3"))

    def test_opponent_node_is_a_minimizer_for_our_material_value(self):
        deadline = perf_counter() + 5
        world = initial_belief()[0]
        for uci in ("e2e4", "d7d5", "h2h3"):
            world = world.push(chess.Move.from_uci(uci), keep_history=True)
        history = private_history(world.board, chess.BLACK, deadline)
        tree = OpponentBeliefTree(chess.WHITE, deadline)
        prediction = tree.predict(history)
        values = {}
        for move in common_moves(prediction.worlds):
            child = prediction.worlds[0].push(move)
            values[move] = evaluate(child, chess.WHITE)
        minimum = min(values.values())
        self.assertEqual(values[prediction.move], minimum)

    def test_known_moves_and_deadline_preserve_history(self):
        root = initial_belief()[0]
        move = chess.Move.from_uci("e2e4")
        child = root.push(move)
        view = observation(child.board, chess.WHITE), move
        with self.assertRaises(SearchExpired):
            advance([root], view, chess.WHITE, 4, perf_counter())
        self.assertEqual(len(root.board.move_stack), 0)
        worlds = advance([root], view, chess.WHITE, 4, perf_counter() + 5, keep_history=True)
        self.assertEqual([world.board.move_stack for world in worlds], [[move]])

    def test_weighted_beam_caps_and_normalizes(self):
        root = initial_belief()[0]
        child = root.push(chess.Move.from_uci("a2a3"))
        view = observation(child.board, chess.BLACK), None
        worlds = advance([root], view, chess.BLACK, 3, perf_counter() + 5, keep_history=True)
        self.assertEqual(len(worlds), 3)
        self.assertAlmostEqual(sum(world.weight for world in worlds), 1)
        self.assertTrue(all(observation(world.board, chess.BLACK) == view[0] for world in worlds))

    def test_unique_retention_is_registered_for_the_expanded_policy(self):
        factory = REGISTRY["msf_om2tg_hidden_tree_observation_unique"]
        self.assertTrue(issubclass(factory.func, OpponentTreeAgent))
        self.assertEqual(factory.keywords["belief_retention"], "unique")
        self.assertIn("observation_policy_expanded.json.gz",
                      str(factory.keywords["observation_policy_path"]))

    def test_search_scores_complete_root(self):
        root = initial_belief()[0]
        tree = OpponentBeliefTree(chess.WHITE, perf_counter() + 5)
        move = chess.Move.from_uci("e2e4")
        value = tree.root_value([World(root.board, root.repetitions, 0.3)], move)
        self.assertIsNotNone(value)
        self.assertEqual(len(tree.predictions), 1)
        self.assertEqual(sum(tree.root_replies[move].values()), 1)

    def test_registered_variant_inherits_v16_safety(self):
        factory = REGISTRY["msf_om2tg_hidden_tree"]
        self.assertTrue(issubclass(factory.func, HiddenSafetyAgent))
        self.assertEqual(factory.keywords, REGISTRY["msf_om2tg_hidden"].keywords)

    def test_project_launchers_default_to_the_tree_agent(self):
        from pathlib import Path

        root = Path(__file__).parents[1]
        self.assertIn("--agent msf_om2tg_hidden_tree", (root / "run.sh").read_text())
        self.assertIn("--agent msf_om2tg_hidden_tree", (root / "bot" / "run.sh").read_text())
        self.assertIn('AGENT="${1:-msf_om2tg_hidden_tree}"',
                      (root / "scripts" / "package.sh").read_text())

    def test_fourth_ply_rebuilds_opponent_history(self):
        root = initial_belief()[0]
        tree = OpponentBeliefTree(chess.WHITE, perf_counter() + 5)
        move = chess.Move.from_uci("e2e4")
        self.assertIsNotNone(tree.root_value([root], move, continuation_width=2))
        self.assertTrue(any(len(history) == 4 for history in tree.predictions))

    def test_fifth_ply_evaluates_a_move_after_the_second_reply(self):
        tree = OpponentBeliefTree(chess.WHITE, perf_counter() + 5)
        move = chess.Move.from_uci("e2e4")
        with patch("bot.opponent_belief_tree.evaluate", wraps=evaluate) as evaluation:
            value = tree.root_value(initial_belief(), move, continuation_width=2, fifth_ply=True)
        self.assertIsNotNone(value)
        self.assertTrue(any(call.args[0].board.ply() == 5 for call in evaluation.call_args_list))

    def test_wider_search_can_select_a_lower_ranked_shallow_move(self):
        moves = [chess.Move.from_uci(uci) for uci in ("e2e4", "d2d4", "g1f3", "c2c4")]
        baseline, _, winner, _ = moves
        agent = OpponentTreeAgent.__new__(OpponentTreeAgent)
        agent.use_priority_queue = False
        agent.side = chess.WHITE
        agent.history_worlds = initial_belief()
        agent.history_views = []
        agent.history_cursor = 0
        agent._hidden_clock = 180
        agent.stats = {"evals": 4}
        agent.last_keys = dict.fromkeys(moves, 0.5)
        shallow = dict(zip(moves, (0.0, 0.2, 0.1, 0.05)))
        deep = dict(zip(moves, (0.0, -0.1, 0.3, 0.1)))

        def root_value(worlds, move, *, continuation_width=0, fifth_ply=False, reply_only=False):
            self.assertFalse(fifth_ply)
            if continuation_width:
                self.assertEqual(continuation_width, 5)
                return deep[move]
            return shallow[move]

        with (patch.object(HiddenSafetyAgent, "_scored_move", return_value=baseline),
              patch("bot.agents.opponent_tree_agent.OpponentBeliefTree") as tree,
              patch.object(agent, "_boards", return_value=[agent.history_worlds[0].board]),
              patch.object(agent, "_risk_many", return_value={baseline: (0, 0), winner: (0, 0)}),
              patch.object(agent, "_visible_hang", return_value=False)):
            tree.return_value.root_value.side_effect = root_value
            self.assertEqual(agent._scored_move(moves, perf_counter() + 5, 1), winner)
        self.assertEqual(agent.stats["opponent_tree"]["depth"], 4)
        self.assertEqual(len(agent.stats["opponent_tree"]["scores"]), 4)

    def test_two_ply_screen_charges_each_move_on_each_world(self):
        root = initial_belief()[0]
        tree = OpponentBeliefTree(chess.WHITE, perf_counter() + 5, ply_limit=500)
        move = chess.Move.from_uci("e2e4")
        self.assertIsNotNone(tree.root_value([root, root], move, reply_only=True))
        self.assertGreater(tree.plies, 4)
        self.assertLessEqual(tree.plies, 500)

    def test_opponent_belief_search_uses_the_shared_cap(self):
        tree = OpponentBeliefTree(chess.WHITE, perf_counter() + 5, ply_limit=2)
        with self.assertRaises(PlyBudgetExhausted):
            tree.root_value(initial_belief(), chess.Move.from_uci("e2e4"))
        self.assertEqual(tree.plies, 2)
        self.assertFalse(tree.predictions)

    def test_agent_tree_limits_are_three_seconds_or_three_thousand_plies(self):
        agent = OpponentTreeAgent.__new__(OpponentTreeAgent)
        started = perf_counter()
        screen, total, cap, opening = agent._tree_limits(started)
        self.assertFalse(opening)
        self.assertEqual(cap, 3000)
        self.assertEqual(screen, total)
        self.assertAlmostEqual(screen - started, 3.0, places=3)

    def test_belief_preflight_recovers_with_a_wider_transactional_beam(self):
        agent = OpponentTreeAgent.__new__(OpponentTreeAgent)
        root = initial_belief()[0]
        agent.side = chess.WHITE
        agent.history_width = 48
        agent.belief_recovery_widths = (48, 144)
        agent.history_worlds = [root]
        agent.history_views = [(observation(root.board, chess.WHITE), None)]
        agent.history_cursor = 0
        agent.history_width_now = 48
        agent._belief_generation = 0
        agent._tree_snapshot = None
        agent._tree_preflight_status = "pending"

        with patch("bot.agents.opponent_tree_agent.advance",
                   side_effect=[[], [], [root]]) as advance_mock:
            snapshot = agent._prepare_tree_belief(perf_counter() + 5)

        self.assertIsNotNone(snapshot)
        self.assertEqual(snapshot.width, 144)
        self.assertEqual(snapshot.cursor, 1)
        self.assertTrue(agent.history_worlds)
        self.assertEqual(agent.history_width_now, 144)
        self.assertEqual(advance_mock.call_args_list[0].args[3], 48)
        self.assertEqual(advance_mock.call_args_list[-1].args[3], 144)

    def test_belief_preflight_timeout_preserves_the_last_committed_snapshot(self):
        agent = OpponentTreeAgent.__new__(OpponentTreeAgent)
        root = initial_belief()[0]
        agent.side = chess.WHITE
        agent.history_worlds = [root]
        agent.history_views = [(observation(root.board, chess.WHITE), None)]
        agent.history_cursor = 0
        agent.history_width_now = 48
        agent._belief_generation = 4
        agent._tree_snapshot = BeliefSnapshot((root,), 0, 48, 4)
        agent._tree_preflight_status = "ready"
        agent._belief_prepare_budget = 0.15

        with patch("bot.agents.opponent_tree_agent.advance", side_effect=SearchExpired):
            snapshot = agent._prepare_tree_belief(perf_counter() + 5)

        self.assertIsNone(snapshot)
        self.assertEqual(agent.history_worlds, [root])
        self.assertEqual(agent.history_cursor, 0)
        self.assertEqual(agent._tree_preflight_status, "time_limit")
        self.assertAlmostEqual(agent._belief_prepare_budget, 0.30)

    def test_explicit_preflight_failure_is_not_replaced_by_a_legacy_snapshot(self):
        agent = OpponentTreeAgent.__new__(OpponentTreeAgent)
        baseline = chess.Move.from_uci("e2e4")
        agent.stats = {}
        agent.history_views = []
        agent._tree_snapshot = None
        agent._tree_preflight_status = "time_limit"
        agent.side = chess.WHITE

        self.assertIsNone(agent._tree_context(None, baseline, [baseline, chess.Move.from_uci("d2d4")]))
        self.assertEqual(agent.stats["opponent_tree_skip"], "time_limit")

    def test_tree_preflight_rejects_a_baseline_not_common_to_the_snapshot(self):
        agent = OpponentTreeAgent.__new__(OpponentTreeAgent)
        root = initial_belief()[0]
        after = root.push(chess.Move.from_uci("e2e4"), keep_history=True)
        agent.side = chess.WHITE
        agent.search_worlds = 6
        agent.history_views = []
        agent.stats = {}
        snapshot = BeliefSnapshot((root, after), 0, 48, 0)
        baseline = chess.Move.from_uci("e2e4")

        context = agent._tree_context(snapshot, baseline, [baseline, chess.Move.from_uci("d2d4")])

        self.assertIsNone(context)
        self.assertEqual(agent.stats["opponent_tree_skip"], "baseline_not_common")
        self.assertFalse(agent.stats["opponent_tree_ready"])

    def test_queue_deepens_promising_move_past_four_and_keeps_complete_pair(self):
        baseline, leader, trailer = map(chess.Move.from_uci, ("e2e4", "d2d4", "c2c4"))
        agent = OpponentTreeAgent.__new__(OpponentTreeAgent)
        agent.last_keys = dict.fromkeys((baseline, leader, trailer), 0.5)
        agent.stats = {}
        visited = []

        def root_value(worlds, move, *, target_depth, continuation_width):
            visited.append((move, target_depth))
            if target_depth == 6 and move == leader:
                raise PlyBudgetExhausted
            return 0.4 if move == leader else 0.0

        with patch("bot.agents.opponent_tree_agent.OpponentBeliefTree") as tree:
            tree.return_value.root_value.side_effect = root_value
            scores, depth = agent._deepen_queue(
                tree.return_value, initial_belief(), baseline,
                {baseline: 0.0, leader: 0.4, trailer: -0.4})
        self.assertEqual(visited[:2], [(baseline, 3), (leader, 3)])
        self.assertEqual(depth, 5)
        self.assertEqual(scores, {baseline: 0.0, leader: 0.4})

    def test_value_uses_material_and_preserves_terminal_scores(self):
        root = initial_belief()[0]
        with patch("bot.opponent_belief_tree.terminal", return_value=-1.0):
            tree = OpponentBeliefTree(chess.WHITE, perf_counter() + 5)
            self.assertEqual(tree._value(root, chess.WHITE), -1.0)
        self.assertEqual(tree._value(root, chess.WHITE), 0.0)

    def test_deepening_reuses_simulated_transitions_without_charging_again(self):
        tree = OpponentBeliefTree(chess.WHITE, perf_counter() + 5, ply_limit=500,
                                  reuse_transitions=True)
        worlds = initial_belief()
        move = chess.Move.from_uci("e2e4")
        first = tree.root_value(worlds, move, reply_only=True)
        self.assertIsNotNone(first)
        first_plies = tree.plies
        self.assertGreater(first_plies, 0)
        self.assertEqual(tree.root_value(worlds, move, reply_only=True), first)
        self.assertEqual(tree.plies, first_plies)

    def test_opening_budget_switches_after_each_colors_third_turn(self):
        agent = OpeningTreeAgent.__new__(OpeningTreeAgent)
        agent.analysis_deadline = 110.0
        for ply in (0, 1, 4, 5):
            agent.ply = ply
            self.assertEqual(agent._tree_limits(102.0), (109.9, 109.9, 3000, True))
        for ply in (6, 7):
            agent.ply = ply
            self.assertEqual(agent._tree_limits(102.0), (109.9, 109.9, 3000, False))

    def test_opening_queue_checks_other_roots_before_revisiting_leader(self):
        baseline, leader, trailer = map(chess.Move.from_uci, ("e2e4", "d2d4", "c2c4"))
        agent = OpeningTreeAgent.__new__(OpeningTreeAgent)
        agent.last_keys = dict.fromkeys((baseline, leader, trailer), 0.5)
        agent.stats = {}
        visited = []

        def root_value(worlds, move, *, target_depth, continuation_width):
            visited.append((move, target_depth))
            if target_depth == 4:
                raise SearchExpired
            return 0.8 if move == leader else 0.0

        with patch("bot.agents.opponent_tree_agent.OpponentBeliefTree") as tree:
            tree.return_value.root_value.side_effect = root_value
            scores, depth = agent._deepen_queue(
                tree.return_value, initial_belief(), baseline,
                {baseline: 0.0, leader: 0.8, trailer: 0.0}, breadth_first=True)
        self.assertEqual(visited, [(baseline, 3), (leader, 3), (trailer, 3), (baseline, 4)])
        self.assertEqual(depth, 3)
        self.assertEqual(len(scores), 3)

    def test_opening_samples_close_moves_but_excludes_unsafe_and_weak_moves(self):
        baseline, close, unsafe, weak = map(
            chess.Move.from_uci, ("e2e4", "d2d4", "c2c4", "h2h4"))
        agent = OpeningTreeAgent.__new__(OpeningTreeAgent)
        agent.ply = 0
        agent.stats = {}
        agent.last_keys = dict.fromkeys((baseline, close, unsafe, weak), 0.5)
        agent.rng = Random(1)
        scores = {baseline: 0.20, close: 0.19, unsafe: 0.5, weak: 0.0}
        risk = {baseline: (0, 0), close: (0, 0), unsafe: (1, 0), weak: (0, 0)}
        with (patch.object(agent, "_boards", return_value=[initial_belief()[0].board]),
              patch.object(agent, "_risk_many", return_value=risk),
              patch.object(agent, "_visible_hang", return_value=False)):
            picks = {agent._final_tree_move(baseline, scores) for _ in range(20)}
        self.assertEqual(picks, {baseline, close})
