"""For hybrid losses by king capture: what did the guard know at the losing move?"""
import sys, json, glob, collections
sys.path.insert(0, "/home/user/fog-of-war-chess-bot")
import chess
from referee import FowBoard, fow_moves
C = collections.Counter()
for f in glob.glob("/tmp/hq/replays/*/seed*/*.json"):
    g = json.load(open(f)); fr = g["frames"]
    if g["reason"] != "King capturable": continue
    pre = FowBoard()
    for x in fr[1:-1]: pre.push(chess.Move.from_uci(x["move"]))
    loser = pre.turn; name = g["white"] if loser else g["black"]
    if not name.startswith("hybrid"): continue
    safe = any((lambda c: (c.push(m), c.king(loser) is not None and not c.attackers(not loser, c.king(loser)))[1])(pre.copy(stack=False)) for m in fow_moves(pre))
    if not safe: C[(name, "no safe move")] += 1; continue
    d = fr[-1].get("decision") or {}
    if d.get("search_roots") == 1 and not d.get("guard_applied"): kind = "one root"
    elif d.get("guard_applied"): kind = "guard active, still lost (tracker missed attacker)"
    else: kind = "guard silent: every move possibly exposed (or all clean)"
    C[(name, kind)] += 1
    C[(name, "depleted" if d.get("belief_depleted") else "belief ok")] += 1
for k, v in sorted(C.items()): print(k, v)
