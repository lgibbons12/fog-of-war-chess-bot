"""One-shot download of finished pass-1 shards (same files the pass-1 collector would write; idempotent)."""
import sys, tarfile
from pathlib import Path
sys.path.insert(0, r"C:\Users\AJSac\Desktop\fog-of-war-chess-bot\.claude\worktrees\modest-hodgkin-43e606\scripts")
import azure_match as am

RG, ACC = "fow-gen-20261208-124446-vr9s8q8u", "fowgvr9s8q8u"
OUT = Path(r"C:\Users\AJSac\Desktop\fog-of-war-chess-bot\replays\opp-model\azure-1700")
TMP = Path(r"C:\Users\AJSac\AppData\Local\Temp\claude\s\851385032057\scratchpad\old")
TMP.mkdir(exist_ok=True)
key = am.az("storage", "account", "keys", "list", "-n", ACC, "-g", RG)[0]["value"]
for s in map(int, sys.argv[1:]):
    state, code = am.shard_state(RG, am.Shard(s, 0, 0, name=f"gen{s:03d}-1"))
    dest = TMP / f"shard{s:03d}.tar.gz"
    if state == "Terminated" and code == 0 and am.download(ACC, key, f"results/shard{s:03d}.tar.gz", dest) and dest.exists():
        with tarfile.open(dest) as tar:
            tar.extractall(OUT, filter="data")
        am.log(f"old shard {s}: {len(list((OUT / f'shard{s:03d}').glob('*.pkl')))} chunks")
    else:
        am.log(f"old shard {s}: {state} {code}, not collected")
