#!/usr/bin/env python3
"""Parse the bot's diagnostic stderr lines (``bot/diag.py``; *_diag agents).

Usage:
    python3 scripts/parse_diag.py STDERR_FILE [...] [--jsonl OUT]

Each input is one game's stderr as downloaded from the arena's Private stderr
dialog. The arena keeps only the last 16 KiB, so long games lose their first
lines. Prints one JSON summary per file; ``--jsonl`` writes every parsed line
(with long field names and a ``tag``). Standard library only.

Tags: DIAG (β 10 decision), HDIAG (Misty hybrid decision), RISK (top three
candidates as move:p_loss:material when the played move was risky), COL (the
guess set emptied; ``path`` x = step-back worked, g = full rebuild, f = both
failed), CAP (the opponent captured one of ours; ``pp`` = how likely the
guesses thought a capture there was, low = surprise), DIAGV (format version).
``-1`` means not available.
"""
from __future__ import annotations

import argparse
import json
import sys

NAMES = {
    "p": "ply", "m": "move", "L": "legal_moves", "S": "non_losing_moves", "md": "mode",
    "n": "particles", "e": "ess", "t": "top_weight", "H": "entropy_bits",
    "d": "depletions", "x": "reexpansions", "g": "regenerations", "raw": "raw_after_update",
    "pl": "p_loss", "mp": "min_safe_p_loss", "k": "known_loss", "ex": "exposed",
    "ma": "material", "pr": "prior_score", "a": "alt_move", "ap": "alt_p_loss",
    "dt": "think_ms", "pu": "particle_update_ms", "c": "clock_s",
    "R": "search_roots", "w": "misty_worlds", "bd": "misty_depleted", "rf": "refilled",
    "rft": "refills_total", "gd": "guard_dropped", "rc": "rerank_changed",
    "sd": "search_depth", "se": "search_expansions", "bud": "budget_ms",
    "by": "caused_by", "pre": "before", "nv": "new_visible_enemy", "lost": "lost_square",
    "path": "recovery_path", "surv": "recovery_boards", "post": "after",
    "sq": "square", "pc": "piece", "pp": "predicted_capture_p",
}
TAGS = {"DIAG", "HDIAG", "RISK", "COL", "CAP", "DIAGV"}


def convert(value: str):
    for kind in (int, float):
        try:
            return kind(value)
        except ValueError:
            pass
    return value


def parse_line(line: str) -> dict | None:
    """One record for a known tag, else None."""
    parts = line.strip().split()
    if not parts or parts[0] not in TAGS:
        return None
    row = {"tag": parts[0]}
    if parts[0] == "RISK":
        row["ply"] = convert(parts[1].partition("=")[2]) if len(parts) > 1 else -1
        row["candidates"] = [dict(zip(("move", "p_loss", "material"), map(convert, c.split(":"))))
                             for c in parts[2:]]
        return row
    for part in parts[1:]:
        key, _, value = part.partition("=")
        row[NAMES.get(key, key)] = convert(value)
    return row


def summarize(rows: list[dict]) -> dict:
    """Per-game summary: belief health, recoveries, surprises, risk, time."""
    moves = [r for r in rows if r["tag"] in ("DIAG", "HDIAG")]
    cols = [r for r in rows if r["tag"] == "COL"]
    caps = [r for r in rows if r["tag"] == "CAP"]
    out = {"decisions": len(moves)}
    if moves:
        think = [r.get("think_ms", 0) for r in moves]
        last = moves[-1]
        out.update({
            "first_ply": moves[0].get("ply"), "last_ply": last.get("ply"),
            "max_think_ms": max(think), "mean_think_ms": round(sum(think) / len(think), 1),
            "final_clock_s": last.get("clock_s"),
            "risky_moves": sum(1 for r in moves if isinstance(r.get("p_loss"), (int, float)) and r["p_loss"] > 0),
            "max_p_loss": max((r.get("p_loss", -1) for r in moves), default=-1),
            "blind_moves": sum(1 for r in moves if r.get("particles", -1) < 1 or r.get("mode", "p") != "p"),
        })
        if last["tag"] == "HDIAG":
            out["misty_depleted_moves"] = sum(1 for r in moves if r.get("misty_depleted"))
            out["refills_total"] = last.get("refills_total")
            out["rerank_changed"] = sum(1 for r in moves if r.get("rerank_changed"))
    out["collapses"] = len(cols)
    out["collapse_paths"] = {p: sum(1 for r in cols if r.get("recovery_path") == p) for p in "xgf"}
    out["collapse_by"] = {who: sum(1 for r in cols if r.get("caused_by") == who) for who in ("us", "them")}
    out["captures_against_us"] = len(caps)
    out["surprise_captures"] = sum(1 for r in caps if 0 <= r.get("predicted_capture_p", -1) < 0.1)
    return out


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("files", nargs="+")
    parser.add_argument("--jsonl", help="write every parsed line here")
    args = parser.parse_args(argv)
    every = []
    for path in args.files:
        with open(path, encoding="utf-8", errors="replace") as handle:
            rows = [r for r in map(parse_line, handle) if r is not None]
        for r in rows:
            r["file"] = path
        every.extend(rows)
        print(json.dumps({"file": path, **summarize(rows)}))
    if args.jsonl:
        with open(args.jsonl, "w", encoding="utf-8") as out:
            for r in every:
                out.write(json.dumps(r) + "\n")


if __name__ == "__main__":
    main(sys.argv[1:])
