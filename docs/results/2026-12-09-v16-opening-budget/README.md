# V16 opening search and post-opening budget

The candidate `msf_om2tg_hidden_tree_opening` played the prior V16
`msf_om2tg_hidden` once in each color at 180 seconds plus 2 seconds a move.
Both used seed 500 and the referee's 1,000-ply limit. The games ran
concurrently on Apple M5 Pro with arm64 macOS, Python 3.12.1, a native Misty
Rust build, and Stockfish 19.

The candidate bypasses book and conversion shortcuts when the analysis
clock is healthy. It screens the legal roots on its first three turns and
prioritizes completing each depth across roots. These turns have a
ten-second wall-clock allowance and no fixed simulated-ply cap. This is a
breadth-first ordering of the existing belief-limited search. After the
third turn it uses the priority queue and stops at the five-second analysis
deadline or 5,000 simulated plies. The seed scorer and tree share the
wall-clock window. The candidate reserves a small amount of time for the
final safety check and keeps a low-clock fallback. Belief processing on
observation receipt and referee overhead are outside the analysis window.

## Reproduce

From the V16 repository, set `fow_native_dir` to the directory containing
the local `fow_rust` extension and run the following.

```sh
export FOW_STOCKFISH="$(command -v stockfish)"
export PYTHONPATH="$PWD:$fow_native_dir"
out=docs/results/2026-12-09-v16-opening-budget
python3 -u "$out/compare.py" white > "$out/variant-white.json" &
white_pid=$!
python3 -u "$out/compare.py" black > "$out/variant-black.json" &
black_pid=$!
wait "$white_pid"
wait "$black_pid"
```

[ADR 0080](../../adr/0080-v16-opening-budget.md) and [test output](tests.txt).

## Results

**Verified.** The candidate lost as White in 57 plies and as Black in
56 plies, both by king capturability. There were no warnings or forfeits.

| Candidate color | Opening root counts, screened at two plies | Deepest completed opening comparisons | Later searches logged | Deepest later comparison |
|---|---|---|---:|---:|
| White | 20/20, 30/30, 33/33 | 17, 3, 2 | 16 | 2 |
| Black | 20/20, 29/29, 38/38 | 8, 15, 12 | 19 | 20 |

All six opening turns completed the two-ply screen. The deeper comparisons
covered smaller sets as candidate lines became unavailable or the clock ran
out. Post-opening work stayed within 5,000 simulated plies. The longest
logged post-opening decision was 3.74 seconds and the largest post-opening
search used 5,000 plies, both in the Black game. The candidate changed 5
baseline moves while playing White and 7 while playing Black.

[White result](variant-white.json), [Black result](variant-black.json),
[White turns](variant-white-turns.jsonl), and
[Black turns](variant-black-turns.jsonl).
