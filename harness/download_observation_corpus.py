"""Cache a deterministic, matchup-balanced sample before the v21 holdout."""
import argparse
from collections import defaultdict, deque
import json
from pathlib import Path
import random
import re
import subprocess
import time
from urllib.parse import urlencode

BASE = "https://6s890.lids.mit.edu"
LAST = 0.0
NORMAL = {"King capturable", "Threefold repetition", "50-move rule", "No legal moves", "Move limit reached"}


def get(route):
    global LAST
    for attempt in range(6):
        time.sleep(max(0.0, LAST + 1.08 - time.monotonic()))
        response = subprocess.run(
            ["curl", "-sS", "--max-time", "25", "--write-out", "\n%{http_code}",
             BASE + route], capture_output=True,
        )
        LAST = time.monotonic()
        body, _, code = response.stdout.rpartition(b"\n")
        if response.returncode == 0 and code == b"200":
            return json.loads(body)
        if attempt == 5 or (response.returncode == 0 and code not in {b"429", b"502", b"503", b"504"}):
            raise RuntimeError(f"Fetch failed for {route}: HTTP {code.decode(errors='replace')}")
        time.sleep(min(2 ** (attempt + 1), 12))


def sample(before, pool_size):
    query = {"sort": "played", "order": "desc", "limit": 100, "colors": "fixed"}
    pairs = defaultdict(list)
    seen = set()
    while len(seen) < pool_size:
        page = get("/api/games?" + urlencode(query))
        if len(seen) == 0:
            print(f"Scanning games near {page['games'][-1]['createdAt']}", flush=True)
        for game in page["games"]:
            key = game["id"]
            if key in seen or game["createdAt"] >= before or game["reason"] not in NORMAL:
                continue
            white, black = game["white"], game["black"]
            if white == black:
                continue
            seen.add(key)
            pairs[tuple(sorted((white, black)))].append(key)
        if not page["nextCursor"]:
            break
        query["cursor"] = page["nextCursor"]
    print(f"Found {len(seen)} eligible listings across {len(pairs)} matchups", flush=True)
    rng = random.Random(21)
    queues = []
    for ids in pairs.values():
        rng.shuffle(ids)
        queues.append(deque(ids))
    rng.shuffle(queues)
    ordered = []
    while queues:
        for queue in queues:
            ordered.append(queue.popleft())
        queues = [queue for queue in queues if queue]
    return ordered


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--before", required=True)
    parser.add_argument("--games", type=int, required=True)
    parser.add_argument("--pool-size", type=int, default=1800)
    args = parser.parse_args()
    if args.games < 1 or args.pool_size < args.games:
        parser.error("The listing pool must be at least as large as the replay sample")
    args.output.mkdir(parents=True, exist_ok=True)
    manifest = args.output / "sample.json"
    if manifest.exists():
        saved = json.loads(manifest.read_text())
        assert (saved["before"], saved["pool_size"]) == (args.before, args.pool_size)
        order = saved["ordered_ids"]
    else:
        order = sample(args.before, args.pool_size)
        manifest.write_text(json.dumps(dict(before=args.before, pool_size=args.pool_size, ordered_ids=order)))
    count = 0
    for key in order:
        if not re.fullmatch(r"[a-z0-9]{8}", key):
            raise ValueError(f"Invalid arena game ID {key!r}")
        path = args.output / (key + ".json")
        if not path.exists():
            try:
                replay = get("/api/games/" + key)
            except RuntimeError as error:
                print(error, flush=True)
                continue
            assert replay["id"] == key and replay["createdAt"] < args.before
            if replay["reason"] not in NORMAL or not replay.get("frames"):
                continue
            temp = path.with_suffix(".tmp")
            temp.write_text(json.dumps(replay) + "\n")
            temp.replace(path)
        count += 1
        if count % 25 == 0:
            print(f"{count}/{args.games} replays cached", flush=True)
        if count >= args.games:
            return
    raise SystemExit(f"Only collected {count} replay files")


if __name__ == "__main__":
    main()
