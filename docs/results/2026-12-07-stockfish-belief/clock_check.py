"""Per-game clock check for agent A from saved harness replays (the harness never forfeits on time).

Usage: python clock_check.py REPLAY_DIR AGENT_PREFIX
Simulates the arena clock (180 s + 2 s after each move) from thinkSeconds and prints
the lowest clock A reached in any game, the slowest move, and Stockfish usage stats.
"""
import glob, json, statistics, sys

root, prefix = sys.argv[1], sys.argv[2]
lows, slow, boards, changed, used, total = [], 0.0, [], 0, 0, 0
for path in sorted(glob.glob(f"{root}/**/*.json", recursive=True)):
    replay = json.load(open(path))
    side = "white" if replay["white"].startswith(prefix) else "black"
    clock, low = 180.0, 180.0
    for t in replay["thinkSeconds"][side]:
        clock -= t
        low = min(low, clock)
        clock += 2.0
        slow = max(slow, t)
    lows.append(low)
    for frame in replay["frames"]:
        d = frame.get("decision") or {}
        if "sf_used" in d:
            total += 1
            if d["sf_used"]:
                used += 1
                boards.append(d["sf_boards"])
                changed += d["sf_changed"]
print(f"games {len(lows)}; lowest clock {min(lows):.1f} s; median game low {statistics.median(lows):.1f} s; "
      f"slowest move {slow:.2f} s")
if total:
    print(f"Stockfish used on {used}/{total} moves; boards per move median {statistics.median(boards)}, "
          f"mean {statistics.mean(boards):.1f}; changed v7's move on {changed}/{used} ({changed / used:.0%})")
