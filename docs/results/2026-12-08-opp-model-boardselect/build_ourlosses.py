"""Quiz items from NeuMan's arena losses as v11 (msf_cd) and v12 (msf_cd_bc), public API, no token.

    python build_ourlosses.py CACHE_DIR OUT.jsonl [EXTRA_IDS...]

Pages https://6s890.lids.mit.edu/api/games?white=NeuMan&colors=any (as arena-by-version/fetch.py does), keeps
games NeuMan lost while on version 11 or 12, downloads each game (/api/games/<id>, cached in CACHE_DIR) and
marks items exactly as overnight-variants/build.py does (K: last move left the king capturable while a safe
move existed; H: a queen/rook lost next ply to an unseen capturer while an alternative avoided it), mover =
NeuMan. All items are kept (no sampling). EXTRA_IDS are only downloaded into the cache (used to rebuild
the 111-item quiz). The API gives no Elo: elo_opp is 0; ``opp`` and ``version`` are recorded instead.
"""
import json, os, sys, time, urllib.parse, urllib.request
from pathlib import Path
import chess
sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from referee import FowBoard, observation  # noqa: E402

BASE = "https://6s890.lids.mit.edu/api/games"
V = {1: 1, 2: 3, 3: 3, 4: 5, 5: 9, 6: 100}


def get(url):
    for attempt in range(8):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "fow-stats"}), timeout=60) as r:
                return json.load(r)
        except Exception as e:  # noqa: BLE001
            print("retry", attempt, e, file=sys.stderr)
            time.sleep(10)
    raise SystemExit("gave up on " + url)


def king_bad(b, m, side):
    a = b.copy(stack=False); a.push(m); k = a.king(side)
    return k is None or a.is_attacked_by(not side, k)


def heavy_hang(a, side):
    for sq in a.pieces(chess.QUEEN, side) | a.pieces(chess.ROOK, side):
        att = a.attackers(not side, sq)
        if not att:
            continue
        if min(V[a.piece_type_at(q)] for q in att) < V[a.piece_type_at(sq)] or not a.attackers(side, sq):
            return True
    return False


def items_from(g, loser):
    """Copy of overnight-variants/build.py items_from with want_side = loser."""
    moves = [f['move'] for f in g['frames'][1:]]
    if g.get('reason') != 'King capturable' or g['result'] not in ('1-0', '0-1'):
        return []
    if loser != (chess.BLACK if g['result'] == '1-0' else chess.WHITE):
        return []
    out, b = [], FowBoard()
    for i, u in enumerate(moves):
        m = chess.Move.from_uci(u)
        if b.turn == loser:
            legal = list(b.generate_pseudo_legal_moves())
            if i >= len(moves) - 2 and king_bad(b, m, loser):
                if any(not king_bad(b, x, loser) for x in legal):
                    out.append(dict(kind='K', ply=i, bad=u))
            elif i + 1 < len(moves):
                a = b.copy(stack=False); a.push(m)
                r = chess.Move.from_uci(moves[i + 1])
                cap = a.piece_at(r.to_square)
                view = observation(b, loser)
                if (cap is not None and cap.color == loser and cap.piece_type in (chess.QUEEN, chess.ROOK)
                        and view[r.from_square] == '?' and heavy_hang(a, loser)):
                    for x in legal:
                        c = b.copy(stack=False); c.push(x)
                        if not king_bad(b, x, loser) and not heavy_hang(c, loser):
                            out.append(dict(kind='H', ply=i, bad=u))
                            break
        b.push(m)
    for it in out:
        it.update(id=g['id'], side='w' if loser else 'b', moves=' '.join(moves[:it['ply'] + 1]))
    return out


def game(cache, gid):
    p = cache / f"{gid}.json"
    if not p.exists():
        p.write_text(json.dumps(get(f"{BASE}/{gid}")))
    return json.loads(p.read_text())


def main():
    cache, out = Path(sys.argv[1]), Path(sys.argv[2])
    cache.mkdir(parents=True, exist_ok=True)
    for gid in sys.argv[3:]:
        game(cache, gid)
    rows, cursor = [], None
    while True:
        q = {"white": "NeuMan", "colors": "any"}
        if cursor:
            q["cursor"] = cursor
        data = get(BASE + "?" + urllib.parse.urlencode(q))
        if isinstance(data, dict) and data.get("busy"):
            time.sleep(15); continue
        page = data.get("games") or data.get("items") or data.get("data") or []
        rows += page
        cursor = data.get("nextCursor")
        if not cursor or not page:
            break
    items, losses = [], 0
    for r in rows:
        us = chess.WHITE if r['white'] == 'NeuMan' else chess.BLACK
        ver = r['whiteVersion'] if us else r['blackVersion']
        lost = r['result'] == ('0-1' if us else '1-0')
        if ver not in (11, 12) or not lost:
            continue
        losses += 1
        g = game(cache, r['id'])
        opp = r['black'] if us else r['white']
        for it in items_from(g, us):
            it.update(elo_opp=0, src='ours', opp=opp, version=ver, reason=r['reason'])
            items.append(it)
    with open(out, 'w') as f:
        for it in sorted(items, key=lambda x: (x['version'], x['id'], x['ply'])):
            f.write(json.dumps(it) + '\n')
    print(f"{len(rows)} games listed, {losses} v11/v12 losses, {len(items)} items "
          f"(K {sum(i['kind'] == 'K' for i in items)}, H {sum(i['kind'] == 'H' for i in items)})")


if __name__ == '__main__':
    main()
