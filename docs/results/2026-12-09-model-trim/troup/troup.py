import sys, json, random, zlib, time
sys.path.insert(0, '/home/user/fog-of-war-chess-bot')
import chess, chess.engine
from referee import FowBoard, observation
from bot.agents import REGISTRY
SF = '/home/user/fog-of-war-chess-bot/bot/engine_bin/stockfish-linux-x86-64-universal'
agent = sys.argv[1]
TURN = {'obirccc5': {37: 'c5'}, 'bzpn9hdh': {56: 'f3', 58: 'd3'}}
games = {}
for l in open('/mnt/project-files/commit-dec9/arena-review/v14.txt'):
    p = l.rstrip('\n').split('|')
    if p[0] in TURN: games[p[0]] = p
eng = chess.engine.SimpleEngine.popen_uci(SF)
def judge(b, m, side):
    a = b.copy(stack=False); a.push(m); k = a.king(side)
    if k is None or a.is_attacked_by(not side, k): return 'kingcap', -10000
    info = eng.analyse(a, chess.engine.Limit(nodes=200000)); return 'ok', info['score'].pov(side).score(mate_score=10000)
for gid, p in games.items():
    side = chess.WHITE if p[3] in ('w', 'white') else chess.BLACK
    b = FowBoard(); ag = REGISTRY[agent](side, 180.0, 2.0, 0); ag.diag = False
    cap = {}; o_om, o_b = ag._om_boards, ag._boards
    def om_boards(nb, deadline=None, _o=o_om):
        r = _o(nb, deadline); cap.setdefault('score', r); return r
    def boards(nb, _o=o_b):
        r = _o(nb)
        if nb == ag.sf_boards: cap.setdefault('score', r)
        else: cap['wide'] = r
        return r
    ag._om_boards, ag._boards = om_boards, boards
    trims = []
    if hasattr(ag, '_model_trim'):
        ot = ag._model_trim
        def mt(_o=ot):
            trims.append((ag.ply, ag.enum.size)); _o()
        ag._model_trim = mt
    for i, u in enumerate(p[5].split()):
        before = ag.enum.downsample_count if hasattr(ag.enum, 'downsample_count') else 0
        ag.observe(observation(b, side))
        m = chess.Move.from_uci(u)
        if b.turn == side:
            if i + 1 in TURN[gid]:
                sq = chess.parse_square(TURN[gid][i + 1]); pc = b.piece_at(sq)
                tf = b.board_fen(); sz = ag.enum.size
                allp = ag.enum._pstate.all_positions() if sz <= 1_000_000 else []
                inP = tf in {x.split(' ')[0] for x in allp}
                withpc = sum(1 for x in allp if chess.Board(x).piece_at(sq) == pc) if allp else None
                cap.clear(); ag.sample_rng = random.Random(zlib.crc32(f"{gid}:{i}".encode()))
                if ag.book is not None:
                    pm = ag.book.played_move; ag.book.played_move = lambda mv: None
                ch = ag._select(120.0)
                if ag.book is not None: ag.book.played_move = pm
                sb = cap.get('score') or []; wb = cap.get('wide') or []
                kc, sc = judge(b, ch, side); kg, sg = judge(b, m, side)
                print(json.dumps(dict(agent=agent, id=gid, ply=i, game_move=u, hidden=f"{pc.symbol() if pc else None}{TURN[gid][i + 1]}",
                    P=sz, caps_so_far=ag.enum.downsample_count, model_trims=trims[:], true_in_P=inP,
                    P_with_attacker=withpc, sf_boards=len(sb), true_in_sf=any(x.board_fen() == tf for x in sb),
                    sf_with_attacker=sum(x.piece_at(sq) == pc for x in sb), wide_boards=len(wb),
                    wide_with_attacker=sum(x.piece_at(sq) == pc for x in wb),
                    choice=ch.uci(), choice_true=(kc, sc), game_true=(kg, sg), stats={k: ag.stats.get(k) for k in ('om_king', 'soft_veto')})), flush=True)
            ag.record(m)
            if ag.book is not None: ag.book.played_move(m)
        b.push(m)
eng.quit()
