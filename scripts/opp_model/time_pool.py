import sys,json,time,chess,numpy as np
sys.path.insert(0,'.')
from referee import FowBoard, observation
from bot.agents import REGISTRY
from bot.agents.misty_sf_agent import MistySfAgent
from bot.opp_model import move_table
MistySfAgent._start_engine=lambda self: None
g=json.load(open('/root/work/losses/cnbwa9qa.json')); moves=[f['move'] for f in g['frames'][1:]]
side=chess.WHITE; ag=REGISTRY['msf_om5'](side,180.0,2.0,0); ag.diag=False; b=FowBoard()
for i,u in enumerate(moves[:109]):
    v=observation(b,side); ag.observe(v); m=chess.Move.from_uci(u)
    if b.turn==side:
        if i==108:
            print('|P|',ag.enum.size)
            table=move_table(ag._om_w, ag.tracker.current, ag._om_mem, side, ag.ply)
            for k in (1000,2000,3000,5000):
                ts=[]
                for rep in range(3):
                    t0=time.perf_counter(); idx,lin,_=ag.enum._pstate.score_top_k(table,k,5.0); t1=time.perf_counter()
                    bs=[chess.Board(f) for f in ag.enum._pstate.get_by_index(list(idx))]; t2=time.perf_counter()
                    s=ag._om_nn.scores(bs,np.asarray(lin,np.float32),ag.tracker.current,ag._om_mem,side,ag.ply,ag.enum.size); t3=time.perf_counter()
                    ts.append((t1-t0,t2-t1,t3-t2))
                a=np.median(np.array(ts),0); print(f'k={k}: scan {a[0]:.3f}s, fen->board {a[1]:.3f}s, net {a[2]:.3f}s, total {a.sum():.3f}s')
        ag.record(m)
    b.push(m)
