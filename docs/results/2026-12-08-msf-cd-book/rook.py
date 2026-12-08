import sys, chess, collections
sys.path.insert(0, '/home/user/fog-of-war-chess-bot')
from referee import FowBoard, observation
from bot.agents import REGISTRY
mv = "e2e4 c7c6 b1c3 d7d5 e4d5 c6d5 d2d4 b8c6 c1f4 g8f6 f1e2 a7a6 g1f3 h7h5 a2a3 h5h4 h2h3 e7e5 d4e5 f6h5 f4e3 c8e6 e1g1 d8c7 f1e1 g7g6 e3c1 e8c8 e2d3 d5d4 c3a4 f8g7 c2c3 c6e5 e1e5 g7e5 f3e5 c7e5 c3d4 e5d4 c1e3 d4d3 d1d3 d8d3 a4c5 c8b8 c5d3 h8d8 d3c5 h5g7 a1c1 g7f5 c5e6 f7e6 c1e1 f5e3 e1e3 d8d6 g1h2 b7b5 e3e4 b8b7 f2f3 b7b6 e4g4 a6a5 b2b4 b6a6 b4a5 a6a5 g4h4 d6d3 h4e4 d3a3 h3h4 b5b4 e4e5 a5a4 e5e6 a4b5 e6g6 b4b3 g6g5 b3b2".split()
name, n = sys.argv[1], int(sys.argv[2])
res = collections.Counter()
for seed in range(n):
    b = FowBoard(); a = REGISTRY[name](False, 180.0, 2.0, seed)
    for u in mv[:-1]:
        a.observe(observation(b, chess.BLACK))
        m = chess.Move.from_uci(u)
        if b.turn == chess.BLACK: a.record(m)
        b.push(m)
    a.observe(observation(b, chess.BLACK))
    m = a.choose_move(120.0)
    y = b.copy(); y.push(m)
    lost = y.is_attacked_by(chess.WHITE, y.king(chess.BLACK))
    res[(m.uci(), lost)] += 1
    print(seed, m.uci(), "LOSES" if lost else "safe", flush=True)
print(dict(res))
