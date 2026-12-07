"""Learned-placement draw for ParticleTracker._regenerate (experimental, eval only)."""
import bisect, json
import chess
from bot.particles import ParticleTracker, SYMBOL_TYPES
TYPES = "PNBRQK"
ALL = frozenset(TYPES)

class Prior:
    def __init__(self, path, eps=0.1, visible_weight=1.0, smooth=0.5):
        d = json.load(open(path)); self.edges = d["edges"]; self.eps = eps; self.vw = visible_weight
        # p[b][o][t][sq] per-piece distribution over (type, square), normalized per (bucket, origin)
        self.p = []
        for b in d["counts"]:
            pb = []
            for o in b:
                tot = sum(sum(r) for r in o) + smooth * 64 * 6
                pb.append([[(x + smooth) / tot for x in r] for r in o])
            self.p.append(pb)
    def bucket(self, ply):
        for i, e in enumerate(self.edges):
            if ply < e: return i

def origins(types):
    if types == ALL: return range(6)
    if "P" in types: return [0]
    return [TYPES.index(t) for t in types]

def weighted_draw(self, base, hyps, visible_enemy, enemy):
    """Like ParticleTracker._draw, but each hypothesis picks (square, type) jointly with learned weights."""
    pr = self.prior; b = self._prior_bucket
    if getattr(self, "_prior_cache_key", None) != id(hyps):
        tables = []
        for h in hyps:
            opts, ws = [], []
            sqs = list(chess.scan_forward(h.squares)); types = sorted(h.types)
            for sq in sqs:
                if sq in visible_enemy:
                    k = visible_enemy[sq].upper()
                    if k in h.types: opts.append((sq, k)); ws.append(None)
                    continue
                rel = sq if enemy == chess.WHITE else chess.square_mirror(sq)
                for t in types:
                    w = sum(pr.p[b][o][TYPES.index(t)][rel] for o in origins(h.types))
                    opts.append((sq, t)); ws.append(w)
            hid = [w for w in ws if w is not None]; s = sum(hid) or 1.0; n_hid = len(hid) or 1
            final = [pr.vw / max(1, sum(1 for w in ws if w is None)) if w is None else
                     (1 - pr.eps) * w / s + pr.eps / n_hid for w in ws]
            cum, acc = [], 0.0
            for w in final: acc += w; cum.append(acc)
            tables.append((opts, cum))
        self._prior_tables = tables; self._prior_cache_key = id(hyps)
    board = base.copy(stack=False); taken = set(); kings = 0
    for opts, cum in self._prior_tables:
        if not opts: return None
        pick = None
        for _ in range(8):
            i = bisect.bisect_left(cum, self.rng.random() * cum[-1]); i = min(i, len(opts) - 1)
            if opts[i][0] not in taken: pick = opts[i]; break
        if pick is None:
            free = [(o, cum[j] - (cum[j - 1] if j else 0.0)) for j, o in enumerate(opts) if o[0] not in taken]
            if not free: return None
            tot = sum(w for _, w in free); r = self.rng.random() * tot
            for o, w in free:
                r -= w
                if r <= 0: pick = o; break
            else: pick = free[-1][0]
        sq, kind = pick
        taken.add(sq); kings += kind == "K"
        board.set_piece_at(sq, chess.Piece(SYMBOL_TYPES[kind], enemy))
    if kings != 1 or not set(visible_enemy) <= taken: return None
    return board

def install(tracker, prior):
    """Make ``tracker`` rebuild with learned placement weights (bucket from the rebuild ply; tables rebuilt per call)."""
    tracker.prior = prior
    tracker._draw = weighted_draw.__get__(tracker)
    orig = tracker._regenerate
    def regen(obs, ply, possibility, our_rights):
        tracker._prior_bucket = prior.bucket(ply); tracker._prior_cache_key = None
        return orig(obs, ply, possibility, our_rights)
    tracker._regenerate = regen
