# Decision log

Every significant decision in order, with its ADR and the results folder that backs it. ADRs hold the reasoning.
This page is the map. Results folders are under `docs/results/`; bots are in `docs/bots/README.md`.

| Date | Decision | ADR | Evidence |
|---|---|---|---|
| Nov | Step-wise, spec-driven work; reuse referee rules; harness equals referee; zip layout | 0001–0005 | `docs/log.md` |
| Nov 15–22 | Safety agent, possibility tracker, particle tracker design and settings | 0006–0018 | `2026-11-17-step3-tracker-matrix`, `2026-11-22-step3-gate`, `2026-11-22-step3-timing`, `2026-11-27-step3-ablations` |
| Nov 29 | Ship `particle_ev100` as arena v1 | 0019 | `2026-11-22-step3-gate` |
| Nov 29 | After 0–30: keep v1 live, fit an opponent model; allow course runtime libraries | 0020, 0021 | `2026-11-29-arena-first-30` |
| Dec 5–6 | Hold out recent games; don't ship v2 feature model; add a move prior | 0022–0024, 0028 | `2026-12-05-opponent-fit`, `2026-12-05-v2-starter-gate`, `2026-12-05-arena-belief-check` |
| Dec 7 | Misty as a candidate, its coverage/depth and clock (PR 3) | 0025–0027 | PR 3 |
| Dec 7 | Rebuilds, SPRT early stop, replay quiz, deeper search, rejected 128 particles, learned rebuilds, danger scouts | 0029–0035 | `2026-12-07-rebuild-study`, `2026-12-07-replay-quiz`, `2026-12-07-deeper-search`, `2026-12-07-rebuild-prior` |
| Dec 7 | Hybrid line; ship `hybrid_all_diag` as v7 | 0036 | `2026-12-07-hybrid-design`, `2026-12-07-misty-fixes`, `2026-12-07-consolidation` |
| Dec 7 | Hidden-danger bug fixes; `deep_book` leads v8 candidates | 0037 | `2026-12-07-v8-vs-v7` |
| Dec 8 | Oracle attacker as the main local screen (Liam) | 0038 | `2026-12-08-local-testing`, `2026-12-07-v7-first-losses` |
| Dec 7 | Allow outside code (Misty, Stockfish binaries) | 0039 | – |
| Dec 7 | Pivot from tuning v7 to engine-backed bots | 0044 | `docs/results-dec7.md` |
| Dec 7 | Stockfish scoring on sampled boards (`sf_all`, `sf_top8`) | 0040 | `2026-12-07-stockfish-belief` |
| Dec 7 | Stockfish leaf values in v7's search | 0041 | `2026-12-07-stockfish-leaf` |
| Dec 8 | Upstream Misty as `obscuro` | 0042 | `2026-12-08-obscuro-vs-v7` |
| Dec 8 | v7 arena review and fixes for every candidate | 0043 | `2026-12-08-v7-review` |
| Dec 8 | Test by round-robin + oracle suite + quiz, not vs v7 | 0045 | `2026-12-08-round-robin-cloud`, `2026-12-08-oracle-suite`, `2026-12-08-v7-review` |
| Dec 8 | Upload `sf_all` (v9) | 0046 | `2026-12-08-v7-review/v9` |
| Dec 8 | `misty_sf` design, mate fix, `msf_*` ablation | 0050 | `2026-12-08-misty-sf`, `2026-12-08-round-robin-cloud` |
| Dec 8 | Upload `misty_sf` (v10) | 0047 | `2026-12-08-v7-review/v10` |
| Dec 8 | Drop the v7-belief bots (`v8_sf*`, `sf_*`, `deep_book`, sf-leaf) | 0048 | `2026-12-08-round-robin-cloud`, `2026-12-08-oracle-suite` |
| Dec 8 | Obscuro Rust port and two-core search (in progress) | 0049 | `2026-12-08-obscuro-vs-v7` |
| Dec 8 | Round-robin standings: build `msf_kcd`; drop v2/v3/v4, heavy, repair | 0053 | `2026-12-08-round-robin-cloud` |
