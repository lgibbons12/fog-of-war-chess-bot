"""Where v7 lost material: each opponent capture of our piece, scored on the true board.

python -I docs/results/2026-12-08-v7-review/material_events.py data/arena-v7 > docs/results/2026-12-08-v7-review/material_events.txt

For each capture of ours: victim, capturer, whether the capturer stood on a square we could
see just before our previous move (a 'visible' threat we walked into or ignored), whether we
recaptured on the next ply, and the net loss of that exchange.
"""
from __future__ import annotations
import json, pathlib, sys, collections
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3]))
import chess
from referee import FowBoard, observation

VAL = {1: 1, 2: 3, 3: 3, 4: 5, 5: 9, 6: 0}

def main(folder):
    tot = collections.Counter(); per_game = {}
    for path in sorted(pathlib.Path(folder).glob("*.json")):
        if path.name == "leaderboard.json":
            continue
        g = json.loads(path.read_text())
        white = g["white"] == "NeuMan"; us = chess.WHITE if white else chess.BLACK
        res = g["result"]; outcome = "D" if res == "1/2-1/2" else ("W" if (res == "1-0") == white else "L")
        moves = [chess.Move.from_uci(f["move"]) for f in g["frames"][1:]]
        b = FowBoard(); boards = [b.copy(stack=False)]
        for m in moves:
            b.push(m); boards.append(b.copy(stack=False))
        c = collections.Counter()
        for k, m in enumerate(moves):
            pre = boards[k]
            if pre.turn == us:
                continue
            victim = pre.piece_at(m.to_square)
            if victim is None or victim.color != us:
                continue
            capturer = pre.piece_at(m.from_square)
            # visibility of the capturer's square before our previous move
            vis = None
            if k >= 1:
                vis = observation(boards[k - 1], us)[m.from_square] != "?"
            # did we take back on that square next ply?
            back = 0
            if k + 1 < len(moves) and moves[k + 1].to_square == m.to_square:
                back = VAL[capturer.piece_type]
            net = VAL[victim.piece_type] - back
            key = ("visible" if vis else "hidden")
            c[key + "_net"] += net; c[key + "_n"] += 1
            if net >= 3:
                c[key + "_big"] += 1
        per_game[g["id"]] = (outcome, dict(c))
        for kk, vv in c.items():
            tot[(outcome, kk)] += vv
    for gid, (o, c) in per_game.items():
        print(gid, o, c)
    print()
    for o in "WL":
        print(o, {k[1]: v for k, v in sorted(tot.items()) if k[0] == o})

if __name__ == "__main__":
    main(sys.argv[1])
