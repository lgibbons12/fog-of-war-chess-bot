# NeuMan v16 safety after unchanged observations

The experiment compares the recorded v16 source (`af4d856`, `msf_om2tg`) with
`msf_om2tg_hidden`. The new pass runs after the ordinary scoring path if the
opponent's move left the observation identical and at least 90 seconds remain.
It examines up to 8,192 existing belief boards, keeps one witness board per
hidden rook or queen attack on the baseline move when at least two sampled
boards support the attack, and reranks up to seven alternatives within 0.10 of
the baseline score. An alternative cannot increase the uniform sample's count
of king losses or hang a piece to a visible attacker under the existing
visible-hang heuristic. The added pass has a three-second target with a
reserved tail for the batched risk check. The ordinary low-clock guards still
apply.

## Method

An Apple M5 Pro ran Python 3.12, chess 1.11.2 and Homebrew Stockfish 19. The Rust
extension was rebuilt natively from the v16 source and patches documented in
[ADR 0069's build notes](../2026-12-09-rust-ports/BUILD.md). For this macOS build
use the extension-module feature with a dynamic-lookup linker flag.

Each replay feeds only recorded observations, clocks and own moves into the
agent. Before the target turn the replay records actual moves without rerunning
the earlier searches. Each game uses its CRC32 ID as a fixed seed. The actual
board is used by the harness after move selection to assess king capturability
and belief membership. The baseline move and variant move come from one
selection, so they share exactly the same reconstructed belief and initial
engine evaluation. Arena randomness, elapsed observation time, the Stockfish
build and the earlier search history can affect how exactly this recreates the
submitted bot's decisions.

The loss set contains every v16 loss in the 32-game snapshot whose final
opponent response did not change the view. Controls are the last such choice
in each win where one exists. Control scoring detects immediate king losses.
It does not measure overall position quality.

## Reproduction

With the native extension directory available as `$fow_native_dir`, run from
the worktree root. Pre-importing the native extension avoids picking up the
bundled Linux binary on macOS.

```sh
export PYTHONPATH="$fow_native_dir:."
export FOW_STOCKFISH=/opt/homebrew/bin/stockfish
export RAYON_NUM_THREADS=2
out=docs/results/2026-12-09-v16-hidden-safety
replays=../fog-of-war-chess-bot/replays/neuman-v16
python3 -u -c 'import fow_rust,runpy; runpy.run_module("harness.v16_hidden_replay",run_name="__main__")' "$replays" --group loss > "$out/losses.jsonl"
python3 -u -c 'import fow_rust,runpy; runpy.run_module("harness.v16_hidden_replay",run_name="__main__")' "$replays" --group win_control > "$out/controls.jsonl"
python3 "$out/summarize.py"
python3 -m pytest -q tests/test_hidden_safety.py tests/test_protocol.py tests/test_stockfish_agent.py
```

Run the local referee with `--base-time 180 --increment 2 --max-plies 1000`,
using `bot.protocol --seed 500` for both agents. Swap colors for the second
game. Use subprocesses so each bot has its own Stockfish process and so the
referee charges the protocol time. The two games ran in parallel with the
replay workloads. Treat their timings and outcomes as smoke-test evidence.

See [the ADR](../../adr/0072-v16-unchanged-view-safety.md) and [the project log](../../log.md#v16-unchanged-view-safety).

## Replay results

| Group | Cases | Actual board retained | v16 immediate losses | Variant immediate losses | Moves changed |
|---|---:|---:|---:|---:|---:|
| Final decisions in losses | 10 | 10 | 10 | 6 | 4 |
| Unchanged-view turns from wins | 17 | 17 | 0 | 0 | 0 |

The four saves were 5mz2px5c, mzdshkgv, g7qx5akq and a8aerg6s. In
mzdshkgv, v16 replayed `b5b6` and the pass switched to `g1h1`, escaping
the hidden queen. The pass ran on nine losses and twelve controls.
Median added time was 4 ms in losses and 9 ms in controls. The maximum
across both groups was 171 ms. The one loss below the 90-second threshold
skipped the pass. All 10 reconstructed loss beliefs contained the actual
board, so the extra time improved choice among existing hypotheses.
Thirteen targeted tests passed and one was skipped.

The shortlist sensitivity run removes the score margin and seven-move limit
for the five clock-eligible misses. It keeps the acceptance rule, sample
and existing clock floor. Reproduce with `--wide --ids dbxc9sss j3pmhyri
zhm5ncno jz16a152 fbxynffx` on the replay command.

The wider shortlist recovered two of those five decisions, j3pmhyri and
fbxynffx, without changing the baseline choice on those two replay runs.
In fbxynffx it selected `c3g7`, blocking the hidden queen's diagonal.
The remaining three still selected the losing move.

## Local color-swapped smoke test

The default experimental variant won both games at 180+2, as White in 68
plies and as Black in 109 plies. Both ended by king capturability and the
referee emitted no warnings. These two games establish protocol viability
on the local build and are too few to estimate strength.
[Match summaries](match-summary.jsonl).

The commands below assume `$fow_native_dir/arena_bot.py` imports
`fow_rust` and calls `runpy.run_module("bot.protocol", run_name="__main__")`.

```sh
runner="$fow_native_dir/arena_bot.py"
base="python3 -u $runner --agent msf_om2tg --seed 500"
variant="python3 -u $runner --agent msf_om2tg_hidden --seed 500"
mkdir -p replays/v16-hidden-safety
python3 referee.py --trusted-local --white "$variant" --black "$base" --base-time 180 --increment 2 --max-plies 1000 --output replays/v16-hidden-safety/hidden-white.json
python3 referee.py --trusted-local --white "$base" --black "$variant" --base-time 180 --increment 2 --max-plies 1000 --output replays/v16-hidden-safety/hidden-black.json
```

The wider pass also left all 17 control moves unchanged relative to their
same-run baselines. This sensitivity check was added after inspecting the
default misses. The live smoke test used the default shortlist.
