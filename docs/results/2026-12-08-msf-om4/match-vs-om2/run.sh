#!/bin/bash
# 60-game confirmation: msf_om2 vs msf_cd_bc, one pair per seed, 2 seeds at a time; skips finished seeds.
cd /home/user/fog-of-war-chess-bot
for s in $(seq 200 229); do
  ls /tmp/bs/m4/*seed${s}.jsonl >/dev/null 2>&1 && continue
  echo $s
done | xargs -P 2 -I{} sh -c '.venv/bin/python -m harness.cli msf_om4 msf_om2 --pairs 1 --seed {} --workers 1 --lenient --summary /tmp/bs/m4/tmp{} > /tmp/bs/m4/log{}.txt 2>&1 && cp /tmp/bs/m4/tmp{}/*.jsonl /tmp/bs/m4/res_seed{}.jsonl'
