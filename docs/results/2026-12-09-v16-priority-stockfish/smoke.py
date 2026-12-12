"""Exercise queued deepening and real Stockfish leaves in a short referee game."""
import ast
import sys

import fow_rust  # Preload the local native module.
from referee import run_match

ply_limit = int(sys.argv[1]) if len(sys.argv) > 1 else 1000
program = """
import fow_rust
from bot.agents import REGISTRY
from bot.protocol import main
from bot.agents.opponent_tree_agent import OpponentTreeAgent
import sys
OpponentTreeAgent.ply_limit = int(sys.argv[1])
REGISTRY["msf_om2tg_hidden_tree"].keywords.update(book=False, diag=True)
main(["--agent", "msf_om2tg_hidden_tree", "--seed", "1"])
"""
baseline = [sys.executable, "-u", "baseline.py", "--seed", "2"]
tree = [sys.executable, "-u", "-c", program, str(ply_limit)]
game = run_match(baseline, tree, max_plies=6)
print(game["result"], game["reason"])
assert game["reason"] == "Move limit reached"
rows = []
for line in game["privateDiagnostics"]["black"].splitlines():
    if "'opponent_tree':" in line:
        row = ast.literal_eval(line[line.index("{"):])["opponent_tree"]
        assert row["plies"] <= ply_limit
        rows.append(row)
        print(line.split()[1], {key: row[key] for key in (
            "shallow_scored", "shallow_candidates", "depth", "plies",
            "stockfish_leaves", "deepening_seconds", "seconds", "baseline", "move")})
assert rows and all(row["stockfish_leaves"] for row in rows)
assert any(row["depth"] >= 3 for row in rows)
