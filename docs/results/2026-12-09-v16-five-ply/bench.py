"""Measure cumulative deepening time on six opening histories."""
from time import perf_counter

import chess

from bot.opponent_belief_tree import OpponentBeliefTree, SearchExpired, advance, initial_belief
from referee import observation

start = initial_belief()
position = start[0].push(chess.Move.from_uci("a2a3"))
worlds = advance(start, (observation(position.board, chess.BLACK), None), chess.BLACK,
                 24, perf_counter() + 5, keep_history=True)[:6]
tree = OpponentBeliefTree(chess.BLACK, perf_counter() + 0.65)
moves = [chess.Move.from_uci(uci) for uci in ("e7e5", "d7d5")]
for move in moves:
    tree.root_value(worlds, move)

started = perf_counter()
tree.deadline = started + 1
for depth in (4, 5):
    try:
        scores = [tree.root_value(worlds, move, continuation_width=3, fifth_ply=depth == 5)
                  for move in moves]
    except SearchExpired:
        print(depth, "timeout")
        break
    assert all(score is not None for score in scores)
    print(depth, round(perf_counter() - started, 3), scores)
