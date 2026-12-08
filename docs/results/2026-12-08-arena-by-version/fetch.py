import json, sys, time, urllib.request, urllib.parse
out = sys.argv[1]
base = "https://6s890.lids.mit.edu/api/games"
games, cursor = [], None
while True:
    q = {"white": "NeuMan", "colors": "any"}
    if cursor: q["cursor"] = cursor
    url = base + "?" + urllib.parse.urlencode(q)
    for attempt in range(8):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "fow-stats"}), timeout=60) as r:
                data = json.load(r)
            break
        except Exception as e:
            print("retry", attempt, e, file=sys.stderr); time.sleep(15)
    else:
        raise SystemExit("gave up")
    if isinstance(data, dict) and data.get("busy"):
        time.sleep(15); continue
    items = data.get("games") or data.get("items") or data.get("data") or []
    games += items
    cursor = data.get("nextCursor")
    print(len(games), cursor, file=sys.stderr)
    if not cursor or not items: break
json.dump(games, open(out, "w"))
print("total", len(games))
