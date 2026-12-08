import sys, chess
sys.path.insert(0, '/home/user/fog-of-war-chess-bot')
from referee import FowBoard, observation
from bot.agents import REGISTRY
agent_name = sys.argv[1]
line = ["d2d4","d7d6","c1f4","c7c6","e2e3","d8a5"]
res = {}
for seed in range(int(sys.argv[2])):
    b = FowBoard()
    a = REGISTRY[agent_name](True, 180.0, 2.0, seed)
    mv = None
    for i, u in enumerate(line):
        a.observe(observation(b, chess.WHITE))
        if b.turn == chess.WHITE:
            m = a.choose_move(180.0)
            if m.uci() != u:
                print(seed, 'diverged at', i, m.uci()); break
        b.push(chess.Move.from_uci(u))
    else:
      a.observe(observation(b, chess.WHITE))
      m = a.choose_move(180.0)
      b2 = b.copy(); b2.push(m)
      lost = b2.is_attacked_by(chess.BLACK, b2.king(chess.WHITE))
      res[m.uci()] = res.get(m.uci(), 0) + 1
      print(seed, m.uci(), "LOSES" if lost else "safe", getattr(a,'counts',None), flush=True)
print(res)
