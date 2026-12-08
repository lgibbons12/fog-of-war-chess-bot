#!/bin/bash
# Build an arena ZIP with bot/ (as a package), referee.py, and a
# root run.sh that starts the arena agent (default misty; override with
# `scripts/package.sh <registry name> [output.zip]`). harness/, tests/, replays and
# virtualenvs are never included. Needs only a Python 3 (stdlib zipfile).
set -euo pipefail
cd "$(dirname "$0")/.."

if [ -n "${PYTHON:-}" ]; then :
elif [ -x .venv/bin/python ]; then PYTHON=.venv/bin/python
elif [ -x .venv/Scripts/python.exe ]; then PYTHON=.venv/Scripts/python.exe
else PYTHON=python3
fi

AGENT="${1:-misty}"
OUTPUT="${2:-dist/bot.zip}"
"$PYTHON" - "$AGENT" "$OUTPUT" <<'EOF'
import sys
from pathlib import Path
import zipfile

from bot.agents import REGISTRY

agent = sys.argv[1]
output = Path(sys.argv[2])
if agent not in REGISTRY:
    raise SystemExit(f"unknown agent {agent!r}; choose from {sorted(REGISTRY)}")

RUN_SH = """#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
exec python3 -u -m bot.protocol --agent {agent}
"""

uses_engine = "sf" in agent.split("_") or agent.startswith(("sf_", "misty_sf", "msf_"))
BUILD_SH = """#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
chmod +x engines/stockfish-linux
python3 -m compileall -q bot referee.py || true
"""

SF_AGENTS = ("sf_", "misty_sf", "msf_")
BUILD_SH_SF = """#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
chmod +x bot/engine_bin/stockfish-linux-x86-64-universal || true
python3 -m compileall -q bot referee.py || true
"""

output.parent.mkdir(parents=True, exist_ok=True)
with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as archive:
    info = zipfile.ZipInfo("run.sh")
    info.external_attr = 0o100755 << 16
    info.compress_type = zipfile.ZIP_DEFLATED
    archive.writestr(info, RUN_SH.format(agent=agent))
    archive.write("referee.py", "referee.py")
    archive.write("credits.txt", "credits.txt")
    archive.write("GPL-2.0.txt", "GPL-2.0.txt")
    if agent.startswith("obscuro"):
        # Bundled Stockfish 19 (GPLv3: binary, license, authors and source) and a
        # build.sh that marks it executable and precompiles the bot (ADR 0037).
        engine = Path("engines/stockfish-linux")
        if not engine.is_file():
            raise SystemExit("engines/stockfish-linux missing: see docs/adr/0037")
        info = zipfile.ZipInfo("engines/stockfish-linux")
        info.external_attr = 0o100755 << 16
        info.compress_type = zipfile.ZIP_DEFLATED
        archive.writestr(info, engine.read_bytes())
        for extra in ("engines/STOCKFISH-COPYING.txt", "engines/STOCKFISH-AUTHORS.txt"):
            archive.write(extra, extra)
        for path in sorted(Path("engines/stockfish-src").rglob("*")):
            if path.is_file():
                archive.write(path, path.as_posix())
        info = zipfile.ZipInfo("build.sh")
        info.external_attr = 0o100755 << 16
        archive.writestr(info, BUILD_SH)
    if agent.startswith(("misty_sf", "msf_")):
        info = zipfile.ZipInfo("build.sh")
        info.external_attr = 0o100755 << 16
        archive.writestr(info, BUILD_SH_SF)
    for path in sorted(Path("bot").rglob("*")):
        if path.is_file() and "__pycache__" not in path.parts and path.suffix != ".pyc":
            if "engine_bin" in path.parts:
                # Stockfish agents only ("sf" in the agent name), and only the Linux binary plus its
                # license, with the executable bit set.
                if not uses_engine or path.suffix == ".exe":
                    continue
                info = zipfile.ZipInfo.from_file(path, path.as_posix())
                info.external_attr = (0o100755 if path.suffix == "" else 0o100644) << 16
                info.compress_type = zipfile.ZIP_DEFLATED
                with open(path, "rb") as handle:
                    archive.writestr(info, handle.read())
                continue
            archive.write(path, path.as_posix())
    if uses_engine and not (Path("bot/engine_bin") / "stockfish-linux-x86-64-universal").is_file():
        raise SystemExit("bot/engine_bin/stockfish-linux-x86-64-universal missing: run scripts/fetch_stockfish.sh")
    names = archive.namelist()
print(f"{output}: agent {agent}, {len(names)} files")
for name in names:
    print("  " + name)
EOF
