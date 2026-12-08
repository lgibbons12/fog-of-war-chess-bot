import sys, json, hashlib, random, chess
repo = sys.argv[1]; sys.path.insert(0, repo)
from referee import FowBoard, observation
from bot.agents import REGISTRY
from bot.agents.misty_sf_agent import MistySfAgent
MistySfAgent._start_engine = lambda self: None
out = []
for line in open(sys.argv[2]).readlines()[:int(sys.argv[3])]:
    it = json.loads(line); g = json.load(open(it['path']))
    side = chess.WHITE if it['side'] == 'w' else chess.BLACK
    ag = REGISTRY['msf_cd_bc'](side, 180.0, 2.0, 0); ag.diag = False
    b = FowBoard()
    for i, f in enumerate(g['frames'][1:61]):
        ag.observe(observation(b, side)); m = chess.Move.from_uci(f['move'])
        if b.turn == side:
            fens = sorted(ag.enum.sample_root_fens(n=50, rng=random.Random(i)))
            out.append((g['id'], i, ag.enum.size, hashlib.sha256('|'.join(fens).encode()).hexdigest()[:12]))
            ag.record(m)
        b.push(m)
print(json.dumps(out))
