# Step 4 Part F gate: starter v2 weights (`particle_ev100_features`)

The gameplay gate for v2 with the **starter** weights from `docs/results/2026-12-05-opponent-fit/`. v2 is `particle_ev100` (v1) with the `features` opponent model in place of `uniform`; nothing else differs.

**Machine:** Windows 11 dev laptop (Dell XPS, 22 logical cores), 20 workers, Python 3.11. The replay download ran at the same time, a light load.

**Command** (repo root): `bash docs/results/2026-12-05-v2-starter-gate/run.sh`, which writes the `cli_*` and `stderr_*` files and `summaries/`. The stderr files are gzipped after the run (`stderr_*.txt.gz`); they hold only depletion lines, and `zgrep -c "particles off"` gives 0 for every run. The exploratory λ runs use `LAMBDA=1 bash .../run.sh`. Paired comparisons:

```sh
S=docs/results/2026-12-05-v2-starter-gate/summaries
python -m harness.paired_compare $S/particle_ev100_vs_hunter_seed{0,1,2}.jsonl --vs $S/particle_ev100_features_vs_hunter_seed{0,1,2}.jsonl
```

All rows are 200 pairs × seeds 0–2 = 1,200 games (verified).

## Gate items (spec § Part F)

| Item | Result | Pass? |
|---|---|---|
| 1. Offline: held-out nll beats `uniform` | −0.479 [−0.501, −0.458] (opponent-fit results) | **yes** |
| 2. v2 vs v1 head to head: pooled lower bound > 0.5 | **0.504 [0.475, 0.532]**, W/D/L 539/131/530 | **no** |
| 3a. vs `hunter`: v2 better than v1 | v1 0.467 [0.439, 0.495], v2 0.483 [0.455, 0.511]; paired Δ **+0.016 [−0.005, +0.038]** | **no** (not significant) |
| 3b. vs `particle_ev100_capture`: v2 better than v1 | v1 0.517 [0.489, 0.545], v2 0.509 [0.480, 0.537]; paired Δ **−0.008 [−0.030, +0.014]** | **no** |
| 4. No `time_guard` or `error` decisions; time within 1.5× v1's max | 0 `particles off` lines in all runs; v2 max think 0.81 s, mean 73–83 ms/move | yes (Linux suite pending) |

**Verdict: the starter v2 fails the gate** (items 2 and 3).

## Findings

- **A much better opponent model didn't turn into wins locally** (verified). The features model predicts real arena moves far better than uniform, but v2 ties v1 head to head and gains nothing significant against either harder opponent.
- **v1 loses to `hunter`** (0.467 [0.439, 0.495]; verified). Hunter thinks for about 2 ms a move: it never makes a known loss, and otherwise plays the move the fitted arena model rates highest on its own guessed board. A bot this simple beating our particle agent suggests the weakness is at least partly in how our bot picks its own moves (material first, then risk), not only in its beliefs (unverified hypothesis).
- **These local opponents aren't arena opponents.** The arena-relevant check is the belief rerun over our 702 arena games, comparing v1 and v2 (pending).

## Exploratory: larger risk penalty

`particle_ev{300,1000}_features` against the same opponents and seeds, paired against v1 (verified; 1,200 games per row; files `paired_ev*_vs_*.txt`):

| Variant | Score vs hunter | Δ vs v1 (hunter) | Score vs capture agent | Δ vs v1 (capture) |
|---|---|---|---|---|
| λ = 100 (v2) | 0.483 | +0.016 [−0.005, +0.038] | 0.509 | −0.008 [−0.030, +0.014] |
| λ = 300 | 0.492 | **+0.026 [+0.004, +0.049]** | 0.507 | −0.010 [−0.033, +0.013] |
| λ = 1000 | 0.496 | **+0.029 [+0.006, +0.054]** | 0.495 | −0.022 [−0.046, +0.002] |

- **More risk-averse play helps a little against the aggressive hunter and costs a little against the material-greedy capture agent** (verified). Neither variant beats v1 against both opponents, and no variant scores above 0.5 against the hunter.
- With four exploratory comparisons, the two hunter gains are marginal (assumed: no multiple-comparison correction applied).
- No `particles off` lines in any run.
