"""Play one harness match on many Azure Container Instances and pool the results.

    python scripts/azure_match.py A B --pairs 200 [--seed 0] [--shards N] [--ref REF | --bundle FILE]

Same games and the same report as ``python -m harness.cli A B --pairs P --seed S``:
shard k plays pairs [k*P/N, (k+1)*P/N) with the harness's own ``pair_seeds``, under
the harness's 180 s + 2 s clocks. Only the run's wall time differs.

How it works (needs the Azure CLI, signed in with ``az login``; no keys in files):

1. ``git archive`` the ref under test (default HEAD; ``--ref origin/x`` fetches x;
   ``--bundle F`` fetches from a git bundle). Uncommitted changes are NOT sent.
2. Make one resource group (tagged ``purpose=fow-azure-match``) holding a storage
   account for the source tarball and the results.
3. Start containers (``python:3.14.8-slim`` by default) in the regions the
   subscription allows, as many at once as the per-region core quota fits. Each
   runs ``scripts/azure_shard_boot.py``: download source, ``pip install``, play its
   pairs, upload a JSONL of ``GameSummary`` rows. More shards than slots queue.
4. Pool the rows and print the harness.cli report; save everything under ``--out``.
5. Delete the resource group, always (also on error or Ctrl-C). ``--cleanup`` alone
   deletes any group left over from a run that was killed.

Standard library only. All Azure calls go through the ``az`` command.
"""
from __future__ import annotations

import argparse
import base64
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field, fields
import datetime as dt
import json
import math
import os
from pathlib import Path
import random
import shutil
import string
import subprocess
import sys
import tempfile
import time

REPO = Path(__file__).resolve().parent.parent


# ---------- scoring: same rules as harness/stats.py, copied so the laptop needs no chess ----------
# (tests/test_azure_match.py checks the copy against harness.stats.)

@dataclass(frozen=True)
class GameSummary:
    """One game from agent A's point of view (fields of harness.match.GameSummary)."""
    pair: int
    a_color: str
    result: str
    reason: str
    plies: int
    a_think_total: float
    a_think_max: float


def a_points(summary: GameSummary) -> float:
    if summary.result == "1/2-1/2":
        return 0.5
    return 1.0 if (summary.result == "1-0") == (summary.a_color == "white") else 0.0


def wdl(summaries: list[GameSummary]) -> tuple[int, int, int]:
    points = [a_points(s) for s in summaries if s.result != "*"]
    return points.count(1.0), points.count(0.5), points.count(0.0)


def wilson(score: float, n: int, z: float = 1.96) -> tuple[float, float]:
    if n == 0:
        return 0.0, 1.0
    denominator = 1 + z * z / n
    centre = (score + z * z / (2 * n)) / denominator
    half = z * math.sqrt(score * (1 - score) / n + z * z / (4 * n * n)) / denominator
    return max(0.0, centre - half), min(1.0, centre + half)


def score_with_ci(summaries: list[GameSummary]) -> tuple[float, float, float, int]:
    wins, draws, losses = wdl(summaries)
    n = wins + draws + losses
    score = (wins + 0.5 * draws) / n if n else 0.0
    low, high = wilson(score, n)
    return score, low, high, n


def reason_histogram(summaries: list[GameSummary]) -> Counter:
    return Counter(s.reason for s in summaries)


def a_moves(summary: GameSummary) -> int:
    return (summary.plies + 1) // 2 if summary.a_color == "white" else summary.plies // 2

TAG = "purpose=fow-azure-match"
# Azure retail prices for Linux container instances (Sweden Central, Dec 2026).
PRICE_VCPU_HOUR = 0.0466
PRICE_GB_HOUR = 0.00511
DEFAULT_REGIONS = ["swedencentral", "francecentral", "canadacentral", "denmarkeast", "belgiumcentral"]


def log(message: str) -> None:
    """Progress lines go to stderr with a timestamp; the report goes to stdout."""
    print(f"[{time.strftime('%H:%M:%S')}] {message}", file=sys.stderr, flush=True)


