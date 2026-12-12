"""Accuracy of β 10's particle boards after each kind of recovery, and a 'rewind' variant that replays from older snapshots.

usage: rewind_replay.py K N_GAMES OUT.jsonl
K = how many past snapshots (resampling points) to try, newest first, before rebuilding from scratch. K=1 is today's tracker.
Arena NeuMan games; observe + record only. Truth used only for scoring.
"""
import sys, json, glob, time, random
from multiprocessing import Pool
sys.path.insert(0, "/home/user/fog-of-war-chess-bot"); sys.path.insert(0, "/tmp/rp/scripts"); import os, prior_draw
import chess
from bot.agents import REGISTRY
from bot.particles import ParticleTracker, Particle, MODELS
from referee import observation
from harness.arena_data import parse_replay, iter_positions, NEUMAN_ID

class RewindTracker(ParticleTracker):
    """ParticleTracker that keeps the last K pre-resampling snapshots and, on collapse, replays from them newest-first."""
    K = 1
    BUDGET = 2.0  # seconds for rewinding past the newest snapshot
    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self._segments = []  # (snapshot particles, obs at snapshot, history list after it)
        self.rewinds = 0; self.rewind_depths = []
    def _resample(self, obs):
        before = self.resamples
        super()._resample(obs)
        if self.resamples != before and self._checkpoint is not None:
            self._segments.append((self._checkpoint[0], self._checkpoint[1], self._history))
            self._segments = self._segments[-self.K:]
    def _reexpand(self):
        if not self._segments:
            self.reexpansion_failures += 1
            return False
        cap = self.REEXPAND_FACTOR * self.n
        start = time.perf_counter()
        for depth in range(1, len(self._segments) + 1):
            if depth > 1 and time.perf_counter() - start > self.BUDGET: break
            saved, prev_obs, _ = self._segments[-depth]
            history = [h for seg in self._segments[-depth:] for h in seg[2]]
            self._particles = [Particle(p.board.copy(stack=False), p.weight) for p in saved]
            ok = True
            for obs, ply, move in history:
                if depth > 1 and time.perf_counter() - start > self.BUDGET: ok = False; break
                self._advance(obs, ply, move, prev_obs)
                if not self._particles: ok = False; break
                if len(self._particles) > cap: self._particles = self._systematic(self._particles, cap)
                prev_obs = obs
            if ok:
                self.reexpansions += 1
                if depth > 1: self.rewinds += 1; self.rewind_depths.append(len(history))
                return True
        self.reexpansion_failures += 1
        return False

def run(args):
    path, K = args
    RewindTracker.K = K
    game = parse_replay(json.load(open(path))); side = game.white_id == NEUMAN_ID
    agent = REGISTRY["particle_ev100_prior10"](side, 180, 2, 3, strict=False)
    agent.particles = RewindTracker(side, 64, MODELS["uniform"](), random.Random(11), strict=False, recovery="reexpand")
    if os.environ.get("PROD"):
        from bot.rebuild_prior import RebuildPrior; agent.particles.rebuild_prior = RebuildPrior()
    if os.environ.get("PRIOR"): prior_draw.install(agent.particles, prior_draw.Prior(os.environ["PRIOR"], eps=float(os.environ.get("EPS", "0.05"))))
    t = agent.particles; rows = []; last = (0, 0, 0); since_rebuild = None; upd = []
    for ply, (board, move, _) in enumerate(iter_positions(game)):
        obs = observation(board, side); agent.observe(obs)
        if agent.particles is None: break
        upd.append(t.last_update_seconds)
        if (ply % 2 == 0) == side:
            cur = (t.regenerations, t.reexpansions, t.rewinds)
            kind = "rebuilt" if cur[0] > last[0] else ("rewound" if cur[2] > last[2] else ("stepped_back" if cur[1] > last[1] else "normal"))
            if cur[0] > last[0]: since_rebuild = 0
            elif since_rebuild is not None: since_rebuild += 1
            last = cur
            ps = t.particles()
            if ps:
                hid = [(sq, pc) for sq, pc in board.piece_map().items() if pc.color != side and obs[sq] == "?"]
                fen = board.board_fen()
                row = dict(game=game.id, ply=ply, kind=kind, since_rebuild=since_rebuild, n=len(ps),
                           exact=any(p.board.board_fen() == fen for p in ps), hidden=len(hid))
                if hid:
                    scores = [sum(p.board.piece_at(sq) == pc for sq, pc in hid) / len(hid) for p in ps]
                    row.update(best=max(scores), mean=sum(p.weight * s for p, s in zip(ps, scores)))
                rows.append(row)
            agent.record(move)
    return dict(game=game.id, K=K, rows=rows, depletions=t.depletions, rebuilds=t.regenerations, stepbacks=t.reexpansions,
                rewinds=t.rewinds, rewind_plies=t.rewind_depths, upd_mean=sum(upd) / max(len(upd), 1), upd_max=max(upd, default=0))

if __name__ == "__main__":
    K, n, out = int(sys.argv[1]), int(sys.argv[2]), sys.argv[3]
    files = sorted(glob.glob("/tmp/arena/data/arena-neuman/*.json"))[:n]
    with Pool(4) as p, open(out, "w") as fo:
        for r in p.imap(run, [(f, K) for f in files]):
            fo.write(json.dumps(r) + "\n"); fo.flush()
