# Why the opening-budget V16 variant lost both games

This audit covers the two seed-500 games against `msf_om2tg_hidden`
from before opening randomization. It reconstructs the referee boards from
the played moves and uses static exchange evaluation to diagnose the
immediate tactics. Actual boards are used only for this offline audit.
The belief reconstruction uses the same 48-history beam and 144-history
retry with ample time. Live deadline truncation can yield different worlds.

## White loss

At move 19, the tree overrode V16's `hxg3` with `Qxe6+` after a
two-ply comparison. The tree scored its queen move 1.00 and V16's
move 0.884. Black answered `fxe6`, taking the queen. The f7 pawn was
hidden before the move and became visible after the queen moved. The
actual position was absent from the rebuilt 19-world beam. On the actual
board, static exchange scored the queen move at −800 cp and `hxg3`
at +100 cp. These are local tactical values. The replay does not show
how the game would have played out after the alternative.

## Black loss

At move 8, both the tree and the underlying V16 scorer chose `...Qxg5`.
White answered `Nxg5` with a knight hidden on f3. The actual position
survived in the six highest-weight worlds in the offline reconstruction.
The live tree listed `Nxg5` with 15.2% reply weight. Only the original
V16 move had a score in the final six-ply comparison, so there was no
challenger at the selected depth. The actual-board static exchange loss
was −570 cp. This error is consistent with averaging across outcomes
and failing to compare a safer move at the same depth.

Two earlier overrides also favored inaccurate predictions. `1...e5`
allowed `dxe5`, and `4...Bb4+` passed up the immediate `...Nxe5`
capture while White played `c3`.

## Across both games

**Verified.** The actual reply appeared among the three logged replies
on 12 of 41 tree turns with a recorded prediction, and on 3 of 12
overrides. These are descriptive counts from two games, with only
the logged replies available. Each losing side had zero king-safe
moves on the actual board at its final turn. The final moves were
forced losses by then.

The white queen loss points to belief coverage and a shallow override.
The black queen loss points to tactical downside even when the dangerous
reply is represented. Search depth alone addresses neither failure.

Reproduce from the V16 repository after recreating
[the two game replays](../2026-12-09-v16-opening-budget/README.md):

```sh
out=docs/results/2026-12-09-v16-opening-loss-review
PYTHONPATH=. python3 "$out/analyze.py" > "$out/audit.jsonl"
```

[Raw audit](audit.jsonl).

## Broader V16 belief at the two queen-loss decisions

**Verified offline.** Replaying only the observations and our recorded moves
into V16's native belief produced the following tactical counts. The White
sample was uniform over the reconstructed V16 belief. The Black case was
small enough to evaluate every retained board. These are reconstruction
statistics and are not claimed as the exact live selection samples.

| Decision | V16 belief size | Boards checked | Actual recapture legal | Immediate static exchange loss of at least 300 cp |
|---|---:|---:|---:|---:|
| White 19.Qxe6+ | 101,241 | 2,048 | 1,419 (69.3%) | 1,492 (72.9%) |
| Black 8...Qxg5 | 18 | 18 | 1 (5.6%) | 1 (5.6%) |

White's original `hxg3` had zero static losses of 300 cp or more in the
same 2,048 boards. The broad belief already had enough evidence to reject
the queen capture using a tactical-loss comparison. Black's broader belief
retained the actual board. The Stockfish-based V16 replay assigned
`...Qxg5` 0.260 versus 0.059 for its next-highest move,
`...Bxf2+`. `...f6` avoided a 300 cp exchange loss in all 18 boards,
but had an initial V16 score of 0.014. Rejecting the played move on a
single adverse board would therefore make a larger tradeoff in the
Black case. These scores do not establish the result of playing an
alternative.

[Raw broad-belief audit](broad-belief.jsonl).

Run with the native Misty Rust directory on `PYTHONPATH` and
`FOW_STOCKFISH` pointing to the Stockfish binary.

```sh
export PYTHONPATH="$PWD:$fow_native_dir"
export FOW_STOCKFISH="$(command -v stockfish)"
out=docs/results/2026-12-09-v16-opening-loss-review
python3 -u "$out/broad_belief.py" > "$out/broad-belief.jsonl"
```
