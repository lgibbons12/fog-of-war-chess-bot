# v8 candidates vs v7 (`hybrid_all_diag`), Dec 7–8 2026

Branch `v8-hdfix` (off `v8-candidates`), which also carries two hidden-danger fixes (ADR 0042).
Status: **partial**. Seed 1 runs were still going when this was written; see "Still running".

## Commands

Seed 0 (stopped early for `hd` variants, see below):

```sh
python -m harness.cli <A> hybrid_all_diag --pairs 50 --stop sprt --min-pairs 10 --seed 0 \
    --workers 2 --lenient --progress-every 2 --summary docs/results/2026-12-07-v8-vs-v7/raw \
    --save-replays replays/v8-vs-v7/<A>
```

Seed 1: same with `--pairs 40 --seed 1`.

`--lenient` (new in this branch) is arena-like error handling: a component failure switches that
component off and the game goes on; any other agent exception scores a loss. SPRT: H0 score 0.50,
H1 0.60, α = β = 0.05 (harness defaults).

## Machine

AJ's laptop, Windows 11, 10 cores / 12 threads, system Python 3.13.1, chess 1.11.2. Three matches at
2 workers each ran at the same time, **sharing the machine with another thread's Stockfish matches
(7 workers)**. Search is time-bounded, so both sides searched less than they would on the arena; the
`particles off ... time_guard` line seen once in the `hd_half` stderr is a symptom of that load.

## Results (verified: I ran them)

| A (vs v7 `hybrid_all_diag`) | Seed | Games | W/D/L | Score | 95% CI (Wilson) | Note |
|---|---|---:|---|---|---|---|
| `hybrid_all_deep_book` | 0 | 20 | 16/2/2 | **0.850** | [0.640, 0.948] | SPRT accepted H1 at 10 pairs (LLR 6.75) |
| `hybrid_all_deep_hd_half_book` | 0 | 24 | 14/4/6 | 0.667 | [0.467, 0.820] | stopped by hand at 12 pairs, no SPRT decision (LLR +2.31) |
| `hybrid_all_deep_hd_book` | 0 | 24 | 11/7/6 | 0.604 | [0.408, 0.772] | stopped by hand at 12 pairs, no SPRT decision (LLR +0.60) |

- `hd` runs were stopped to move them to Azure, which turned out to be blocked (all ACI core quota
  held by a leftover group from an earlier run whose driver died). Their 12 complete pairs are
  rebuilt from the saved replays by `score_replays.py` (raw rows in `seed0-partial/`).
- The `hd` games used the code **after** both hidden-danger fixes (commits d6d515f, de82843).
- Reading (unverified): `deep_book` is the strongest v8 candidate; the hidden-danger penalty does not
  add strength on top of it, and the full-strength penalty looks worse than half. The `hd` CIs still
  overlap `deep_book`'s, so this is not yet a significant difference.
- Caveat: v6 scored 0.787 locally and went 2-0-6 on the arena; local wins against our own previous
  version may not transfer.

## Still running

Seed 1, up to 40 pairs each with SPRT, same three candidates. At the time of writing: `deep_book`
3/0/1, `hd_half_book` 3/1/0, `hd_book` 1/1/0 (2–4 games each). Final numbers go in a follow-up commit.

## Files

- `raw/hybrid_all_deep_book.out`, `raw/hybrid_all_deep_book_vs_hybrid_all_diag_seed0.jsonl`: seed 0 report and rows.
- `seed0-partial/`: the two stopped `hd` runs (progress lines, rows rebuilt from replays, score).
- `score_replays.py`: scores a folder of harness replays (complete pairs only, Wilson CI).

Used by: ADR 0042 (numbered 0037 on v8-hdfix; renumbered because 0037 is taken on lgibbons/local-testing).
