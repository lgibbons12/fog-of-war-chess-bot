"""Summarise NeuMan v13 arena games (public API, no token). Usage: v13mon.py CACHE_DIR [SEEN_FILE]"""
import json, sys, time, urllib.parse, urllib.request
from pathlib import Path
BASE = "https://6s890.lids.mit.edu/api/games"
def get(url):
    for a in range(6):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "fow-stats"}), timeout=60) as r:
                return json.load(r)
        except Exception as e:
            print("retry", a, e, file=sys.stderr); time.sleep(10)
    raise SystemExit("gave up")
cache = Path(sys.argv[1]); cache.mkdir(exist_ok=True)
rows, cursor = [], None
while True:
    q = {"white": "NeuMan", "colors": "any"}
    if cursor: q["cursor"] = cursor
    d = get(BASE + "?" + urllib.parse.urlencode(q))
    if isinstance(d, dict) and d.get("busy"): time.sleep(15); continue
    page = d.get("games") or d.get("items") or []
    rows += page
    cursor = d.get("nextCursor")
    if not cursor or not page or all(((r['whiteVersion'] if r['white']=='NeuMan' else r['blackVersion']) or 0) < 13 for r in page): break
v13 = [r for r in rows if (r['whiteVersion'] if r['white']=='NeuMan' else r['blackVersion']) == 13]
w = l = dr = 0
out = []
for r in sorted(v13, key=lambda r: r['createdAt']):
    us_w = r['white'] == 'NeuMan'
    res = r['result']
    s = 'W' if res == ('1-0' if us_w else '0-1') else ('L' if res in ('1-0', '0-1') else 'D')
    w += s == 'W'; l += s == 'L'; dr += s == 'D'
    p = cache / f"{r['id']}.json"
    if not p.exists():
        p.write_text(json.dumps(get(f"{BASE}/{r['id']}")))
    g = json.loads(p.read_text())
    fr = g.get('frames', [])
    keys = sorted(fr[1].keys()) if len(fr) > 1 else []
    # per-move think time of our side from clock fields if present
    clk = [f for f in fr[1:] if isinstance(f, dict)]
    ours = [f for i, f in enumerate(clk) if (i % 2 == 0) == us_w]
    think = []
    for f in ours:
        for k in ('thinkMs', 'elapsedMs', 'moveMs', 'timeMs'):
            if k in f: think.append(f[k] / 1000); break
    opp = r['black'] if us_w else r['white']
    ov = r['blackVersion'] if us_w else r['whiteVersion']
    t = f" think mean {sum(think)/len(think):.1f}s min {min(think):.2f}s" if think else ""
    out.append(f"{r['createdAt'][11:16]}Z {s} as {'W' if us_w else 'B'} vs {opp} v{ov}: {res} {r['reason']}, {r['plies']} plies{t}  [{r['id']}]")
print(f"v13: {w}-{dr}-{l} (W-D-L) in {len(v13)} games")
print("\n".join(out))
if v13: print("frame keys:", keys)
