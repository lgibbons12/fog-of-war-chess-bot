"""Resume pass 2 of the opp-model data run after azure_gen.py died (14:45, transient `az account show` error).

Group fow-gen-20261208-141507-r8n1i6ed keeps its storage account (src.tar.gz already uploaded) and
shards 0-6 running. This collects them into replays/opp-model/azure-1700b, starts shards 7-31 in the
same group as quota frees (same spec as azure_gen.py: 2 vCPU, 16 GB, k=31), and deletes the group at the end.
Transient az errors are logged and retried instead of killing the driver.
"""
import json
import sys
import tarfile
import time
import traceback
import datetime as dt
from pathlib import Path
from types import SimpleNamespace

WT = Path(r"C:\Users\AJSac\Desktop\fog-of-war-chess-bot\.claude\worktrees\modest-hodgkin-43e606")
sys.path.insert(0, str(WT / "scripts"))
sys.path.insert(0, str(WT / "scripts" / "opp_model"))
import azure_match as am  # noqa: E402
import azure_gen as ag  # noqa: E402

RG = "fow-gen-20261208-141507-r8n1i6ed"
ACC = "fowgr8n1i6ed"
OUT = Path(r"C:\Users\AJSac\Desktop\fog-of-war-chess-bot\replays\opp-model\azure-1700b")
TMP = Path(r"C:\Users\AJSac\AppData\Local\Temp\claude\s\851385032057\scratchpad\r8n")
NSHARDS = 32
RUNNING = {0: "gen000-2", 1: "gen001-1", 2: "gen002-1", 3: "gen003-1", 4: "gen004-1", 5: "gen005-1", 6: "gen006-2"}
LAUNCH_CUTOFF = time.time() + float(sys.argv[1]) * 3600 if len(sys.argv) > 1 else time.time() + 4 * 3600
DEADLINE = LAUNCH_CUTOFF + 3 * 3600
ARGS = SimpleNamespace(cpus=2, memory=16.0, k=31, image="python:3.14.8-slim")


def retry(fn, *a, tries=6, **kw):
    for i in range(tries):
        try:
            return fn(*a, **kw)
        except Exception as e:  # noqa: BLE001
            am.log(f"transient error ({i + 1}/{tries}): {str(e)[:200]}")
            time.sleep(30 * (i + 1))
    raise RuntimeError("giving up after retries")


def main():
    TMP.mkdir(exist_ok=True)
    OUT.mkdir(exist_ok=True)
    regions = retry(am.allowed_regions)
    key = retry(am.az, "storage", "account", "keys", "list", "-n", ACC, "-g", RG)[0]["value"]
    creds = ["--account-name", ACC, "--account-key", key]
    expiry = (dt.datetime.now(dt.timezone.utc) + dt.timedelta(hours=10)).strftime("%Y-%m-%dT%H:%MZ")
    src_sas = retry(am.az, "storage", "blob", "generate-sas", *creds, "-c", "match", "-n", "src.tar.gz",
                    "--permissions", "r", "--expiry", expiry, "--https-only")
    res_sas = retry(am.az, "storage", "container", "generate-sas", *creds, "-n", "match",
                    "--permissions", "cw", "--expiry", expiry, "--https-only")
    base = f"https://{ACC}.blob.core.windows.net/match"
    src_url, res_url = f"{base}/src.tar.gz?{src_sas}", f"{base}/results/?{res_sas}"
    boot = __import__("base64").b64encode((WT / "scripts" / "opp_model" / "gen_boot.py").read_bytes()).decode()
    running = {s: [n, int(n.split("-")[1])] for s, n in RUNNING.items()}
    pending = [s for s in range(NSHARDS) if s not in running]
    done, failed = [], []
    free: dict = {}
    last_refresh = 0.0
    am.log(f"resume: running {sorted(running)}, pending {len(pending)}, launch cutoff "
           f"{time.strftime('%H:%M', time.localtime(LAUNCH_CUTOFF))}")
    while (pending and time.time() < LAUNCH_CUTOFF) or running:
        if time.time() > DEADLINE:
            am.log("deadline reached")
            break
        if pending and time.time() < LAUNCH_CUTOFF and time.time() > last_refresh + 180:
            last_refresh = time.time()
            try:
                free = {r: n for r, n in am.region_slots(regions, ARGS.cpus).items() if n > 0}
                if free:
                    am.log(f"free slots {free}")
            except Exception as e:  # noqa: BLE001
                am.log(f"slot check failed: {str(e)[:150]}")
                free = {}
            while pending and any(v > 0 for v in free.values()):
                s = pending.pop(0)
                region = max(free, key=free.get)
                free[region] -= 1
                att = 3
                name = f"gen{s:03d}-{att}"
                path = TMP / f"{name}.yaml"
                path.write_text(json.dumps(ag.spec(name, region, ARGS, boot, src_url, res_url, s, NSHARDS)))
                err = am._try(lambda p: am.az("container", "create", "-g", RG, "--file", str(p), "--no-wait"), path)
                if err:
                    am.log(f"shard {s} could not start in {region}: {err[:160]}")
                    free.pop(region, None)
                    pending.insert(0, s)
                else:
                    am.log(f"shard {s} started in {region} as {name}")
                    running[s] = [name, att]
        time.sleep(60)
        for s, (name, att) in list(running.items()):
            try:
                state, code = am.shard_state(RG, am.Shard(s, 0, 0, name=name))
            except Exception as e:  # noqa: BLE001
                am.log(f"state check {name} failed: {str(e)[:120]}")
                continue
            if state not in ("Terminated", "ProvisionFailed"):
                continue
            del running[s]
            dest = TMP / f"shard{s:03d}.tar.gz"
            if code == 0 and am.download(ACC, key, f"results/shard{s:03d}.tar.gz", dest) and dest.exists():
                with tarfile.open(dest) as tar:
                    tar.extractall(OUT, filter="data")
                done.append(s)
                n = len(list((OUT / f"shard{s:03d}").glob("*.pkl")))
                am.log(f"shard {s} done ({n} chunks; {len(done)} collected this run)")
            elif state == "ProvisionFailed":
                pending.append(s)
                am.log(f"shard {s} ProvisionFailed, requeued")
            else:
                logs = am.az("container", "logs", "-g", RG, "-n", name, check=False)
                (OUT / f"shard{s:03d}.log").write_text(str(logs)[-4000:])
                failed.append(s)
                am.log(f"shard {s} FAILED ({state} exit {code})")
            am.az("container", "delete", "-g", RG, "-n", name, "--yes", check=False)
    am.log(f"finished: collected {sorted(done)}, failed {failed}, never started {pending}, still running {sorted(running)}")


try:
    main()
except BaseException:  # noqa: BLE001
    am.log("driver error, group KEPT (containers may still run); rerun this script or azure_match.py --cleanup:\n" + traceback.format_exc())
    raise SystemExit(1)
else:
    am.log(f"deleting resource group {RG}")
    am.az("group", "delete", "-n", RG, "--yes", check=False)
    am.log("cleanup confirmed" if not am.az("group", "exists", "-n", RG, check=False) else "WARNING: group still exists")

