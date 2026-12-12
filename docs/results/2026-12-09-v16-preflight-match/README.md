# V16 tree preflight color-swapped match

The current `msf_om2tg_hidden_tree` bot was played simultaneously against the
prior `msf_om2tg_hidden` V16 bot, once with the tree bot White and once with it
Black. Both games used seed 500, 180 seconds plus 2 seconds per move, native
`fow_rust`, Stockfish 19, and the referee's 1,000-ply cap.

## Command

```sh
export FOW_STOCKFISH="$(command -v stockfish)"
export PYTHONPATH="$PWD:/tmp/fow-v16-build.EwdOGK"
runner=/tmp/fow-v16-build.EwdOGK/arena_bot.py
tree="python3 -u $runner --agent msf_om2tg_hidden_tree --seed 500"
prior="python3 -u $runner --agent msf_om2tg_hidden --seed 500"
python3 referee.py --trusted-local --white "$tree" --black "$prior" \
  --base-time 180 --increment 2 --max-plies 1000 --output tree-white.json &
python3 referee.py --trusted-local --white "$prior" --black "$tree" \
  --base-time 180 --increment 2 --max-plies 1000 --output tree-black.json &
wait
```

## Results

**Verified.** Both games completed without warnings, forfeits, or failed
sides. The tree bot split the pair: it lost as White and won as Black. Both
games ended after 85 plies by king capturability.

The retained diagnostics showed no tree-driven move change in either game:
the search usually skipped or retained the V16 baseline. Therefore this pair
verifies protocol compatibility and color-swapped execution, but does not
establish a strength improvement from the tree.

Raw referee outputs: [tree White](tree-white.json), [tree Black](tree-black.json).
