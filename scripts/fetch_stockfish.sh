#!/bin/bash
# Download the official Stockfish 19 "universal" builds into bot/engine_bin/ (gitignored).
# The Linux one is bundled by scripts/package.sh for sf_* agents; the Windows one is for local tests.
# Source: https://github.com/official-stockfish/Stockfish/releases/tag/sf_19 (GPLv3; license copied alongside).
set -euo pipefail
cd "$(dirname "$0")/.."
DEST=bot/engine_bin
BASE=https://github.com/official-stockfish/Stockfish/releases/download/sf_19
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
mkdir -p "$DEST"
curl -sSL -o "$TMP/lin.tar.gz" "$BASE/stockfish-linux-x86-64-universal.tar.gz"
tar xzf "$TMP/lin.tar.gz" -C "$TMP"
cp "$TMP/stockfish/stockfish-linux-x86-64-universal" "$DEST/"
cp "$TMP/stockfish/Copying.txt" "$DEST/STOCKFISH-COPYING.txt"
chmod +x "$DEST/stockfish-linux-x86-64-universal"
if [ "${1:-}" = "--windows" ]; then
    curl -sSL -o "$TMP/win.zip" "$BASE/stockfish-windows-x86-64-universal.zip"
    (cd "$TMP" && unzip -q -o win.zip -d win)
    cp "$TMP/win/stockfish/stockfish-windows-x86-64-universal.exe" "$DEST/"
fi
sha256sum "$DEST"/stockfish-* 2>/dev/null || true
