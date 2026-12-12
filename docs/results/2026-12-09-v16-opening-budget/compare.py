"""Run one game and retain complete local referee diagnostics."""
import ast
import json
from pathlib import Path
import sys

import fow_rust
from referee import StderrCapture, run_match

side = sys.argv[1]
assert side in ("white", "black")
variant, prior = ([sys.executable, "-u", "-c",
                   'import fow_rust, runpy; runpy.run_module("bot.protocol", run_name="__main__")',
                   "--agent", name, "--seed", "500"]
                  for name in ("msf_om2tg_hidden_tree_opening", "msf_om2tg_hidden"))
white, black = (variant, prior) if side == "white" else (prior, variant)
StderrCapture.RETAIN = StderrCapture.LIMIT
game = run_match(white, black, base=180, increment=2, max_plies=1000)
replay = Path("replays/v16-opening-budget") / f"variant-{side}.json"
replay.parent.mkdir(parents=True, exist_ok=True)
replay.write_text(json.dumps(game, indent=2) + "\n")
rows = []
for line in game.get("privateDiagnostics", {}).get(side, "").splitlines():
    if line.startswith("MSF ply="):
        fields = line[:line.index("{")].split() if "{" in line else line.split()
        row = {"ply": int(fields[1][4:]), "decision_seconds": float(fields[2][2:])}
        if "'opponent_tree':" in line:
            row.update(ast.literal_eval(line[line.index("{"):])["opponent_tree"])
        rows.append(row)
(Path(__file__).parent / f"variant-{side}-turns.jsonl").write_text(
    "".join(json.dumps(row) + "\n" for row in rows))
print(json.dumps({"variant_color": side, "result": game["result"], "reason": game["reason"],
                  "plies": len(game["frames"]) - 1, "warnings": game["warnings"],
                  "failed_side": game.get("failedSide"), "replay": str(replay)}))
