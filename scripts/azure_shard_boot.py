"""Runs inside one Azure container: play pairs [FOW_LO, FOW_HI) and upload summaries.

Sent to the container by ``scripts/azure_match.py`` (base64 in FOW_BOOT); not run
on the laptop. Standard library only. Environment:

- FOW_SRC_URL: SAS URL of the source tarball (``git archive`` of the ref under test).
- FOW_RES_URL: SAS URL prefix for results; ``.jsonl`` / ``.err`` is appended before ``?``.
- FOW_A, FOW_B, FOW_SEED, FOW_LO, FOW_HI, FOW_WORKERS, FOW_MAX_PLIES.

Pairs are numbered exactly as ``harness.match.run_match_pairs`` numbers them, with
the same ``pair_seeds(seed, pair)``, so shards together play the same games as one
local ``python -m harness.cli A B --pairs P --seed S`` run.
"""
import io
import json
import os
import subprocess
import sys
import tarfile
import time
import traceback
import urllib.request

WORK = os.environ.get("FOW_WORK", "/work")


def blob_url(suffix: str) -> str:
    base, _, sas = os.environ["FOW_RES_URL"].partition("?")
    return f"{base}{suffix}?{sas}"


def upload(suffix: str, data: bytes) -> None:
    request = urllib.request.Request(blob_url(suffix), data=data, method="PUT", headers={
        "x-ms-blob-type": "BlockBlob", "x-ms-version": "2021-08-06",
        "Content-Type": "application/octet-stream"})
    for attempt in range(5):
        try:
            urllib.request.urlopen(request, timeout=60).read()
            return
        except Exception:
            if attempt == 4:
                raise
            time.sleep(2 ** attempt)


STOCKFISH_URL = ("https://github.com/official-stockfish/Stockfish/releases/download/sf_19/"
                 "stockfish-linux-x86-64-universal.tar.gz")
STOCKFISH_SHA256 = "0f83d24cc46d2c66c60f16001af5444873bc112b7d028594513426894c12da19"  # the binary


def fetch_stockfish() -> None:
    """For Stockfish agents (registry names starting ``sf_``), put the official Stockfish 19
    Linux binary in bot/engine_bin/ (gitignored, so not in the source tarball) and check its hash."""
    if not any(os.environ[k].startswith("sf_") for k in ("FOW_A", "FOW_B")):
        return
    import hashlib
    dest_dir = os.path.join(WORK, "bot", "engine_bin")
    dest = os.path.join(dest_dir, "stockfish-linux-x86-64-universal")
    if os.path.exists(dest):
        return
    with urllib.request.urlopen(STOCKFISH_URL, timeout=300) as response:
        data = response.read()
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as tar:
        binary = tar.extractfile("stockfish/stockfish-linux-x86-64-universal").read()
    if hashlib.sha256(binary).hexdigest() != STOCKFISH_SHA256:
        raise RuntimeError("stockfish binary hash mismatch")
    os.makedirs(dest_dir, exist_ok=True)
    with open(dest, "wb") as handle:
        handle.write(binary)
    os.chmod(dest, 0o755)
    print("stockfish fetched", flush=True)


def main() -> None:
    started = time.time()
    with urllib.request.urlopen(os.environ["FOW_SRC_URL"], timeout=120) as response:
        tar_bytes = response.read()
    os.makedirs(WORK, exist_ok=True)
    with tarfile.open(fileobj=io.BytesIO(tar_bytes), mode="r:gz") as tar:
        tar.extractall(WORK, filter="data")
    requirements = os.path.join(WORK, "requirements.txt")
    pip = [sys.executable, "-m", "pip", "install", "-q", "--disable-pip-version-check", "--root-user-action=ignore"]
    subprocess.run(pip + (["-r", requirements] if os.path.exists(requirements) else ["chess==1.11.2"]), check=True)
    if any(os.environ[k].startswith(("obscuro", "misty_sf", "msf_")) for k in ("FOW_A", "FOW_B")):
        subprocess.run(pip + ["numpy==2.3.5"], check=True)  # preinstalled on the arena; vendored Misty may use it
    fetch_stockfish()
    fetch = os.path.join(WORK, "scripts", "fetch_stockfish.py")
    if os.path.exists(fetch):  # Stockfish agents need the (gitignored) engine binary
        subprocess.run([sys.executable, fetch], check=True)
    os.chdir(WORK)
    sys.path.insert(0, WORK)
    # PYTHONPATH named WORK before it existed, so Python cached "nothing here" for it.
    import importlib
    sys.path_importer_cache.pop(WORK, None)
    importlib.invalidate_caches()
    print(f"setup done in {time.time() - started:.0f} s", flush=True)

    import multiprocessing
    from dataclasses import asdict
    from harness.match import _play_task, pair_seeds

    agent_a, agent_b = os.environ["FOW_A"], os.environ["FOW_B"]
    seed, lo, hi = int(os.environ["FOW_SEED"]), int(os.environ["FOW_LO"]), int(os.environ["FOW_HI"])
    workers, max_plies = int(os.environ["FOW_WORKERS"]), int(os.environ["FOW_MAX_PLIES"])
    strict = os.environ.get("FOW_STRICT", "1") != "0"
    tasks = []
    for pair in range(lo, hi):
        seed_a, seed_b = pair_seeds(seed, pair)
        for a_color in ("white", "black"):
            tasks.append((agent_a, agent_b, pair, a_color, seed_a, seed_b, max_plies, None, strict))
    lines = []
    play_started = time.time()
    def consume(results) -> None:
        for summary in results:
            lines.append(json.dumps(asdict(summary)))
            print(f"game {len(lines)}/{len(tasks)} pair {summary.pair} {summary.a_color} "
                  f"{summary.result} {summary.reason}", flush=True)

    if workers <= 1:
        consume(_play_task(task) for task in tasks)
    else:
        with multiprocessing.Pool(workers) as pool:
            consume(pool.imap(_play_task, tasks, chunksize=1))
    meta = {"shard_seconds": time.time() - started, "play_seconds": time.time() - play_started,
            "python": sys.version.split()[0], "cpus": os.cpu_count()}
    upload(".jsonl", ("\n".join(lines) + "\n" + "#meta " + json.dumps(meta) + "\n").encode())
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
