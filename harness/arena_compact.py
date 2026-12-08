"""Write one team's arena replays as compact game lines for ``harness.replay_quiz``.

``python -m harness.arena_compact data/arena-neuman --player ID --versions 3 6 7 --out FILE``

Line format (``harness.replay_quiz.load_games``):
``id|when|W/B|opp|oppv|result|reason|uci moves|think tenths``. Think time for ply ``k``
is rebuilt from the replay clocks: the mover's clock before the ply, minus after, plus
the increment (rounded to tenths, never below 0). Games are sorted by ``createdAt``.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path


def compact_line(replay: dict, player: str) -> str | None:
    """One compact line for ``player``'s side of ``replay``; None if ``player`` didn't play."""
    if player not in (replay["whitePlayerId"], replay["blackPlayerId"]):
        return None
    white = replay["whitePlayerId"] == player
    frames = replay["frames"]
    moves = [f["move"] for f in frames[1:]]
    increment = float(replay.get("timeControl", {}).get("incrementSeconds", 2.0))
    thinks = []
    for k in range(len(moves)):
        mover = k % 2
        before, after = frames[k].get("clocks"), frames[k + 1].get("clocks")
        spent = (before[mover] - after[mover] + increment) if before and after else 0.0
        thinks.append(str(max(0, round(spent * 10))))
    opp = replay["black" if white else "white"]
    oppv = replay["blackVersion" if white else "whiteVersion"]
    return "|".join([replay["id"], replay["createdAt"], "W" if white else "B", opp, str(oppv),
                     replay["result"], replay["reason"], " ".join(moves), ".".join(thinks)])


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("data", type=Path, help="folder of replay JSON files")
    parser.add_argument("--player", required=True)
    parser.add_argument("--versions", type=int, nargs="*", default=None, help="only these versions of ours")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    rows = []
    for path in sorted(args.data.glob("*.json")):
        replay = json.loads(path.read_text())
        if "frames" not in replay:
            continue
        white = replay.get("whitePlayerId") == args.player
        version = replay.get("whiteVersion" if white else "blackVersion")
        if args.versions and version not in args.versions:
            continue
        line = compact_line(replay, args.player)
        if line is not None:
            rows.append((replay["createdAt"], line))
    rows.sort()
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text("".join(line + "\n" for _, line in rows))
    print(f"{len(rows)} games -> {args.out}")


if __name__ == "__main__":
    main()
