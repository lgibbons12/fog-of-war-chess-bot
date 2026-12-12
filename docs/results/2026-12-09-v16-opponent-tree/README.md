# V16 opponent-belief tree head-to-head

The opponent-tree variant `msf_om2tg_hidden_tree` played the preceding V16 variant `msf_om2tg_hidden` once in each color. Both used their normal opening books, seed 500, 180 seconds plus 2 seconds per move, and the local trusted referee's 1,000-ply cap. The games ran concurrently on an Apple M5 Pro with arm64 macOS 27.2.1, Python 3.12.1, a local arm64 build of Misty's Rust extension, and Stockfish 19.

## Reproduce the match

From the V16 repository, set `fow_native_dir` to the directory containing the native `fow_rust` extension. The `arena_bot.py` entrypoint there preimports `fow_rust` before running `runpy.run_module("bot.protocol", run_name="__main__")`.

```sh
export FOW_STOCKFISH="$(command -v stockfish)"
export PYTHONPATH="$PWD:$fow_native_dir"
runner="$fow_native_dir/arena_bot.py"
tree="python3 -u $runner --agent msf_om2tg_hidden_tree --seed 500"
prior="python3 -u $runner --agent msf_om2tg_hidden --seed 500"
mkdir -p replays/v16-opponent-tree
python3 -u referee.py --trusted-local --white "$tree" --black "$prior" --base-time 180 --increment 2 --max-plies 1000 --output replays/v16-opponent-tree/tree-white.json &
white_job=$!
python3 -u referee.py --trusted-local --white "$prior" --black "$tree" --base-time 180 --increment 2 --max-plies 1000 --output replays/v16-opponent-tree/tree-black.json &
black_job=$!
wait "$white_job"
wait "$black_job"
```

## Logging verification

**Verified.** The reply weights now use the total mass of the worlds selected for the root search. A six-ply referee smoke game with the tree as Black, opening book disabled, tree seed 1, and starter baseline seed 2 showed individual reply weights of 0.167 from six equally weighted searched worlds. Another turn logged a split of 0.833 and 0.167. [Raw diagnostics](logging-smoke.jsonl).

The unit regression is `test_search_scores_complete_root` in `tests/test_opponent_belief_tree.py`. It supplies a search world with 0.3 of the original posterior mass and checks that its predicted reply is logged at weight 1.0.

See [ADR 0074](../../adr/0074-v16-opponent-belief-tree.md) and the [project log](../../log.md#v16-opponent-belief-tree).

**Verified.** All 30 targeted tests passed with the native extension preloaded. An earlier run without the preload fell back to Python and failed the existing Rust-specific opponent-model test. [Native test output](native-tests.log) and [Python fallback test output](tests-without-native-preload.log).

```sh
python3 -c 'import fow_rust, pytest, sys; raise SystemExit(pytest.main(sys.argv[1:]))' -q tests/test_opponent_belief_tree.py tests/test_hidden_safety.py tests/test_fog_endgame.py tests/test_opp_model.py test_uniform_random.py
```

## Match results

**Verified.** The variants split the pair, with Black winning both games by king capturability. The referee reported zero warnings and zero forfeits.

| Tree color | Tree result | Plies |
|---|---|---:|
| White | Loss | 89 |
| Black | Win | 93 |

The referee retains a bounded stderr tail. One tree attempt was visible in each retained tail. Neither produced a usable root score, and both kept the prior choice. The retained logs provide no evidence of a tree-driven move change in this pair. Two games do not establish a strength difference. [Match summaries](match-summary.jsonl) and [retained tree decisions](retained-tree-turns.jsonl).
