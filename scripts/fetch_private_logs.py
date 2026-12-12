#!/usr/bin/env python3
"""Download our bot's private arena stderr for every NeuMan game not saved yet.

One-time setup: put the team token, alone on one line, in a file named
``.arena_token`` at the repo root (gitignored), or set the environment
variable ``ARENA_TOKEN``. The token is sent only to the arena API in the
Authorization header. It is never printed or written anywhere else.

Usage (from the repo root):
    python scripts/fetch_private_logs.py [--out arena-logs] [--version 6] [--limit 200]

Saves ``<out>/<game id>_<white|black>_v<version>.txt`` (our stderr) and a
matching ``.json`` with the game's public metadata, skips games already
saved, and at the end prints a ``parse_diag.py`` summary of the new files.
Standard library only.
"""
from __future__ import annotations

import argparse
import json
import os
import pathlib
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

API = "https://6s890.lids.mit.edu"
TEAM = "NeuMan"
ROOT = pathlib.Path(__file__).resolve().parent.parent


def read_token() -> str:
    token = os.environ.get("ARENA_TOKEN", "").strip()
    path = ROOT / ".arena_token"
    if not token and path.exists():
        token = path.read_text(encoding="utf-8").strip()
    if not token:
        sys.exit("No token: create .arena_token at the repo root (one line) or set ARENA_TOKEN.")
    return token


def get_json(url: str, token: str | None = None) -> dict:
    """GET with polite retries on 429/503. Never includes the token in errors."""
    headers = {"Accept": "application/json", "User-Agent": "fow-team-log-fetch"}
    if token:
        headers["Authorization"] = "Bearer " + token
    for attempt in range(5):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=30) as r:
                return json.load(r)
        except urllib.error.HTTPError as error:
            if error.code in (429, 503) and attempt < 4:
                time.sleep(float(error.headers.get("Retry-After") or 2 ** attempt))
                continue
            if error.code == 401:
                sys.exit("The arena rejected the token (401). Check .arena_token.")
            raise RuntimeError(f"HTTP {error.code} for {url.split('?')[0]}") from None
    raise RuntimeError("gave up after retries")


def our_games(limit: int) -> list[dict]:
    """Our completed games, newest first, via the public games API (cursor paging)."""
    games, cursor = [], None
    while len(games) < limit:
        params = {"white": TEAM, "colors": "any", "limit": "100", "sort": "played", "order": "desc"}
        if cursor:
            params["cursor"] = cursor
        page = get_json(f"{API}/api/games?{urllib.parse.urlencode(params)}")
        games.extend(page["games"])
        cursor = page.get("nextCursor")
        if not cursor:
            break
        time.sleep(1)
    return games[:limit]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", default="arena-logs")
    parser.add_argument("--version", type=int, help="only games where we played this version")
    parser.add_argument("--limit", type=int, default=200, help="newest N games to consider")
    args = parser.parse_args()
    token = read_token()
    out = ROOT / args.out
    out.mkdir(exist_ok=True)
    new = []
    for game in our_games(args.limit):
        side = "white" if game["white"] == TEAM else "black"
        version = game.get(side + "Version")
        if args.version is not None and version != args.version:
            continue
        stem = out / f"{game['id']}_{side}_v{version}"
        if stem.with_suffix(".txt").exists():
            continue
        try:
            log = get_json(f"{API}/api/games/{game['id']}/logs", token)
        except RuntimeError as error:
            print(f"{game['id']}: {error}")
            continue
        stem.with_suffix(".txt").write_text(log.get("stderr") or "", encoding="utf-8")
        meta = {k: game.get(k) for k in ("id", "createdAt", "white", "black", "whiteVersion",
                                         "blackVersion", "result", "reason", "plies")}
        meta.update({"our_side": side, "available": log.get("available"),
                     "warnings": log.get("warnings")})
        stem.with_suffix(".json").write_text(json.dumps(meta, indent=1), encoding="utf-8")
        opponent = game["black"] if side == "white" else game["white"]
        print(f"saved {stem.name}.txt  vs {opponent}  {game.get('result')}  {game.get('reason')}")
        new.append(str(stem.with_suffix(".txt")))
        time.sleep(1)
    print(f"{len(new)} new log(s) in {out}")
    parse = ROOT / "scripts" / "parse_diag.py"
    if new and parse.exists():
        subprocess.run([sys.executable, str(parse), *new], check=False)


if __name__ == "__main__":
    main()
