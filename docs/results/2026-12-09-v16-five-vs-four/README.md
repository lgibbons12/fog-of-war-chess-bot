# V16 five-ply versus four-ply

The five-ply configuration played the preceding four-ply configuration once in
each color. Both used seed 500, 180 seconds plus 2 seconds per move, normal
opening books, and a 1,000-ply cap. They used the same executable code with the
prior configuration set to a maximum depth of four and a 650 ms deepening
budget. The newer configuration uses a maximum depth of five and a one-second
deepening budget. This comparison includes the change in the time budget.

The games ran concurrently on an Apple M5 Pro with arm64 macOS, Python 3.12.1,
Stockfish 19, and a local arm64 build of the Misty Rust extension. The local
referee retained the full diagnostics for analysis.

## Reproduce

From the V16 repository, set `fow_native_dir` to the directory containing the
native `fow_rust` extension, then run the following.

```sh
export FOW_STOCKFISH="$(command -v stockfish)"
export PYTHONPATH="$PWD:$fow_native_dir"
out=docs/results/2026-12-09-v16-five-vs-four
python3 -u "$out/compare.py" white > "$out/five-white.json" &
white_pid=$!
python3 -u "$out/compare.py" black > "$out/five-black.json" &
black_pid=$!
wait "$white_pid"
wait "$black_pid"
```

See [ADR 0076](../../adr/0076-v16-five-ply-tree.md) and [test output](tests.log).

## Full games

**Verified.** The newer configuration went 1–1. Both games ended by king
capturability with no referee warnings or forfeits.

| Five-ply bot color | Result | Plies |
|---|---|---:|
| White | Loss | 85 |
| Black | Win | 89 |

Each bot logged one tree attempt per game. None completed the three-ply
comparison, so neither configuration used a deeper score. The pair
does not measure the playing-strength effect of the fifth ply.

[White result](five-white.json), [Black result](five-black.json),
[White game tree diagnostics](five-white-turns.jsonl), and
[Black game tree diagnostics](five-black-turns.jsonl).

## Opening book disabled

**Verified.** Both short games reached the 12-ply cap. The newer
configuration completed five plies on four turns, with a mean deepening
time of 510 ms on those turns. Both games played the same sequence of
moves. At ply 9, the fifth ply changed the scores for ...Bg7 and ...Nd7,
but both configurations still selected ...Nd7.

Reproduce with the same commands above and append `no-book` after the color.
[White game diagnostics](five-white-no-book-turns.jsonl) and
[Black game diagnostics](five-black-no-book-turns.jsonl).