def az_command() -> list[str]:
    """The az launcher. Prefer the bundled python.exe of a Windows MSI install
    (calling az.cmd through cmd.exe mangles some arguments)."""
    if os.environ.get("FOW_AZ"):
        return os.environ["FOW_AZ"].split("|")
    uv_python = Path.home() / "AppData" / "Roaming" / "uv" / "tools" / "azure-cli" / "Scripts" / "python.exe"
    if os.name == "nt" and uv_python.exists():
        return [str(uv_python), "-m", "azure.cli"]
    path = shutil.which("az")
    if path is None:
        sys.exit("Azure CLI not found. Install it (winget install -e --id Microsoft.AzureCLI) and run az login.")
    python = Path(path).parent.parent / "python.exe"
    if os.name == "nt" and python.exists():
        return [str(python), "-IBm", "azure.cli"]
    sibling = Path(path).parent / "python.exe"
    if os.name == "nt" and sibling.exists():
        return [str(sibling), "-m", "azure.cli"]
    return [path]


_AZ: list[str] = []


def az_cli() -> list[str]:
    """The az launcher, found on first use."""
    if not _AZ:
        _AZ.extend(az_command())
    return _AZ


def az(*args: str, check: bool = True) -> object:
    """Run ``az ARGS -o json`` and return parsed JSON (None for empty output)."""
    env = dict(os.environ, PYTHONWARNINGS="ignore", AZURE_CORE_ONLY_SHOW_ERRORS="true")
    proc = subprocess.run(az_cli() + list(args) + ["-o", "json"], capture_output=True, text=True, env=env)
    if proc.returncode != 0:
        if check:
            raise AzError(f"az {' '.join(args[:3])} failed: {proc.stderr.strip()[-800:]}")
        return None
    out = proc.stdout.strip()
    return json.loads(out) if out else None


class AzError(RuntimeError):
    pass


# ---------- source ----------

def source_tarball(ref: str, bundle: str | None, dest: Path) -> str:
    """Write ``git archive`` of the ref to ``dest``; return the commit id."""
    def git(*args: str) -> str:
        return subprocess.run(["git", "-C", str(REPO), *args], check=True, capture_output=True,
                              text=True).stdout.strip()
    if bundle:
        heads = git("bundle", "list-heads", bundle).splitlines()
        names = [line.split()[1] for line in heads]
        chosen = ref if ref != "HEAD" else (names[0] if len(names) == 1 else None)
        if chosen is None:
            sys.exit(f"bundle has several heads, pick one with --ref: {names}")
        git("fetch", "-q", "--no-tags", bundle, f"+{chosen}:refs/azure-match/src")
        ref = "refs/azure-match/src"
    else:
        try:
            git("rev-parse", "--verify", "-q", ref + "^{commit}")
        except subprocess.CalledProcessError:
            branch = ref.removeprefix("origin/")
            log(f"fetching {branch} from origin")
            git("fetch", "-q", "origin", f"+refs/heads/{branch}:refs/remotes/origin/{branch}")
            ref = f"origin/{branch}"
    commit = git("rev-parse", ref + "^{commit}")
    subprocess.run(["git", "-C", str(REPO), "archive", "--format=tar.gz", "-o", str(dest), commit], check=True)
    return commit


def registry_names(commit: str) -> str:
    """Text of bot/agents/__init__.py at the commit, to check agent names early."""
    return subprocess.run(["git", "-C", str(REPO), "show", f"{commit}:bot/agents/__init__.py"],
                          capture_output=True, text=True).stdout


# ---------- planning ----------

@dataclass
class Shard:
    index: int
    lo: int
    hi: int
    region: str | None = None
    name: str = ""
    attempts: int = 0
    started: float = 0.0
    finished: float = 0.0
    rows: list = field(default_factory=list)
    meta: dict = field(default_factory=dict)
    error: str = ""
    agent_a: str = ""   # set in --round-robin mode (else args.agent_a / args.agent_b)
    agent_b: str = ""


