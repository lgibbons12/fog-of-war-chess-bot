import sys, chess, random
sys.path.insert(0,'/home/user/fog-of-war-chess-bot')
from referee import FowBoard, observation
from bot.agents import REGISTRY
moves, side_c, target = sys.argv[1].split(), sys.argv[2], int(sys.argv[3])
side = chess.WHITE if side_c=='w' else chess.BLACK
b=FowBoard(); ag=REGISTRY['msf_om1'](side,180.0,2.0,0); ag.diag=True; ag.om_king=2000; ag.veto_visible=True
for i,u in enumerate(moves):
    m=chess.Move.from_uci(u); ag.observe(observation(b,side))
    if b.turn==side:
        if i==target:
            print('obs', observation(b,side)); print('P size', ag.enum.size)
            truth=b.board_fen()
            allb=[chess.Board(f) for f in ag.enum.sample_root_fens(n=5000, rng=random.Random(1))]
            print('uniform 5000: share with W bishop on c4:', sum(1 for x in allb if x.piece_at(chess.C4)==chess.Piece(chess.BISHOP,True))/len(allb))
            orig=ag._risk; calls={}
            def risk(bs, mv):
                r=orig(bs, mv)
                if len(bs)>=400: calls[mv.uci()]=(r[0], len(bs))
                return r
            ag._risk=risk
            wide=ag._om_king_boards(ag._boards(512))
            print('model top boards with Bc4:', sum(1 for x in wide[512:] if x.piece_at(chess.C4)==chess.Piece(chess.BISHOP,True)), 'of', len(wide)-512)
            ag.sample_rng=random.Random(0)
            if ag.book is not None: ag.book.played_move=lambda x:None
            ch=ag._select(120.0)
            ks=sorted(ag.last_keys.items(), key=lambda kv:-kv[1])
            print('chose', ch.uci())
            for k,v in ks[:10]: print(' ',k.uci(), round(v,3), calls.get(k.uci()))
            print('  e8g8', round(ag.last_keys.get(chess.Move.from_uci('e8g8'),-1),3), calls.get('e8g8'))
            break
        ag.record(m)
        if ag.book is not None: ag.book.played_move(m)
    b.push(m)
