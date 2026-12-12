"""Move-for-move: replay a game, at each of our moves choose with a fixed seed and no binding
deadline; print the move. Mode set by FOW_PY_PORTS (1 = original Python paths)."""
import sys, os, chess, json, random, zlib, time, hashlib
sys.path.insert(0,'/home/user/fow-port')
from referee import FowBoard, observation
from bot.agents import REGISTRY
gid, agent, out = sys.argv[1], sys.argv[2], sys.argv[3]
rows = {}
for fn in ['/tmp/bs/v13games.txt', '/mnt/project-files/commit-dec9/arena-review/v14.txt', '/mnt/project-files/commit-dec9/arena-review/v15.txt']:
    for l in open(fn):
        p=l.rstrip('\n').split('|'); rows.setdefault(p[0], p)
p = rows[gid]; side = chess.WHITE if p[3] in ('w','white') else chess.BLACK
b = FowBoard(); ag = REGISTRY[agent](side,180.0,2.0,0); ag.diag=False; ag.max_move_s = 60.0; ag.om_budget = 30.0
f = open(out, 'w')
for i,u in enumerate(p[5].split()):
    t=time.perf_counter(); ag.observe(observation(b,side)); ot=time.perf_counter()-t
    m = chess.Move.from_uci(u)
    if b.turn == side:
        sz = ag.enum.size
        h = hashlib.sha1('|'.join(ag.enum._pstate.get_by_index(list(range(0, sz, max(1, sz // 500))))).encode()).hexdigest()[:12]
        ag.sample_rng = random.Random(zlib.crc32(f"{gid}:{i}".encode()))
        if ag.book is not None:
            pm = ag.book.played_move; ag.book.played_move = lambda mv: None
        t=time.perf_counter(); ch = ag._select(10000.0); dt=time.perf_counter()-t
        if ag.book is not None: ag.book.played_move = pm
        f.write(json.dumps(dict(ply=i, P=sz, Phash=h, move=ch.uci(), t=round(dt,2), obs=round(ot,2),
                                stats={k: str(v) for k, v in ag.stats.items()})) + '\n'); f.flush()
        ag.record(m)
        if ag.book is not None: ag.book.played_move(m)
    b.push(m)
