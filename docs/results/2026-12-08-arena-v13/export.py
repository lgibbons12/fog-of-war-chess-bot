"""Write games.txt from cached v13 game files (monitor.py CACHE). Usage: export.py CACHE_DIR OUT.txt

One line per game, oldest first:
  id|v13|opponent (version)|our colour w/b|result reason plies|uci moves space-separated|clocks
clocks = per ply after each move, "white,black" seconds, ';'-separated (frame 0 = 180,180 omitted).
"""
import json, sys
from pathlib import Path
rows = []
for p in Path(sys.argv[1]).glob('*.json'):
    g = json.loads(p.read_text())
    us = 'w' if g['white'] == 'NeuMan' else 'b'
    if (g['whiteVersion'] if us == 'w' else g['blackVersion']) != 13:
        continue
    opp = g['black'] if us == 'w' else g['white']
    ov = g['blackVersion'] if us == 'w' else g['whiteVersion']
    fr = g['frames']
    moves = ' '.join(f['move'] for f in fr[1:])
    clocks = ';'.join(f"{f['clocks'][0]:.2f},{f['clocks'][1]:.2f}" for f in fr[1:])
    rows.append((g['createdAt'], f"{g['id']}|v13|{opp} (v{ov})|{us}|{g['result']} {g['reason']} {len(fr) - 1}|{moves}|{clocks}"))
Path(sys.argv[2]).write_text(''.join(r + '\n' for _, r in sorted(rows)))
print(len(rows), 'v13 games')
