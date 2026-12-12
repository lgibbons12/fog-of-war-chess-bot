#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
exec python3 -u -m bot.protocol --agent msf_om2tg_hidden_tree "$@"
