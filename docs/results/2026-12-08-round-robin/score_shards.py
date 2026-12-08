"""Score an azure_match --round-robin / --vs output folder: per pairing W/D/L, score, Wilson CI, plies, think.

    python score_shards.py DIR

Reads DIR/shards.json (shard index -> agents) and DIR/shardNNN.jsonl (GameSummary rows from A's side).
Unfinished shards are skipped, so it works on a folder that is still filling.
"""
from __future__ import annotations

import json
import math
import sys
from collections import defaultdict
from pathlib import Path


def wilson(score: float, n: int, z: float = 1.96) -> tuple[float, float]:
    if n == 0:
        return 0.0, 1.0
    d = 1 + z * z / n
    c = (score + z * z / (2 * n)) / d
    h = z * math.sqrt(score * (1 - score) / n + z * z / (4 * n * n)) / d
    return max(0.0, c - h), min(1.0, c + h)


def points(row: dict) -> float:
    if row["result"] == "1/2-1/2":
        return 0.5
    return 1.0 if (row["result"] == "1-0") == (row["a_color"] == "white") else 0.0


def main(folder: str) -> None:
    root = Path(folder)
    shards = json.loads((root / "shards.json").read_text())
    games = defaultdict(list)
    for shard in shards:
        path = root / f"shard{shard['index']:03d}.jsonl"
        if not path.exists():
            continue
        for line in path.read_text().splitlines():
            if line.strip() and not line.startswith("#"):
                games[(shard["a"], shard["b"])].append(json.loads(line))
    print(f"| A | B | games | W/D/L (A) | score (A) | 95% CI | A white | A black | mean plies | A think mean / max s | reasons |")
    print("|---|---|---:|---|---|---|---|---|---:|---|---|")
    for (a, b), rows in sorted(games.items(), key=lambda kv: -sum(map(points, kv[1])) / len(kv[1])):
        pts = [points(r) for r in rows]
        n = len(pts)
        s = sum(pts) / n
        lo, hi = wilson(s, n)
        white = [points(r) for r in rows if r["a_color"] == "white"]
        black = [points(r) for r in rows if r["a_color"] == "black"]
        plies = sum(r["plies"] for r in rows) / n
        moves = sum(max(1, (r["plies"] + (1 if r["a_color"] == "white" else 0)) // 2) for r in rows)
        think_mean = sum(r["a_think_total"] for r in rows) / moves
        think_max = max(r["a_think_max"] for r in rows)
        reasons = defaultdict(int)
        for r in rows:
            reasons[r["reason"]] += 1
        rtext = ", ".join(f"{k} {v}" for k, v in sorted(reasons.items(), key=lambda kv: -kv[1]))
        print(f"| {a} | {b} | {n} | {pts.count(1.0)}/{pts.count(0.5)}/{pts.count(0.0)} | {s:.3f} | "
              f"[{lo:.3f}, {hi:.3f}] | {sum(white) / max(1, len(white)):.2f} | {sum(black) / max(1, len(black)):.2f} | "
              f"{plies:.0f} | {think_mean:.2f} / {think_max:.1f} | {rtext} |")


if __name__ == "__main__":
    main(sys.argv[1])
