"""Offline move-choice variants on the collected positions (ADR 0070). Usage: analyze.py raw_*.jsonl

Every variant picks a move from the same stored Stockfish matrix, then the pick is judged on the true
board. Kinds: B blunder in an arena loss (bad = the move played), K king item, H hanging item,
T turning move (bad = move to avoid); G good move (played move was fine; checks we don't get passive).
"""
import sys, json, math, collections
import numpy as np

CAP = 1500
VALS = {'p': 1, 'n': 3, 'b': 3, 'r': 5, 'q': 9, 'k': 0}
try:
    VIEWS = json.load(open('views.json'))
except OSError:
    VIEWS = {}


def net_loss(r, mv):
    """Pawns lost if the moved piece is taken: its value minus a visible piece captured on the target."""
    v = VIEWS.get(f"{r['id']}:{r['ply']}")
    if v is None:
        return 3.0
    import chess
    m = chess.Move.from_uci(mv)
    moved = VALS.get(v[m.from_square].lower(), 0)
    tgt = v[m.to_square]
    cap = VALS.get(tgt.lower(), 0) if tgt not in '-?' else 0
    return max(0.0, moved - cap)


def load(files):
    rs = []
    import gzip
    for f in files:
        for l in (gzip.open(f, 'rt') if f.endswith('.gz') else open(f)):
            r = json.loads(l)
            if 'error' in r:
                print('ERROR row', r['id'], r['error'], file=sys.stderr)
                continue
            rs.append(r)
    return rs


def board_set(r, top, nuni, src='l'):
    """Indices into S: model top `top` (linear 'l' or net 'n') then uniform draws to `top + nuni`."""
    tags = r['S_tags']
    rank = {}
    for i, ts in enumerate(tags):
        for t in ts:
            rank[t] = i
    out, seen = [], set()
    for j in range(top):
        i = rank.get(f'{src}{j}')
        if i is not None and i not in seen:
            out.append(i); seen.add(i)
    for j in range(64):
        if len(out) >= top + nuni:
            break
        i = rank.get(f'u{j}')
        if i is not None and i not in seen:
            out.append(i); seen.add(i)
    return out


def weights(r, idx, mode, temp=1.0):
    n = len(idx)
    if mode == 'eq' or r['P'] <= 96:
        return np.full(n, 1.0 / n)
    lin = np.array(r['lin']) / temp
    ulin = np.array(r['ulin']) / temp
    m = max(lin.max(), ulin.max())
    ep = np.exp(lin - m)
    smin = lin.min()
    tail = r['P'] * np.mean(np.exp(ulin - m) * (ulin < smin)) if r['P'] > len(lin) else 0.0
    Z = ep.sum() + tail
    S_lin = np.array(r['S_lin']) / temp
    tags = r['S_tags']
    model = np.array([any(t[0] in 'ln' for t in tags[i]) for i in idx])
    p = np.exp(S_lin[idx] - m) / Z
    w = np.zeros(n)
    w[model] = p[model]
    rest = max(0.0, 1.0 - w.sum())
    if (~model).any():
        e = np.exp(S_lin[idx][~model] - S_lin[idx][~model].max())
        w[~model] = rest * e / e.sum()
    return w / w.sum()


def agg(col, w, wm, worst):
    """wm x weighted mean + (1 - wm) x lower tail. worst: ('k', k boards) or ('a', mass alpha)."""
    ok = ~np.isnan(col)
    if not ok.any():
        return None
    v, ww = col[ok], w[ok] / w[ok].sum()
    mean = float((v * ww).sum())
    if wm >= 1.0:
        return mean
    o = np.argsort(v, kind='stable')
    if worst[0] == 'k':
        k = max(1, min(len(v), worst[1]))
        tail = float(v[o[:k]].mean())
    else:
        a = worst[1]; cum = np.cumsum(ww[o]); keep = cum - ww[o] < a
        wt = ww[o][keep]; wt = wt.copy(); over = cum[keep][-1] - a
        if over > 0: wt[-1] -= over
        tail = float((v[o][keep] * wt).sum() / max(wt.sum(), 1e-12))
    return wm * mean + (1 - wm) * tail


