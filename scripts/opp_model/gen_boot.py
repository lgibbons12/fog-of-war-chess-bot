"""Runs inside one Azure container for scripts/opp_model/azure_gen.py (ADR 0058). Standard library only.

Environment: FOW_SRC_URL (tar.gz: code + game list + games), FOW_RES_URL (SAS prefix; a suffix is
added before '?'), FOW_SHARD, FOW_NSHARDS, FOW_WORKERS, FOW_K, FOW_SCRIPT (worker script, default gen.py;
gen_moves.py for ADR 0071, which also needs --engine so Stockfish is in the tarball). Runs FOW_WORKERS gen.py processes on
sub-shards shard*W+w of nshards*W, then uploads one tar.gz of the chunk files (and .err on failure).
"""
import io
import os
import subprocess
import sys
import tarfile
import time
import traceback
import urllib.request
from concurrent.futures import ThreadPoolExecutor

WORK = "/work"


def blob_url(suffix):
    base, _, sas = os.environ["FOW_RES_URL"].partition("?")
    return f"{base}{suffix}?{sas}"


def upload(suffix, data):
    req = urllib.request.Request(blob_url(suffix), data=data, method="PUT", headers={
        "x-ms-blob-type": "BlockBlob", "x-ms-version": "2021-08-06", "Content-Type": "application/octet-stream"})
    for attempt in range(5):
        try:
            urllib.request.urlopen(req, timeout=300).read()
            return
        except Exception:
            if attempt == 4:
                raise
            time.sleep(2 ** attempt)


def main():
    t0 = time.time()
    with urllib.request.urlopen(os.environ["FOW_SRC_URL"], timeout=300) as resp:
        data = resp.read()
    os.makedirs(WORK, exist_ok=True)
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as tar:
        tar.extractall(WORK, filter="data")
    subprocess.run([sys.executable, "-m", "pip", "install", "-q", "--disable-pip-version-check",
                    "--root-user-action=ignore", "chess==1.11.2", "numpy==2.3.5"], check=True)
    shard, nsh = int(os.environ["FOW_SHARD"]), int(os.environ["FOW_NSHARDS"])
    w, k = int(os.environ["FOW_WORKERS"]), os.environ.get("FOW_K", "31")
    env = dict(os.environ, RAYON_NUM_THREADS="1", PYTHONPATH=WORK)
    def supervise(j):
        """Run one gen.py sub-shard; if it dies (OOM kill, Rust abort), add the game it was on
        to s<sub>.bad and restart it (finished chunks are kept, that game is skipped)."""
        sub = shard * w + j
        out = os.path.join(WORK, "out")
        for restart in range(40):
            code = subprocess.Popen([sys.executable, "scripts/opp_model/" + os.environ.get("FOW_SCRIPT", "gen.py"), "list.jsonl", "out",
                                     str(sub), str(nsh * w), k], cwd=WORK, env=env).wait()
            if code == 0:
                return code
            cur = os.path.join(out, f"s{sub}.cur")
            n = open(cur).read().strip() if os.path.exists(cur) else "?"
            print(f"worker s{sub} exit {code} on game {n}; restart {restart + 1}", flush=True)
            if n == "?":
                return code
            with open(os.path.join(out, f"s{sub}.bad"), "a") as f:
                f.write(n + "\n")
        return code

    os.makedirs(os.path.join(WORK, "out"), exist_ok=True)
    with ThreadPoolExecutor(w) as pool:
        codes = list(pool.map(supervise, range(w)))
    print(f"workers exit {codes} after {time.time() - t0:.0f} s", flush=True)
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tar:
        tar.add(os.path.join(WORK, "out"), arcname=f"shard{shard:03d}")
    upload(".tar.gz", buf.getvalue())
    print("uploaded", flush=True)


try:
    main()
except BaseException:
    text = traceback.format_exc()
    print(text, flush=True)
    try:
        upload(".err", text.encode())
    finally:
        sys.exit(1)
