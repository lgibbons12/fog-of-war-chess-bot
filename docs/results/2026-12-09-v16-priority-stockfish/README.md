# V16 priority queue with Stockfish leaves

**Verified** on Apple M5 Pro, Python 3.12.1, native Misty Rust, and Stockfish
19. The six-ply smoke game used the starter baseline as White (seed 2)
and the tree variant as Black (seed 1) with its book disabled.
[Raw diagnostics](smoke.txt), [test output](tests.txt), and
[ADR 0079](../../adr/0079-v16-priority-stockfish-tree.md).

From the V16 repository, with `fow_native_dir` set to the directory
containing the native Rust extension, run the following.

```sh
export FOW_STOCKFISH="$(command -v stockfish)"
export PYTHONPATH="$PWD:$fow_native_dir"
out=docs/results/2026-12-09-v16-priority-stockfish
python3 -u "$out/smoke.py"
python3 -c 'import fow_rust, pytest, sys; raise SystemExit(pytest.main(sys.argv[1:]))' -q tests/test_opponent_belief_tree.py tests/test_hidden_safety.py tests/test_fog_endgame.py tests/test_opp_model.py tests/test_stockfish_agent.py test_uniform_random.py
```

**Unverified:** depth distribution and playing strength over full games.

A repeat of the same smoke command measured 317 ms and 500 ms for the two
tree turns that reached 1,000 simulated plies. These timings cover the
tree rerank after V16's original move selection, including the final
safety check if invoked. [Raw timing](timing-smoke.txt).

A separate run with `python3 -u "$out/smoke.py" 3000` kept the existing
wall-clock limits. The two tree turns completed four plies in 985 ms
and 1,114 ms, charging 2,455 and 2,039 simulated plies. The selected moves
matched the 1,000-ply timing run. [Raw 3,000-ply timing](timing-3000-smoke.txt).