def choose(r, cfg):
    top, nuni, src = cfg.get('mix', (64, 32, 'l'))
    idx = board_set(r, top, nuni, src)
    if not idx:
        return None
    V = np.array([[np.nan if x is None else x for x in r['V'][i]] for i in idx])
    RAW = np.array([r['RAW'][i] for i in idx])
    w = weights(r, idx, cfg.get('w', 'eq'), cfg.get('temp', 1.0))
    worst = cfg.get('worst', ('k', max(1, round(len(idx) / 32))))
    if worst[0] == 'frac':
        worst = ('k', max(1, round(len(idx) * worst[1])))
    keys, raw = {}, {}
    for j, mv in enumerate(r['moves']):
        k = agg(V[:, j], w, cfg.get('wm', 0.7), worst)
        if k is None:
            continue
        rk = r['risk'][mv]
        if cfg.get('hang', 0.0) > 0:
            share = rk['hm'] if cfg.get('hang_src', 'model') == 'model' else rk['hu'] / max(rk['nu'], 1)
            k -= cfg['hang'] * share
        if cfg.get('hang_pawn', 0.0) > 0:
            src_ = cfg.get('hang_src', 'model')
            share = rk['hm'] if src_ == 'model' else (rk['hu'] / max(rk['nu'], 1) if src_ == 'uni'
                                                      else (rk['hu'] + rk['hk']) / max(rk['nu'] + rk['nk'], 1))
            k -= cfg['hang_pawn'] * share * net_loss(r, mv)
        keys[mv] = k
        ok = ~np.isnan(V[:, j])
        raw[mv] = float(RAW[ok, j].mean())
    if not keys:
        return None
    best = max(keys, key=lambda m: (round(keys[m], 3), raw[m]))
    if cfg.get('veto', 4.0) > 0 and r['P'] > len(idx):
        nw = max(1, r['nwide'])
        sc = {m: keys[m] * max(0.0, 1.0 - cfg.get('veto', 4.0) * (r['risk'][m]['ku'] + r['risk'][m]['kx']) / nw) for m in keys}
        best = max(keys, key=lambda m: (round(sc[m], 3), raw[m]))
    return best


def tv(r, m):
    v = r['true'].get(m)
    return -CAP if v is None and False else (max(-CAP, min(CAP, v)) if v is not None else None)


VARIANTS = {
    'v15 (eq, 0.7/0.3 worst 3, 64+32)': {},
    'wm 1.0 (mean only)': dict(wm=1.0),
    'wm 0.5': dict(wm=0.5),
    'wm 0.3': dict(wm=0.3),
    'worst 1': dict(worst=('k', 1)),
    'worst 6': dict(worst=('k', 6)),
    'worst 10': dict(worst=('k', 10)),
    'wm 0.5 worst 10': dict(wm=0.5, worst=('k', 10)),
    'prob-wt, mean only': dict(w='pw', wm=1.0),
    'prob-wt, 0.7/CVaR10%': dict(w='pw', wm=0.7, worst=('a', 0.10)),
    'prob-wt, 0.5/CVaR10%': dict(w='pw', wm=0.5, worst=('a', 0.10)),
    'prob-wt, 0.5/CVaR20%': dict(w='pw', wm=0.5, worst=('a', 0.20)),
    'prob-wt T2, 0.7/CVaR10%': dict(w='pw', temp=2.0, wm=0.7, worst=('a', 0.10)),
    'eq + hang 0.3 (model-wt)': dict(hang=0.3),
    'eq + hang 0.6 (model-wt)': dict(hang=0.6),
    'eq + hang 0.3 (uniform)': dict(hang=0.3, hang_src='uni'),
    'prob-wt 0.7/CVaR10% + hang 0.3': dict(w='pw', wm=0.7, worst=('a', 0.10), hang=0.3),
    'eq + hang 0.03/pawn net (model-wt)': dict(hang_pawn=0.03),
    'eq + hang 0.05/pawn net (model-wt)': dict(hang_pawn=0.05),
    'eq + hang 0.08/pawn net (model-wt)': dict(hang_pawn=0.08),
    'eq + hang 0.05/pawn net (uniform)': dict(hang_pawn=0.05, hang_src='uni'),
    'prob-wt 0.5/CVaR10% + hang 0.05/pawn': dict(w='pw', wm=0.5, worst=('a', 0.10), hang_pawn=0.05),
    'wm 0.5 worst 10 + hang 0.05/pawn': dict(wm=0.5, worst=('k', 10), hang_pawn=0.05),
    'eq + hang 0.05/pawn net (union, = bot wide boards)': dict(hang_pawn=0.05, hang_src='union'),
    'eq + hang 0.1/pawn net (uniform)': dict(hang_pawn=0.1, hang_src='uni'),
    'wm 0.5 worst 10 + hang 0.05/pawn (uniform)': dict(wm=0.5, worst=('k', 10), hang_pawn=0.05, hang_src='uni'),
    'prob-wt 0.5/CVaR10% + hang 0.05/pawn (uniform)': dict(w='pw', wm=0.5, worst=('a', 0.10), hang_pawn=0.05, hang_src='uni'),
    'mix 96/0': dict(mix=(96, 0, 'l')),
    'mix 80/16': dict(mix=(80, 16, 'l')),
    'mix 48/48': dict(mix=(48, 48, 'l')),
    'mix 32/64': dict(mix=(32, 64, 'l')),
    'net 64 + 32': dict(mix=(64, 32, 'n')),
    'no king veto': dict(veto=0.0),
}


