"""Download every completed arena replay of one team (public API, no credentials).

``python -m harness.arena_fetch_team --player ID --out DIR [--limit N]``

Follows the API docs' guidance (https://www.mit.edu/~6.7980/fow/api.html):
sequential requests at most one per second, pages of 100, cached replays
(existing files are not fetched again), and exponential backoff on 429/503.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

BASE = "https://6s890.lids.mit.edu"


class Client:
    """Sequential GETs spaced at least 1.05 s apart, retrying 429/503 and network errors."""

    def __init__(self):
        self.last = 0.0

    def get(self, route: str) -> dict:
        for attempt in range(8):
            time.sleep(max(0.0, 1.05 - (time.monotonic() - self.last)))
            self.last = time.monotonic()
            try:
                request = Request(BASE + route, headers={"User-Agent": "fow-course-project/1.0"})
                with urlopen(request, timeout=30) as response:
                    return json.load(response)
            except HTTPError as error:
                if error.code not in (429, 502, 503, 504) or attempt == 7:
                    raise
            except URLError:
                if attempt == 7:
                    raise
            time.sleep(min(60.0, 2.0 ** attempt))
        raise RuntimeError("unreachable")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--player", required=True, help="team ID from /api/leaderboard")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--limit", type=int, default=100_000)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    client = Client()
    query = {"sort": "played", "order": "desc", "limit": 100, "player": args.player, "colors": "any"}
    ids: list[str] = []
    while len(ids) < args.limit:
        page = client.get("/api/games?" + urlencode(query))
        ids += [g["id"] for g in page["games"]]
        if not page.get("nextCursor") or not page["games"]:
            break
        query["cursor"] = page["nextCursor"]
    fetched = 0
    for game_id in ids[:args.limit]:
        if not re.fullmatch(r"[a-z0-9]{8}", game_id):
            raise ValueError(f"invalid game id {game_id!r}")
        path = args.out / f"{game_id}.json"
        if path.exists():
            continue
        path.write_text(json.dumps(client.get(f"/api/games/{game_id}")) + "\n")
        fetched += 1
        if fetched % 50 == 0:
            print(f"{fetched} fetched", flush=True)
    print(f"{len(ids[:args.limit])} games listed, {fetched} newly fetched into {args.out}")


if __name__ == "__main__":
    main()
