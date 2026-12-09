#!/bin/bash
# game $1: opponent = v16 (msf_om2tg) for even pair index, variant A (msf_om2tg_hang) for odd; colours alternate.
cd /root/work/repo
i=$1
pair=$(( i / 2 ))
if [ $(( pair % 2 )) -eq 0 ]; then OPP=msf_om2tg; else OPP=msf_om2tg_hang; fi
A="../venv/bin/python -u -m bot.protocol --agent msf_om2tg_ms"
B="../venv/bin/python -u -m bot.protocol --agent $OPP"
if [ $(( i % 2 )) -eq 0 ]; then W="$A"; K="$B"; WN=ms; BN=$OPP; else W="$B"; K="$A"; WN=$OPP; BN=ms; fi
../venv/bin/python referee.py --trusted-local --white "$W" --black "$K" --max-plies 1000 --output /root/work/h2h/g$i.json > /root/work/h2h/out$i.txt 2> /root/work/h2h/err$i.txt
echo "$i $WN $BN $(head -n1 /root/work/h2h/out$i.txt)" >> /root/work/h2h/results.txt
