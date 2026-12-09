"""Our observation string at each collected position (what the bot sees; no hidden information)."""
import sys, json, os
sys.path.insert(0, os.path.abspath('../../..'))
import chess
from referee import FowBoard, observation
items = {json.loads(l)['id']: json.loads(l) for l in open('items.jsonl')}
out = {}
for g in items.values():
    side = chess.WHITE if g['side'] == 'w' else chess.BLACK
    b = FowBoard()
    for i, u in enumerate(g['moves'].split()):
        if i in g['plies']:
            out[f"{g['id']}:{i}"] = observation(b, side)
        b.push(chess.Move.from_uci(u))
json.dump(out, open('views.json', 'w'))
print(len(out))