def region_slots(regions: list[str], cpus: int) -> dict[str, int]:
    """Containers of ``cpus`` cores that fit in each region's free ACI core quota."""
    sub = az("account", "show")["id"]
    slots = {}
    for region in regions:
        url = (f"https://management.azure.com/subscriptions/{sub}/providers/"
               f"Microsoft.ContainerInstance/locations/{region}/usages?api-version=2023-05-01")
        data = az("rest", "--method", "get", "--url", url, check=False)
        if not data:
            continue
        for usage in data["value"]:
            if usage["name"]["value"] == "StandardCores":
                slots[region] = max(0, (usage["limit"] - usage["currentValue"]) // cpus)
    return slots


def allowed_regions() -> list[str]:
    """Regions from an 'allowed locations' policy if there is one, else a default list."""
    for assignment in az("policy", "assignment", "list", check=False) or []:
        for name, param in (assignment.get("parameters") or {}).items():
            if "llowedLocations" in name and isinstance(param.get("value"), list):
                return list(param["value"])
    return DEFAULT_REGIONS


# ---------- containers ----------

def container_spec(shard: Shard, args, boot: str, src_url: str, res_url: str) -> dict:
    env = [
        {"name": "FOW_BOOT", "value": boot},
        {"name": "FOW_SRC_URL", "secureValue": src_url},
        {"name": "FOW_RES_URL", "secureValue": res_url.replace("?", f"shard{shard.index:03d}?", 1)},
        {"name": "FOW_A", "value": shard.agent_a or args.agent_a},
        {"name": "FOW_B", "value": shard.agent_b or args.agent_b},
        {"name": "FOW_STOCKFISH", "value": "/work/bot/engine_bin/stockfish-linux-x86-64-universal"},
        {"name": "FOW_SEED", "value": str(args.seed)},
        {"name": "FOW_LO", "value": str(shard.lo)}, {"name": "FOW_HI", "value": str(shard.hi)},
        {"name": "FOW_WORKERS", "value": str(args.workers)},
        {"name": "FOW_MAX_PLIES", "value": str(args.max_plies)},
        {"name": "FOW_STRICT", "value": "0" if args.lenient else "1"},
        {"name": "PYTHONPATH", "value": "/work"}, {"name": "PYTHONUNBUFFERED", "value": "1"},
    ]
    command = ["python", "-c",
               "import base64,os;exec(compile(base64.b64decode(os.environ['FOW_BOOT']),'boot','exec'))"]
    return {
        "apiVersion": "2023-05-01", "type": "Microsoft.ContainerInstance/containerGroups",
        "name": shard.name, "location": shard.region, "tags": {"purpose": "fow-azure-match"},
        "properties": {
            "osType": "Linux", "restartPolicy": "Never",
            "containers": [{"name": "shard", "properties": {
                "image": args.image, "command": command, "environmentVariables": env,
                "resources": {"requests": {"cpu": args.cpus, "memoryInGB": args.memory}}}}],
        },
    }


def start_shard(shard: Shard, rg: str, spec: dict, tmp: Path) -> None:
    # The spec is JSON, which is valid YAML: az container create --file reads it.
    path = tmp / f"{shard.name}.yaml"
    path.write_text(json.dumps(spec))
    az("container", "create", "-g", rg, "--file", str(path), "--no-wait")
    shard.started = time.time()


def shard_state(rg: str, shard: Shard) -> tuple[str, int | None]:
    data = az("container", "show", "-g", rg, "-n", shard.name, check=False)
    if not data:
        return "Pending", None
    if data.get("provisioningState") == "Failed":
        return "ProvisionFailed", None
    containers = data.get("containers") or []
    view = (containers[0].get("instanceView") or {}) if containers else {}
    current = view.get("currentState") or {}
    return current.get("state") or "Pending", current.get("exitCode")


def download(account: str, key: str, blob: str, dest: Path) -> bool:
    result = az("storage", "blob", "download", "--account-name", account, "--account-key", key,
                "-c", "match", "-n", blob, "-f", str(dest), check=False)
    return result is not None or dest.exists()


# ---------- report ----------

def parse_rows(path: Path) -> tuple[list[GameSummary], dict]:
    names = {f.name for f in fields(GameSummary)}
    rows, meta = [], {}
    for line in path.read_text().splitlines():
        if line.startswith("#meta "):
            meta = json.loads(line[6:])
        elif line.strip():
            data = json.loads(line)
            rows.append(GameSummary(**{k: v for k, v in data.items() if k in names}))
    return rows, meta


def report(args, summaries: list[GameSummary], wall: float, commit: str, shards: list[Shard],
           slots_used: int) -> str:
    """The harness.cli report, plus cloud wall time and cost."""
    out = [f"{args.agent_a} vs {args.agent_b}: {args.pairs} pairs, seed {args.seed}, "
           f"commit {commit[:10]}, {len(shards)} shards"]
    wins, draws, losses = wdl(summaries)
    score, low, high, n = score_with_ci(summaries)
    out.append(f"W/D/L (A): {wins}/{draws}/{losses}  ({n} games)")
    out.append(f"Score (A): {score:.3f}  95% CI [{low:.3f}, {high:.3f}]")
    for color in ("white", "black"):
        c_score, c_low, c_high, c_n = score_with_ci([s for s in summaries if s.a_color == color])
        out.append(f"  A as {color}: {c_score:.3f}  [{c_low:.3f}, {c_high:.3f}]  n={c_n}")
    out.append("Reasons:")
    for reason, count in reason_histogram(summaries).most_common():
        out.append(f"  {count:5d}  {reason}")
    moves = sum(a_moves(s) for s in summaries)
    total = sum(s.a_think_total for s in summaries)
    peak = max((s.a_think_max for s in summaries), default=0.0)
    out.append(f"Mean plies: {sum(s.plies for s in summaries) / max(len(summaries), 1):.1f}")
    out.append(f"Think (A): mean {1000 * total / max(moves, 1):.3f} ms/move, max {1000 * peak:.3f} ms")
    failed = [s for s in shards if s.error]
    if failed:
        out.append(f"ERRORS: {len(failed)} shard(s) failed, their pairs are missing: "
                   + ", ".join(f"#{s.index} [{s.lo},{s.hi})" for s in failed))
    container_seconds = sum(max(0.0, s.finished - s.started) for s in shards if s.started)
    cost = container_seconds / 3600 * (args.cpus * PRICE_VCPU_HOUR + args.memory * PRICE_GB_HOUR)
    play = [s.meta.get("play_seconds", 0) for s in shards if s.meta]
    out.append(f"Cloud: {wall / 60:.1f} min wall, up to {slots_used} containers x {args.cpus} vCPU "
               f"({args.workers} games each at once); slowest shard played {max(play, default=0) / 60:.1f} min")
    out.append(f"Cost: about ${cost:.2f} ({container_seconds / 3600:.2f} container-hours, "
               f"python {next((s.meta.get('python') for s in shards if s.meta), '?')})")
    return "\n".join(out)


# ---------- main ----------

def cleanup_all() -> None:
    groups = az("group", "list", "--tag", TAG) or []
    for group in groups:
        log(f"deleting leftover resource group {group['name']}")
        az("group", "delete", "-n", group["name"], "--yes")
    log(f"done, {len(groups)} group(s) deleted")


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("agent_a", nargs="?")
    parser.add_argument("agent_b", nargs="?")
    parser.add_argument("--pairs", type=int, default=100)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--shards", type=int, default=0, help="default: one per container slot")
    parser.add_argument("--ref", default="HEAD", help="git ref to test (origin/<branch> is fetched)")
    parser.add_argument("--bundle", default=None, help="git bundle file to take --ref from")
    parser.add_argument("--cpus", type=int, default=2, help="vCPUs per container (quota is 6 per region)")
    parser.add_argument("--memory", type=float, default=0, help="GB per container (default 2 per vCPU)")
    parser.add_argument("--workers", type=int, default=0, help="games at once per container (default --cpus)")
    parser.add_argument("--max-plies", type=int, default=1000)
    parser.add_argument("--round-robin", default="",
                        help="comma list of agents: play every pair of them (A-B in both colors, --pairs "
                             "pairs each, in shards of --pairs-per-shard); agent_a/agent_b are not used")
    parser.add_argument("--pairs-per-shard", type=int, default=2)
    parser.add_argument("--vs", default="", help="with --round-robin: play each listed agent against this one only")
    parser.add_argument("--lenient", action="store_true",
                        help="like harness.cli --lenient: component failures switch the component off, "
                             "other agent errors score a loss (default: strict, an error fails the shard)")
    parser.add_argument("--regions", default="", help="comma list (default: allowed by policy)")
    parser.add_argument("--image", default="python:3.14.8-slim")
    parser.add_argument("--out", default="", help="results folder (default replays/azure/<time>)")
    parser.add_argument("--timeout-min", type=float, default=90, help="give up on the run after this")
    parser.add_argument("--keep", action="store_true", help="do not delete Azure resources (debugging)")
    parser.add_argument("--cleanup", action="store_true", help="only delete leftover groups and exit")
    parser.add_argument("--quota", action="store_true", help="only print container slots per region")
    args = parser.parse_args(argv)
    # Deep-search hybrids search on two cores per move, so they get two vCPUs per game.
    roster = [a for a in args.round_robin.split(",") if a]
    two_core = bool(roster) or any(a and a.startswith("hybrid") and "deep" in a and "1core" not in a
                                   for a in (args.agent_a, args.agent_b))
    args.workers = args.workers or max(1, args.cpus // (2 if two_core else 1))
    args.memory = args.memory or 2.0 * args.cpus

    if not az("account", "show", check=False):
        sys.exit("Not signed in to Azure: run  az login")
    if args.cleanup:
        return cleanup_all()
    regions = args.regions.split(",") if args.regions else allowed_regions()
    for provider in ("Microsoft.ContainerInstance", "Microsoft.Storage"):
        if (az("provider", "show", "-n", provider) or {}).get("registrationState") != "Registered":
            log(f"registering {provider} (one time)")
            az("provider", "register", "-n", provider, "--wait")
    slots = {r: n for r, n in region_slots(regions, args.cpus).items() if n > 0}
    capacity = sum(slots.values())
    log(f"container slots ({args.cpus} vCPU each): {slots}  total {capacity}")
    if args.quota:
        return
    if roster:
        args.agent_a, args.agent_b = ("each", args.vs) if args.vs else ("round-robin", "+".join(roster))
    elif not args.agent_a or not args.agent_b:
        parser.error("agent_a and agent_b are required")
    if capacity == 0:
        sys.exit("no container quota available in any region")

    stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    out_dir = Path(args.out or REPO / "replays" / "azure" / f"{stamp}-{args.agent_a}-vs-{args.agent_b}")
    out_dir.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(prefix="fow-azure-"))
    tarball = tmp / "src.tar.gz"
    commit = source_tarball(args.ref, args.bundle, tarball)
    registry = registry_names(commit)
    harness_only = subprocess.run(["git", "-C", str(REPO), "show", f"{commit}:harness/oracle_agent.py"],
                                  capture_output=True, text=True).stdout
    for agent in (roster + ([args.vs] if args.vs else []) or [args.agent_a, args.agent_b]):
        if (f'"{agent}"' not in registry and f'("{agent}"' not in registry
                and f'"{agent}"' not in harness_only):
            sys.exit(f"agent {agent!r} is not in bot/agents/__init__.py at {commit[:10]}")
    log(f"source {commit[:10]} ({tarball.stat().st_size // 1024} KB)")

    if roster:
        # Round-robin: interleave the pairings so every pairing gets its first games early.
        pairings = ([(a, args.vs) for a in roster] if args.vs
                    else [(a, b) for i, a in enumerate(roster) for b in roster[i + 1:]])
        chunks = [(lo, min(lo + args.pairs_per_shard, args.pairs)) for lo in range(0, args.pairs, args.pairs_per_shard)]
        shards = [Shard(0, lo, hi, agent_a=a, agent_b=b) for lo, hi in chunks for a, b in pairings]
        for k, shard in enumerate(shards):
            shard.index = k
        n_shards = len(shards)
    else:
        n_shards = min(args.shards or capacity, args.pairs)
        shards = [Shard(k, k * args.pairs // n_shards, (k + 1) * args.pairs // n_shards) for k in range(n_shards)]
    (out_dir / "shards.json").write_text(json.dumps(
        [{"index": s.index, "a": s.agent_a or args.agent_a, "b": s.agent_b or args.agent_b, "lo": s.lo, "hi": s.hi}
         for s in shards], indent=1))
    suffix = "".join(random.choices(string.ascii_lowercase + string.digits, k=8))
    rg = f"fow-match-{stamp}-{suffix}"
    home = next(iter(slots))
    boot = base64.b64encode((REPO / "scripts" / "azure_shard_boot.py").read_bytes()).decode()
    started = time.time()
    slots_used = 0
    try:
        log(f"creating resource group {rg} in {home}")
        az("group", "create", "-n", rg, "-l", home, "--tags", TAG)
        account = f"fowm{suffix}"
        az("storage", "account", "create", "-n", account, "-g", rg, "-l", home, "--sku", "Standard_LRS",
           "--kind", "StorageV2", "--min-tls-version", "TLS1_2", "--allow-blob-public-access", "false")
        key = az("storage", "account", "keys", "list", "-n", account, "-g", rg)[0]["value"]
        creds = ["--account-name", account, "--account-key", key]
        az("storage", "container", "create", "-n", "match", *creds)
        az("storage", "blob", "upload", *creds, "-c", "match", "-n", "src.tar.gz", "-f", str(tarball), "--overwrite")
        expiry = (dt.datetime.now(dt.timezone.utc) + dt.timedelta(hours=8)).strftime("%Y-%m-%dT%H:%MZ")
        src_sas = az("storage", "blob", "generate-sas", *creds, "-c", "match", "-n", "src.tar.gz",
                     "--permissions", "r", "--expiry", expiry, "--https-only")
        res_sas = az("storage", "container", "generate-sas", *creds, "-n", "match",
                     "--permissions", "cw", "--expiry", expiry, "--https-only")
        base = f"https://{account}.blob.core.windows.net/match"
        src_url, res_url = f"{base}/src.tar.gz?{src_sas}", f"{base}/results/?{res_sas}"

        pending, running, done = list(shards), [], []
        free = dict(slots)
        deadline = started + args.timeout_min * 60
        pool = ThreadPoolExecutor(8)
        while pending or running:
            if time.time() > deadline:
                raise TimeoutError(f"run exceeded --timeout-min {args.timeout_min}")
            # launch
            launches = []
            while pending and any(free.values()):
                shard = pending.pop(0)
                shard.region = max(free, key=free.get)
                free[shard.region] -= 1
                shard.attempts += 1
                shard.name = f"shard{shard.index:03d}-{shard.attempts}"
                launches.append(shard)
            for shard, result in zip(launches, pool.map(
                    lambda s: _try(start_shard, s, rg, container_spec(s, args, boot, src_url, res_url), tmp),
                    launches)):
                if result:
                    log(f"shard {shard.index} could not start in {shard.region}: {result[:300]}")
                    slots.pop(shard.region, None)
                    free.pop(shard.region, None)
                    pending.insert(0, shard)
                    if not free and not running:
                        raise AzError("no region accepted a container")
                else:
                    running.append(shard)
                    log(f"shard {shard.index} pairs [{shard.lo},{shard.hi}) started in {shard.region}")
            slots_used = max(slots_used, len(running))
            time.sleep(15)
            # poll
            states = list(pool.map(lambda s: shard_state(rg, s), running))
            for shard, (state, code) in zip(list(running), states):
                if state not in ("Terminated", "ProvisionFailed"):
                    continue
                shard.finished = time.time()
                running.remove(shard)
                free[shard.region] = free.get(shard.region, 0) + 1
                name = f"shard{shard.index:03d}"
                dest = out_dir / f"{name}.jsonl"
                if code == 0 and download(account, key, f"results/{name}.jsonl", dest):
                    shard.rows, shard.meta = parse_rows(dest)
                    done.append(shard)
                    log(f"shard {shard.index} done: {len(shard.rows)} games in "
                        f"{shard.meta.get('shard_seconds', 0) / 60:.1f} min ({len(done)}/{n_shards})")
                else:
                    logs = subprocess.run(az_cli() + ["container", "logs", "-g", rg, "-n", shard.name],
                                          capture_output=True, text=True).stdout[-2000:]
                    err = out_dir / f"{name}.err"
                    download(account, key, f"results/{name}.err", err)
                    shard.error = f"{state} exit {code}"
                    (out_dir / f"{name}.log").write_text(logs)
                    log(f"shard {shard.index} FAILED ({shard.error}); log in {out_dir / (name + '.log')}")
                    if shard.attempts < 2 and state == "ProvisionFailed":
                        shard.error = ""
                        pending.append(shard)
                    else:
                        done.append(shard)
                pool.submit(az, "container", "delete", "-g", rg, "-n", shard.name, "--yes", check=False)
        pool.shutdown(wait=True)
    finally:
        if args.keep:
            log(f"--keep: resource group {rg} left in place; delete with --cleanup")
        else:
            log(f"deleting resource group {rg} (waits until gone)")
            try:
                az("group", "delete", "-n", rg, "--yes")
                gone = not az("group", "exists", "-n", rg)
                log("cleanup confirmed: resource group gone" if gone else "WARNING: group still exists")
            except AzError as error:
                log(f"WARNING cleanup failed, run --cleanup: {error}")
        shutil.rmtree(tmp, ignore_errors=True)

    wall = time.time() - started
    summaries = sorted((row for s in shards for row in s.rows), key=lambda r: (r.pair, r.a_color != "white"))
    text = report(args, summaries, wall, commit, shards, slots_used)
    with (out_dir / "pooled.jsonl").open("w") as handle:
        for row in summaries:
            handle.write(json.dumps(row.__dict__) + "\n")
    (out_dir / "report.txt").write_text(text + "\n")
    print(text)
    log(f"saved to {out_dir}")
    if any(s.error for s in shards):
        sys.exit(2)


def _try(fn, *args) -> str:
    try:
        fn(*args)
        return ""
    except AzError as error:
        return str(error)


if __name__ == "__main__":
    main()
