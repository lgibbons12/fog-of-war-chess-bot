# Replay-driven smoke test: msf_om1 picks a move (with Stockfish) at our turns of real arena games;
# the game continues with the real move. Prints per-move diag (stderr) summary.
import sys, json, time, chess
sys.path.insert(0, '.')
from referee import FowBoard, observation
from bot.agents import REGISTRY
name = sys.argv[1]; n_games = int(sys.argv[2])
lines = open('/tmp/om/list2.jsonl').readlines()
tot = []; om_hit = 0; om_n = 0
for line in lines[100:100 + n_games]:
    it = json.loads(line); g = json.load(open(it['path']))
    side = chess.WHITE if it['side'] == 'w' else chess.BLACK
    ag = REGISTRY[name](side, 180.0, 2.0, 0); ag.diag = False
    b = FowBoard()
    for i, f in enumerate(g['frames'][1:81]):
        ag.observe(observation(b, side)); m = chess.Move.from_uci(f['move'])
        if b.turn == side:
            t0 = time.perf_counter(); mv = ag.choose_move(120.0); dt = time.perf_counter() - t0
            tot.append(dt)
            if 'om' in ag.stats:
                om_n += 1
                true_fen = b.fen().split()[0]
                print(f"ply {i} P={ag.enum.size} om={ag.stats['om']} t={dt:.2f}", file=sys.stderr)
            ag.record(m)
        b.push(m)
print(f"{name}: {len(tot)} moves, mean {sum(tot)/len(tot):.2f}s, max {max(tot):.2f}s, om used {om_n}")
