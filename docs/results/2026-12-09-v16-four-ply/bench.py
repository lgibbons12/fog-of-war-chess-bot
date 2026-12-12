"""Time the three- and four-ply passes on two opening positions."""
from time import perf_counter

import chess

from bot.opponent_belief_tree import OpponentBeliefTree, SearchExpired, advance, initial_belief
from referee import observation

start = initial_belief()
child = start[0].push(chess.Move.from_uci("a2a3"))
black = advance(start, (observation(child.board, chess.BLACK), None),
                chess.BLACK, 24, perf_counter() + 5, keep_history=True)[:6]
for side, worlds, moves in ((chess.WHITE, start, ("e2e4", "d2d4")),
                            (chess.BLACK, black, ("e7e5", "d7d5"))):
    planned = list(map(chess.Move.from_uci, moves))
    tree = OpponentBeliefTree(side, perf_counter() + 5)
    for width in (0, 3):
        start_time = perf_counter()
        tree.deadline = start_time + 0.65
        scores = []
        timed_out = False
        try:
            for move in planned:
                scores.append(tree.root_value(worlds, move, continuation_width=width))
        except SearchExpired:
            timed_out = True
        print(f"side={chess.COLOR_NAMES[side]} worlds={len(worlds)} depth={4 if width else 3} "
              f"seconds={perf_counter() - start_time:.3f} scores={scores} timeout={timed_out}")
