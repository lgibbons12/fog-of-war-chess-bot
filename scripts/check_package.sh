#!/bin/bash
# Pre-upload check: unzip the supplied ZIP (default dist/bot.zip) and, from there,
# play one local referee.py game in each color against baseline.py.
# POSIX only (the referee is). PYTHON must have chess installed; its directory
# is put first on PATH so the zip's run.sh finds that python3.
set -euo pipefail
cd "$(dirname "$0")/.."
PYTHON="${PYTHON:-.venv/bin/python}"
# Accept either an executable path or a command name. Resolve symlinks only by
# locating the executable's directory; resolving the interpreter itself can
# escape a managed virtual environment.
if [[ "$PYTHON" == */* ]]; then
    PYTHON_PATH="$PYTHON"
else
    PYTHON_PATH="$(command -v "$PYTHON" || true)"
fi
if [ -z "$PYTHON_PATH" ] || [ ! -x "$PYTHON_PATH" ]; then
    echo "Python interpreter not found: $PYTHON" >&2
    exit 2
fi
PYTHON="$(cd "$(dirname "$PYTHON_PATH")" && pwd)/$(basename "$PYTHON_PATH")"
export PATH="$(dirname "$PYTHON"):$PATH"
REPO="$PWD"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

"$PYTHON" -m zipfile -e "${1:-dist/bot.zip}" "$TMP/bot"
cd "$TMP/bot"
BOT="bash $TMP/bot/run.sh"
BASELINE="$PYTHON $REPO/baseline.py --seed 1"
status=0
for color in white black; do
    if [ "$color" = white ]; then white="$BOT"; black="$BASELINE"; else white="$BASELINE"; black="$BOT"; fi
    "$PYTHON" referee.py --trusted-local --white "$white" --black "$black" \
        --max-plies 1000 --output "$TMP/$color.json"
    "$PYTHON" - "$TMP/$color.json" "$color" <<'EOF' || status=1
import json, sys
replay = json.load(open(sys.argv[1]))
print(f"  bot as {sys.argv[2]}: {replay['result']} {replay['reason']}")
if "failedSide" in replay:
    sys.exit(f"  FAILED: {replay['failedSide']} failed: {replay['reason']}")
EOF
done
exit $status
