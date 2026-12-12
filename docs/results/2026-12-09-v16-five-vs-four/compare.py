"""Run a local referee game comparing current and prior tree limits."""
import ast
import json
from pathlib import Path
import sys

import fow_rust  # Preload the local native module before the vendor path.
from referee import StderrCapture, run_match


def main():
    new_side = sys.argv[1]
    assert new_side in ("white", "black")
    smoke = sys.argv[2:] == ["no-book"]
    case = f"five-{new_side}" + ("-no-book" if smoke else "")
    program = """
import fow_rust
import sys
from bot.agents.opponent_tree_agent import OpponentTreeAgent
from bot.protocol import main
from bot.agents import REGISTRY
if sys.argv[2] == "True":
    REGISTRY["msf_om2tg_hidden_tree"].keywords.update(book=False, diag=True)
OpponentTreeAgent.use_priority_queue = False
OpponentTreeAgent.minimum_depth = 3
OpponentTreeAgent.ply_limit = 1_000_000
OpponentTreeAgent.prediction_move_limit = None
OpponentTreeAgent.prediction_world_limit = None
OpponentTreeAgent.continuation_limit = None
OpponentTreeAgent.max_depth = int(sys.argv[1])
OpponentTreeAgent.deepening_roots = 2
OpponentTreeAgent.continuation_width = 3
if sys.argv[1] == "4":
    OpponentTreeAgent.deepening_seconds = 0.65
main(["--agent", "msf_om2tg_hidden_tree", "--seed", "500"])
"""
    newer, older = ([sys.executable, "-u", "-c", program, str(depth), str(smoke)] for depth in (5, 4))
    white, black = (newer, older) if new_side == "white" else (older, newer)
    # Keep all per-turn diagnostics for the local analysis.
    StderrCapture.RETAIN = StderrCapture.LIMIT
    game = run_match(white, black, max_plies=12 if smoke else 1000)
    path = Path("replays/v16-five-vs-four") / f"{case}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(game, indent=2) + "\n")
    rows = []
    for side, diagnostics in game.get("privateDiagnostics", {}).items():
        for line in diagnostics.splitlines():
            if line.startswith("MSF ply=") and "'opponent_tree':" in line:
                stats = ast.literal_eval(line[line.index("{"):])
                rows.append({
                    "bot": "five" if side == new_side else "four",
                    "ply": int(line.split()[1][4:]),
                    **stats["opponent_tree"],
                    "timeout_depth": stats.get("opponent_tree_deepening_timeout"),
                })
    out = Path(__file__).parent
    (out / f"{case}-turns.jsonl").write_text(
        "".join(json.dumps(row) + "\n" for row in rows))
    print(json.dumps({
        "five_color": new_side, "result": game["result"], "reason": game["reason"],
        "plies": len(game["frames"]) - 1, "warnings": game["warnings"],
        "failed_side": game.get("failedSide"), "replay": str(path),
    }))


if __name__ == "__main__":
    main()
