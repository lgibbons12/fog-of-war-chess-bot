# Misty versus the mixed-bot

The repository's mixed-bot is `moe_bot`, the filtered-state mixture-of-experts program. I ran eight subprocess referee games with Misty as `misty_clock` and the mixed-bot using `--no-stockfish --seconds 0.2`, 20 seconds plus 0.25 seconds per move, seed pairs 0/50 through 3/53, and a 160-ply cap.

Misty scored 7/8 points, with 4 wins, 2 draws and 0 losses. Threefold repetition produced both draws. The sample is too small for a strength claim, and the reduced time control favors speed. Full referee records are in the JSON files and `summary.json`.

## Review finding

The recent weighted-belief change had a correctness issue. When two hidden move histories converged to one state identity, `_advance` replaced the first posterior mass with the second. That made the search underweight states with multiple supporting histories. The implementation now sums the probability masses. A regression test covers convergence, normalization and deduplication.

Other reviewed changes passed the targeted tests. One limitation remains in the new hidden-attacker material helper. It uses pseudo-legal replies and filters king exposure, which is appropriate for the referee's immediate king-capture test, but it is a tactical one-ply heuristic rather than a complete exchange evaluator.

Validation: 40 targeted tests passed. The mixed-bot is imported from the repository and does not enter the submission registry, so the comparison uses the subprocess referee instead of the in-process harness.
