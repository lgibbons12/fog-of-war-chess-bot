"""Build opponent-model replay data (scripts/opp_model/gen.py) on many Azure containers (ADR 0058).

    python scripts/opp_model/azure_gen.py LIST.jsonl GAMES_ROOT [--shards N] [--cpus 2] [--out DIR]

LIST rows have a ``path`` relative to GAMES_ROOT (e.g. ``data/arena/abc.json``). The source tarball holds
referee.py, requirements.txt, bot/, scripts/opp_model/, the list (as list.jsonl, paths kept relative) and
the listed game files, taken from the working tree (uncommitted changes ARE sent). Each container runs
gen_boot.py: ``--cpus`` gen.py workers on its slice, then uploads a tar.gz of chunk files. Results are
unpacked under --out. The resource group is always deleted at the end (also on error / Ctrl-C).
Reuses the az helpers of scripts/azure_match.py. Standard library only; needs ``az login``.
"""
from __future__ import annotations

import argparse
import base64
import datetime as dt
import io
import json
import random
import shutil
import string
import sys
import tarfile
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "scripts"))
import azure_match as am  # noqa: E402

TAG = "purpose=fow-azure-match"   # same tag, so azure_match.py --cleanup also finds leftovers


def make_tarball(list_path: Path, games_root: Path, dest: Path, engine: bool = False) -> int:
    rows = [json.loads(line) for line in list_path.read_text().splitlines() if line.strip()]
    with tarfile.open(dest, "w:gz") as tar:
        for name in ("referee.py", "requirements.txt"):
            tar.add(REPO / name, arcname=name)
        tar.add(REPO / "bot", arcname="bot",
                filter=lambda ti: None if ("__pycache__" in ti.name or ("engine_bin" in ti.name and not engine)) else ti)
        tar.add(REPO / "scripts" / "opp_model", arcname="scripts/opp_model",
                filter=lambda ti: None if "__pycache__" in ti.name else ti)
        data = "".join(json.dumps(r) + "\n" for r in rows).encode()
        info = tarfile.TarInfo("list.jsonl")
        info.size = len(data)
        tar.addfile(info, io.BytesIO(data))
        for path in sorted({r["path"] for r in rows}):
            tar.add(games_root / path, arcname=path)
    return len(rows)