def main():
    rs = load(sys.argv[1:])
    kinds = sorted({r['kind'] for r in rs})
    print(f'positions {len(rs)}: ' + ', '.join(f'{k} {sum(r["kind"] == k for r in rs)}' for k in kinds))
    sc = [r for r in rs if 'scored' in r['v15_how']]
    same = sum(1 for r in sc if choose(r, {}) == r['v15'])
    print(f'sanity: offline v15 = bot v15 on {same}/{len(sc)} scored positions (bot may score fewer boards on its clock)')
    # choices
    ch = {name: [choose(r, cfg) for r in rs] for name, cfg in VARIANTS.items()}
    base = ch['v15 (eq, 0.7/0.3 worst 3, 64+32)']
    print()
    hdr = f'{"variant":34s} ' + ' '.join(f'{k + " avoid":>9s}' for k in kinds if k != 'G') + \
        f' {"kingcap":>7s} {"G kept":>7s} {"G worse":>7s} {"loss cp":>8s} {"bad-pos loss":>12s} {"vs v15 +/-":>10s}'
    print(hdr)
    for name, picks in ch.items():
        cells = []
        for k in kinds:
            if k == 'G':
                continue
            idx = [i for i, r in enumerate(rs) if r['kind'] == k]
            cells.append(f'{sum(1 for i in idx if picks[i] is not None and picks[i] != rs[i]["bad"]):4d}/{len(idx):<4d}')
        kc = sum(1 for i, r in enumerate(rs) if picks[i] and r['true'].get(picks[i]) == -10000)
        g = [i for i, r in enumerate(rs) if r['kind'] == 'G']
        kept = sum(1 for i in g if picks[i] and tv(rs[i], picks[i]) is not None and tv(rs[i], rs[i]['played']) is not None
                   and tv(rs[i], picks[i]) >= tv(rs[i], rs[i]['played']) - 50)
        worse = sum(1 for i in g if picks[i] and tv(rs[i], picks[i]) is not None and tv(rs[i], rs[i]['played']) is not None
                    and tv(rs[i], picks[i]) < tv(rs[i], rs[i]['played']) - 150)
        loss = []
        bad_loss = []
        for i, r in enumerate(rs):
            vals = [tv(r, m) for m in r['moves'] if tv(r, m) is not None]
            if not vals or picks[i] is None or tv(r, picks[i]) is None:
                continue
            l_ = max(vals) - tv(r, picks[i])
            loss.append(l_)
            if r['kind'] != 'G':
                bad_loss.append(l_)
        better = sum(1 for i, r in enumerate(rs) if picks[i] and base[i] and tv(r, picks[i]) is not None and tv(r, base[i]) is not None
                     and tv(r, picks[i]) > tv(r, base[i]) + 100)
        worse_b = sum(1 for i, r in enumerate(rs) if picks[i] and base[i] and tv(r, picks[i]) is not None and tv(r, base[i]) is not None
                      and tv(r, picks[i]) < tv(r, base[i]) - 100)
        print(f'{name:34s} ' + ' '.join(f'{c:>9s}' for c in cells) +
              f' {kc:7d} {kept:4d}/{len(g):<3d} {worse:7d} {np.mean(loss):8.0f} {np.mean(bad_loss):12.0f} {better:4d}/{worse_b:<4d}')
    print('\nblunder items (B): game move -> v15 | best two variants (true-board cp after the move)')
    A, Bv = 'wm 0.5 worst 10 + hang 0.05/pawn (uniform)', 'prob-wt 0.5/CVaR10% + hang 0.05/pawn (uniform)'
    for i, r in enumerate(rs):
        if r['kind'] != 'B':
            continue
        f = lambda m: f"{m}({tv(r, m)})" if m else '-'
        print(f"  {r['id']} ply {r['ply']:3d} |P|={r['P']:>8d}: {f(r['bad']):18s} v15 {f(base[i]):18s} A {f(ch[A][i]):18s} B {f(ch[Bv][i])}")
    print('\nmean true-board loss difference vs v15 (cp, negative = better), 95% bootstrap CI over games:')
    rng = np.random.default_rng(0)
    games = sorted({r['id'] for r in rs})
    for name, picks in ch.items():
        d = collections.defaultdict(list)
        for i, r in enumerate(rs):
            a, b = tv(r, picks[i]) if picks[i] else None, tv(r, base[i]) if base[i] else None
            if a is not None and b is not None:
                d[r['id']].append(b - a)
        allv = [x for g in games for x in d[g]]
        bs = []
        for _ in range(2000):
            gs = rng.choice(games, len(games))
            v = [x for g in gs for x in d[g]]
            bs.append(np.mean(v) if v else 0)
        print(f'  {name:48s} {np.mean(allv):7.1f}  [{np.percentile(bs, 2.5):6.1f}, {np.percentile(bs, 97.5):6.1f}]')
    print('\navoid = picked a move other than the bad one; kingcap = pick leaves our king capturable on the true board;')
    print('G kept = within 50 cp of the (fine) game move on the true board; G worse = >150 cp worse; loss cp = mean')
    print(f'true-board loss vs the best legal move (evals capped at +-{CAP}); vs v15 +/- = positions >100 cp better / worse.')


if __name__ == '__main__':
    main()
