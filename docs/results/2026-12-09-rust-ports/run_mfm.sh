#!/bin/bash
cd /home/user/fow-port
source /home/user/fog-of-war-chess-bot/.venv/bin/activate
for g in "$@"; do
  FOW_PY_PORTS=1 python /tmp/bs/port/mfm.py $g msf_om2tg /tmp/bs/port/mfm/${g}_py.jsonl 2>/tmp/bs/port/mfm/${g}_py.err &
  python /tmp/bs/port/mfm.py $g msf_om2tg /tmp/bs/port/mfm/${g}_rs.jsonl 2>/tmp/bs/port/mfm/${g}_rs.err &
done
wait
