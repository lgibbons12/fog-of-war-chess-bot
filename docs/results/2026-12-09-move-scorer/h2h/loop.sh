#!/bin/bash
# worker $1 of $2: games $1, $1+$2, ... until /root/work/h2h/STOP exists
w=$1; n=$2; i=$w
while [ ! -f /root/work/h2h/STOP ]; do
  [ -f /root/work/h2h/g$i.json ] || /root/work/h2h/game.sh $i
  i=$(( i + n ))
done
