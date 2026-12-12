import sys, chess
sys.path.insert(0, '/home/user/fog-of-war-chess-bot')
from referee import FowBoard, observation
from bot.agents import REGISTRY
line = ["d2d4","d7d6","c1f4","c7c6","e2e3","d8a5"]
b = FowBoard(); a = REGISTRY['msf_cd'](True,180.0,2.0,0)
for u in line:
    a.observe(observation(b, chess.WHITE))
    if b.turn == chess.WHITE: a.choose_move(180.0)
    b.push(chess.Move.from_uci(u))
a.observe(observation(b, chess.WHITE))
print("obs", observation(b, chess.WHITE))
for n in (32, 500, 5000):
    bs = a._boards(n)
    uniq = {x.fen() for x in bs}
    bad = 0
    for x in bs:
        y = x.copy(); y.push(chess.Move.from_uci("f1d3"))
        bad += y.is_attacked_by(chess.BLACK, y.king(chess.WHITE))
    print(n, len(bs), "unique", len(uniq), "Bd3 loses on", bad)
