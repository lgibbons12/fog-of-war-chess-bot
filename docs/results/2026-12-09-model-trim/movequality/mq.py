"""Move quality per trim split on our loss games that hit the 1M cap (ADR 0066).
Replays the game with the given agent (its own belief path), and at each of our moves from the
first cap event on, asks the agent for its move and judges it on the TRUE board
(king capturable / Stockfish eval, enemy to move, 100k nodes). Also: true board in P?
Usage: mq.py agent out.jsonl"""
import sys, json, random, zlib, time
sys.path.insert(0, '/home/user/fog-of-war-chess-bot')
import chess, chess.engine
from referee import FowBoard, observation
from bot.agents import REGISTRY
SF = '/home/user/fog-of-war-chess-bot/bot/engine_bin/stockfish-linux-x86-64-universal'
agent, out = sys.argv[1], sys.argv[2]
GAMES = {'ahj33tsz': ('b', 19), 'qvrrk3t0': ('b', 41), 'r65rwdjw': ('b', 13), 'lv6nmh6f': ('b', 43), '337r13t5': ('b', 17)}
moves = {}
for l in open('/tmp/bs/v13games.txt'):
    p = l.rstrip('\n').split('|'); moves[p[0]] = p[5]
for l in open('/tmp/bs/g_turn.jsonl'):
    r = json.loads(l); moves.setdefault(r['id'], r['moves'])
eng = chess.engine.SimpleEngine.popen_uci(SF)
def judge(b, m, side):
    a = b.copy(stack=False); a.push(m)
    k = a.king(side)
    if k is None or a.is_attacked_by(not side, k): return 'kingcap', -10000
    if a.king(not side) is None: return 'win', 10000
    try:
        info = eng.analyse(a, chess.engine.Limit(nodes=100000)); return 'ok', info['score'].pov(side).score(mate_score=10000)
    except Exception: return 'err', None
f = open(out, 'a')
for gid, (sd, first) in GAMES.items():
    side = chess.WHITE if sd == 'w' else chess.BLACK
    b = FowBoard(); ag = REGISTRY[agent](side, 180.0, 2.0, 0); ag.diag = False
    try:
        for i, u in enumerate(moves[gid].split()):
            t = time.perf_counter(); ag.observe(observation(b, side)); ot = time.perf_counter() - t
            m = chess.Move.from_uci(u)
            if b.turn == side:
                if i >= first - 1:
                    tf = b.board_fen(); sz = ag.enum.size
                    inP = tf in {x.split(' ')[0] for x in ag.enum._pstate.all_positions()} if 0 < sz <= 1_000_000 else None
                    ag.sample_rng = random.Random(zlib.crc32(f"{gid}:{i}".encode()))
                    if ag.book is not None:
                        pm = ag.book.played_move; ag.book.played_move = lambda mv: None
                    t = time.perf_counter(); ch = ag._select(120.0); dt = time.perf_counter() - t
                    if ag.book is not None: ag.book.played_move = pm
                    kc, sc = judge(b, ch, side); kg, sg = judge(b, m, side)
                    f.write(json.dumps(dict(agent=agent, id=gid, ply=i, P=sz, inP=inP, move=ch.uci(), game=u,
                                            res=kc, sf=sc, game_res=kg, game_sf=sg, t=round(dt, 2), obs_t=round(ot, 2))) + '\n'); f.flush()
                ag.record(m)
                if ag.book is not None: ag.book.played_move(m)
            b.push(m)
    except Exception as e:
        f.write(json.dumps(dict(agent=agent, id=gid, error=repr(e))) + '\n'); f.flush()
eng.quit()