def spec(name, region, args, boot, src_url, res_url, shard, nshards) -> dict:
    env = [{"name": "FOW_BOOT", "value": boot},
           {"name": "FOW_SRC_URL", "secureValue": src_url},
           {"name": "FOW_RES_URL", "secureValue": res_url.replace("?", f"shard{shard:03d}?", 1)},
           {"name": "FOW_SHARD", "value": str(shard)}, {"name": "FOW_NSHARDS", "value": str(nshards)},
           {"name": "FOW_WORKERS", "value": str(args.cpus)}, {"name": "FOW_K", "value": str(args.k)},
           {"name": "FOW_SCRIPT", "value": args.script},
           {"name": "PYTHONUNBUFFERED", "value": "1"}]
    command = ["python", "-c", "import base64,os;exec(compile(base64.b64decode(os.environ['FOW_BOOT']),'boot','exec'))"]
    return {"apiVersion": "2023-05-01", "type": "Microsoft.ContainerInstance/containerGroups",
            "name": name, "location": region, "tags": {"purpose": "fow-azure-match"},
            "properties": {"osType": "Linux", "restartPolicy": "Never",
                           "containers": [{"name": "gen", "properties": {
                               "image": args.image, "command": command, "environmentVariables": env,
                               "resources": {"requests": {"cpu": args.cpus, "memoryInGB": args.memory}}}}]}}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("list", type=Path)
    ap.add_argument("games_root", type=Path)
    ap.add_argument("--shards", type=int, default=0, help="default: 2 x container slots")
    ap.add_argument("--cpus", type=int, default=2)
    ap.add_argument("--memory", type=float, default=0, help="GB (default 4 per vCPU; the 1M belief cap peaks above 2 GB per worker)")
    ap.add_argument("--k", type=int, default=31)
    ap.add_argument("--script", default="gen.py", help="worker script in scripts/opp_model (gen_moves.py: ADR 0071)")
    ap.add_argument("--engine", action="store_true", help="ship bot/engine_bin (Stockfish) in the tarball")
    ap.add_argument("--regions", default="")
    ap.add_argument("--image", default="python:3.14.8-slim")
    ap.add_argument("--out", default="")
    ap.add_argument("--timeout-min", type=float, default=150)
    args = ap.parse_args()
    args.memory = args.memory or 4.0 * args.cpus
    if not am.az("account", "show", check=False):
        sys.exit("Not signed in to Azure: run  az login")
    regions = args.regions.split(",") if args.regions else am.allowed_regions()
    slots = {r: n for r, n in am.region_slots(regions, args.cpus).items() if n > 0}
    capacity = sum(slots.values())
    am.log(f"container slots ({args.cpus} vCPU each): {slots}  total {capacity}")
    if capacity == 0:
        sys.exit("no container quota")
    nshards = args.shards or 2 * capacity
    stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    out = Path(args.out or REPO / "replays" / "azure-gen" / stamp)
    out.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(prefix="fow-gen-"))
    tarball = tmp / "src.tar.gz"
    n = make_tarball(args.list, args.games_root, tarball, engine=args.engine)
    am.log(f"{n} game-sides, source {tarball.stat().st_size // 1024} KB, {nshards} shards")
    suffix = "".join(random.choices(string.ascii_lowercase + string.digits, k=8))
    rg = f"fow-gen-{stamp}-{suffix}"
    home = next(iter(slots))
    boot = base64.b64encode((REPO / "scripts" / "opp_model" / "gen_boot.py").read_bytes()).decode()
    started = time.time()
    failed = []
    try:
        am.az("group", "create", "-n", rg, "-l", home, "--tags", TAG)
        account = f"fowg{suffix}"
        am.az("storage", "account", "create", "-n", account, "-g", rg, "-l", home, "--sku", "Standard_LRS",
              "--kind", "StorageV2", "--min-tls-version", "TLS1_2", "--allow-blob-public-access", "false")
        key = am.az("storage", "account", "keys", "list", "-n", account, "-g", rg)[0]["value"]
        creds = ["--account-name", account, "--account-key", key]
        am.az("storage", "container", "create", "-n", "match", *creds)
        am.az("storage", "blob", "upload", *creds, "-c", "match", "-n", "src.tar.gz", "-f", str(tarball), "--overwrite")
        expiry = (dt.datetime.now(dt.timezone.utc) + dt.timedelta(hours=8)).strftime("%Y-%m-%dT%H:%MZ")
        src_sas = am.az("storage", "blob", "generate-sas", *creds, "-c", "match", "-n", "src.tar.gz",
                        "--permissions", "r", "--expiry", expiry, "--https-only")
        res_sas = am.az("storage", "container", "generate-sas", *creds, "-n", "match",
                        "--permissions", "cw", "--expiry", expiry, "--https-only")
        base = f"https://{account}.blob.core.windows.net/match"
        src_url, res_url = f"{base}/src.tar.gz?{src_sas}", f"{base}/results/?{res_sas}"
        pending = list(range(nshards))
        running: dict[int, tuple[str, str, int]] = {}   # shard -> (name, region, attempt)
        attempts = {s: 0 for s in pending}
        free = dict(slots)
        pool = ThreadPoolExecutor(8)
        done = 0
        last_refresh = time.time()
        while pending or running:
            if time.time() > started + args.timeout_min * 60:
                raise TimeoutError("timeout")
            if pending and not any(v > 0 for v in free.values()) and time.time() > last_refresh + 180:
                # quota freed by other jobs (or earlier runs) since the start: pick it up
                last_refresh = time.time()
                fresh = {r: n for r, n in am.region_slots(regions, args.cpus).items() if n > 0}
                if fresh:
                    am.log(f"free slots now {fresh}")
                    for r, n in fresh.items():
                        free[r] = free.get(r, 0) + n
            while pending and any(v > 0 for v in free.values()):
                s = pending.pop(0)
                region = max(free, key=free.get)
                free[region] -= 1
                attempts[s] += 1
                name = f"gen{s:03d}-{attempts[s]}"
                path = tmp / f"{name}.yaml"
                path.write_text(json.dumps(spec(name, region, args, boot, src_url, res_url, s, nshards)))
                err = am._try(lambda p: am.az("container", "create", "-g", rg, "--file", str(p), "--no-wait"), path)
                if err:
                    am.log(f"shard {s} could not start in {region}: {err[:200]}")
                    free.pop(region, None)
                    pending.insert(0, s)
                    if not free and not running:
                        raise am.AzError("no region accepted a container")
                else:
                    running[s] = (name, region, attempts[s])
            time.sleep(20)
            items = list(running.items())
            states = list(pool.map(lambda it: am.shard_state(rg, am.Shard(it[0], 0, 0, name=it[1][0])), items))
            for (s, (name, region, att)), (state, code) in zip(items, states):
                if state not in ("Terminated", "ProvisionFailed"):
                    continue
                del running[s]
                free[region] = free.get(region, 0) + 1
                dest = tmp / f"shard{s:03d}.tar.gz"
                if code == 0 and am.download(account, key, f"results/shard{s:03d}.tar.gz", dest) and dest.exists():
                    with tarfile.open(dest) as tar:
                        tar.extractall(out, filter="data")
                    done += 1
                    am.log(f"shard {s} done ({done}/{nshards}, {(time.time() - started) / 60:.1f} min)")
                elif state == "ProvisionFailed" and att < 2:
                    pending.append(s)
                else:
                    logs = am.az("container", "logs", "-g", rg, "-n", name, check=False)
                    (out / f"shard{s:03d}.log").write_text(str(logs)[-4000:])
                    failed.append(s)
                    am.log(f"shard {s} FAILED ({state} exit {code})")
                pool.submit(am.az, "container", "delete", "-g", rg, "-n", name, "--yes", check=False)
        pool.shutdown(wait=True)
    finally:
        am.log(f"deleting resource group {rg}")
        try:
            am.az("group", "delete", "-n", rg, "--yes")
            am.log("cleanup confirmed" if not am.az("group", "exists", "-n", rg) else "WARNING: group still exists")
        except am.AzError as error:
            am.log(f"WARNING cleanup failed, run scripts/azure_match.py --cleanup: {error}")
        shutil.rmtree(tmp, ignore_errors=True)
    files = list(out.rglob("*.pkl"))
    am.log(f"saved {len(files)} chunk files under {out} in {(time.time() - started) / 60:.1f} min; failed shards {failed}")


if __name__ == "__main__":
    main()
