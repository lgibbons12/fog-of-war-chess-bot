#!/bin/bash
# Head-to-head referee games between two checkouts of the bot (dev only).
# Usage: h2h_referee.sh N FIRST NEW_DIR BASE_DIR OUT [NEW_AGENT] [BASE_AGENT]
#   Plays N games with seeds FIRST.., alternating colors (odd game: NEW is White),
#   `python -u -m bot.protocol --agent NEW_AGENT|BASE_AGENT` (default obscuro) run from
#   their own directory, real clock 180+2, 1000-ply cap. Replays and logs go to OUT.
set -u
N=$1; FIRST=$2; NEW=$3; BASE=$4; OUT=$5; NA=${6:-obscuro}; BA=${7:-$NA}
mkdir -p "$OUT"
for i in $(seq "$FIRST" $((FIRST + N - 1))); do
  NEWCMD="sh -c 'cd $NEW && exec python -u -m bot.protocol --agent $NA --seed $i'"
  BASECMD="sh -c 'cd $BASE && exec python -u -m bot.protocol --agent $BA --seed $((i + 1000))'"
  if [ $((i % 2)) = 1 ]; then W=$NEWCMD; B=$BASECMD; c=w; else W=$BASECMD; B=$NEWCMD; c=b; fi
  python "$NEW/referee.py" --trusted-local --white "$W" --black "$B" --max-plies 1000 \
      --output "$OUT/g${i}_new_$c.json" > "$OUT/g${i}.log" 2>&1
done
echo done > "$OUT/DONE_$FIRST"
