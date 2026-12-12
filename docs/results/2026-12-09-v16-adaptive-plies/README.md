# V16 adaptive tree smoke test

**Verified** on Apple M5 Pro, Python 3.12.1, native Misty Rust, and Stockfish
19. A six-ply referee game used the starter baseline as White with seed 2
and `msf_om2tg_hidden_tree` as Black with seed 1 and its opening book disabled.
The two logged tree searches screened all 20 and 31 moves, respectively,
then completed three plies before hitting the 1,000-ply cap.
[Raw summary](smoke.txt). [ADR 0078](../../adr/0078-v16-adaptive-ply-budget.md).

From the V16 repository with the native Rust extension on `PYTHONPATH`
and `FOW_STOCKFISH` set, reproduce with the local referee.

```sh
python3 - <<'PY'
import sys
import fow_rust
from referee import run_match
program = 'import fow_rust; from bot.agents import REGISTRY; from bot.protocol import main; REGISTRY["msf_om2tg_hidden_tree"].keywords.update(book=False, diag=True); main(["--agent","msf_om2tg_hidden_tree","--seed","1"])'
game = run_match([sys.executable, "-u", "baseline.py", "--seed", "2"],
                 [sys.executable, "-u", "-c", program], max_plies=6)
print(game["result"], game["reason"])
print(game["privateDiagnostics"]["black"])
PY
```

**Unverified:** full-game depth distribution and playing strength.
