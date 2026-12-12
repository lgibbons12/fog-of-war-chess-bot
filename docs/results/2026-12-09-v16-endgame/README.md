# Fog-aware endgame depth

`msf_om2tg_endgame` extends the unchanged-observation variant
`msf_om2tg_hidden`. It spends up to three extra seconds when there are
at most eight pieces per side on the sampled boards and at least 90 seconds
remain. Opening-book moves and obvious king captures use the existing path.

The search ranks root candidates with one-ply safety and always includes the
incumbent move. It searches our move, an opponent reply, our next move and
one more opponent reply. The opponent can choose a tactically strong reply
on each sampled board. Our next move is shared by all continuations with
the same pair of observations, including continuations that individually
fell below the reply shortlist. Terminal scores use the referee's rules.
Quiet leaf scores account for material, king exits and pawn progress.
The search uses the incumbent's own-placement repetition history as a
penalty for winning positions. It does not reconstruct exact historical
threefold state for each hypothetical board.

## Fit and evaluation

The fit uses the first late-game decision with at most eight pieces per side
and at least 90 seconds on the bot's clock. The board counts determine
replay eligibility only. The agent itself sees only observations, clocks and
its own prior moves. A CRC32 game-ID split gives nine training games and
eleven held-out games. Three settings vary worlds, shortlisted moves and
opponent replies. Fit first minimizes immediate losses on the actual boards,
then maximizes mean score improvement clipped to nine pawns in either
direction, then prefers lower median runtime. The fit does not change any
neural model, Stockfish weights or opponent-model weights.

The outcome proxy measures the worst terminal outcome or remaining material
on the actual board after the opponent's next move. It does not measure
game conversion or later survival. The deeper Stockfish comparator tripled
the node budget and used a 7.5-second scoring deadline. This gives it up to
roughly the regular maximum plus the endgame extension. The two methods'
actual elapsed times were measured separately.

The replay feeds historical moves without rerunning earlier searches.
The native v16 Rust extension and Homebrew Stockfish 19 ran on Apple M5 Pro,
Python 3.12 with python-chess 1.11.2. See the
[macOS setup for the preceding experiment](../2026-12-09-v16-hidden-safety/README.md).

```sh
export PYTHONPATH="$fow_native_dir:."
export FOW_STOCKFISH=/opt/homebrew/bin/stockfish
export RAYON_NUM_THREADS=2
out=docs/results/2026-12-09-v16-endgame
games=../fog-of-war-chess-bot/replays/neuman-v16
for split in train holdout; do
    python3 -u -c 'import fow_rust,runpy; runpy.run_module("harness.v16_endgame_tune",run_name="__main__")' "$games" --split "$split" > "$out/$split.final.jsonl"
done
python3 "$out/fit.py" > "$out/fit.json"
python3 -m pytest -q tests/test_fog_endgame.py tests/test_hidden_safety.py tests/test_protocol.py tests/test_stockfish_agent.py
```

## Results

The fit selected the narrow setting (two worlds, four own candidates, three
opponent replies, 25-point margin). On training games, it improved two
material proxies but introduced one immediate loss. The unguarded fitted
setting also introduced an immediate loss on the held-out games.

| Held-out result, 11 positions | Immediate losses | Better proxy | Worse proxy | Median extra search |
|---|---:|---:|---:|---:|
| Fitted search | 1 | 1 | 1 | 0.103 s |
| Fitted search with post-fit safety guard | 0 | 1 | 0 | 0.10 s |
| Deeper Stockfish comparison | 0 | 1 | 0 | 1.351 s |

The ordinary baseline had no immediate losses in these eleven positions.
The registered experimental agent includes the guard. It samples up to
2,048 worlds and rejects overrides whose immediate king-loss count exceeds
the incumbent's. This guard blocked the training regression in jz16a152
and the held-out regression in pf669qkl. The guard was motivated by earlier
results, so its replay numbers are a post-fit diagnostic.

The two short live continuations controlled the opponent and replay prefix.
They used separate locally measured clocks and stopped after 12 plies or a
terminal result. In the leading position (bdvab8eg), the guarded variant
won in 6 plies and the baseline won in 10. In the trailing position
(dbxc9sss), the guarded variant lost in 7 plies while the baseline survived
all 12. This is mixed evidence and does not support promoting the experimental
variant.

To reproduce the post-fit guard run, add `--config narrow --guard` to the
holdout command. Add `--config narrow --guard --ids jz16a152` to the train
command for the targeted regression check. To reproduce a continuation,
pass the individual replay JSON and either `msf_om2tg_hidden` or
`msf_om2tg_endgame` to the `harness.v16_endgame_continue` module using the
same native-extension pre-import as the replay command.

Targeted suite: 16 passed, 1 skipped.
