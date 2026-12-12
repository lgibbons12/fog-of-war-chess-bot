#!/bin/bash
# one game: $1 = index; even -> om1 white, odd -> bc white
cd /home/user/fog-of-war-chess-bot
A=".venv/bin/python -u -m bot.protocol --agent msf_om1"
B=".venv/bin/python -u -m bot.protocol --agent msf_cd_bc"
if [ $(( $1 % 2 )) -eq 0 ]; then W="$A"; K="$B"; else W="$B"; K="$A"; fi
.venv/bin/python referee.py --trusted-local --white "$W" --black "$K" --max-plies 1000 --output /tmp/rs/match/g$1.json > /tmp/rs/match/out$1.txt 2> /tmp/rs/match/err$1.txt
