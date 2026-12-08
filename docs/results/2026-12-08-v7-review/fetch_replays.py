"""Fetch full public replays for the games in arena-logs/*_v<N>.json (1 request/s, cached).

python docs/results/2026-12-08-v7-review/fetch_replays.py --version 7 --out data/arena-v7
"""
from __future__ import annotations
import argparse, json, pathlib, sys, time, urllib.request

API = "https://6s890.lids.mit.edu"

def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--version", type=int, nargs="+", default=[7])
    p.add_argument("--logs", default="arena-logs")
    p.add_argument("--out", default="data/arena-v7")
    a = p.parse_args()
    out = pathlib.Path(a.out); out.mkdir(parents=True, exist_ok=True)
    metas = sorted(m for v in a.version for m in pathlib.Path(a.logs).glob(f"*_v{v}.json"))
    for m in metas:
        gid = json.loads(m.read_text())["id"]
        dst = out / f"{gid}.json"
        if dst.exists():
            continue
        req = urllib.request.Request(f"{API}/api/games/{gid}", headers={"User-Agent": "fow-course-project/1.0"})
        with urllib.request.urlopen(req, timeout=30) as r:
            dst.write_text(r.read().decode())
        print("fetched", gid, flush=True)
        time.sleep(1.05)

if __name__ == "__main__":
    main()
