#!/bin/bash
# 60-game confirmation: msf_om2 vs msf_cd_bc, one pair per seed, 2 seeds at a time; skips finished seeds.
cd /home/user/fog-of-war-chess-bot
for s in $(seq 100 129); do
  ls /tmp/bs/m60/*seed${s}.jsonl >/dev/null 2>&1 && continue
  echo $s
done | xargs -P 2 -I{} sh -c '.venv/bin/python -m harness.cli msf_om2 msf_cd_bc --pairs 1 --seed {} --workers 1 --lenient --summary /tmp/bs/m60/tmp{} > /tmp/bs/m60/log{}.txt 2>&1 && cp /tmp/bs/m60/tmp{}/*.jsonl /tmp/bs/m60/res_seed{}.jsonl'
