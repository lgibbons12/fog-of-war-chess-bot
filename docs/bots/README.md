# Bot registry

One record per bot we built, uploaded or seriously tested. Each record gives what the bot is, what changed from
its parent, where its code is, every test result, and its status. Update this file whenever a bot is added,
tested, uploaded or dropped, and link the ADR.

**Arena records** are from the arena API (all NeuMan games, fetched Dec 8 05:50 UTC;
`docs/results/2026-12-08-v7-review/arena-record-by-version.json`). Arena versions 2, 4, 5 and 8 have no rated games
(assumed: replaced or failed validation before play). **Round-robin Elo** is Bradley-Terry with mean 0 over the
roster that bot played in, so numbers from different rosters don't compare directly
(`docs/results/2026-12-08-round-robin-cloud/`). **Oracle** is the score against `oracle_attacker`
(`docs/results/2026-12-08-oracle-suite/`, ADR 0038). **Quiz** is the v7-loss replay quiz, earlier blunders fixed of 33
(`docs/results/2026-12-08-v7-review/`).

## Summary

| Bot (registry name) | Arena | Status | Main ADRs |
|---|---|---|---|
| `particle_ev100` | v1: 178-10-636 | Retired | 0014–0019 |
| `misty` (JJ's port, PR 3) | v3: 13-2-43 | Retired | 0025–0027 |
| `particle_ev100_prior10_diag` (β 10) | v4/v5: no rated games | Retired | 0024, 0028, 0033 |
| `hybrid_rerank_refill_diag` | v6: 2-0-6 | Retired | 0036 |
| `hybrid_all_diag` (v7) | v7: 9-0-15 | Retired, yardstick | 0036, 0043 |
| `hybrid_all_deep` | – | Dropped | 0032, 0038 |
| `hybrid_all_deep_book` (deep_book) | – | Dropped | 0037, 0048 |
| `hybrid_all_deep_hd_book`, `_hd_half_book` | – | Dropped | 0037 |
| `sf_all` | v9: 3-0-3 | Dropped | 0040, 0046, 0048 |
| `sf_top8` | – | Dropped | 0040, 0048 |
| `v8_sf`, `v8_sf_book` (old and final `2` builds) | – | Dropped | 0048 |
| `hybrid_all_sf` (sf-leaf) | – | Dropped | 0041, 0048 |
| `obscuro` | – | Dropped from the active round-robin pool at 22% (Rust port in progress) | 0042, 0049 |
| `misty_sf` | v10: 8-1-1 | **Live** | 0047, 0050 |
| `misty_sf_v2`, `_v3`, `_v4`, `_v4_wide`, `_v4_king` | – | Dropped as lines | 0050, 0053 |
| `msf_mate`, `msf_clock`, `msf_king`, `msf_deep`, `msf_heavy`, `msf_repair`, `msf_all` | – | Ablation; clock/king/deep/mate kept | 0050, 0053 |
| `msf_cd` (clock + deep, no king rule) | – | **Leads the round-robin, 65%** (01:20 ET) | 0050, 0053 |
| `msf_kcd`, `msf_kcd2`, `msf_kcd_wide`, `msf_kcd_clock2` | – | Tested: king-first hurts in combination (33–57%) | 0053 |

## Latest round-robin standings (Dec 8, 01:20 ET)

Active pool, from `docs/results/2026-12-08-roundrobin/` (724 raw games, ADR 0053):
`msf_cd` 65% (23-1-12), `msf_clock` 58%, `msf_kcd_wide` 57%, `msf_king` 55%, `msf_deep` 52%,
`msf_kcd` 47%, `misty_sf` 43%, `msf_kcd2` 43%, `msf_kcd_clock2` 33%.

- **`msf_cd` (clock + deep, no king rule) leads at 65%**, not yet separated from the next two (36–45 games each).
- **King-first helps alone but seems to hurt in combination:** `msf_king` led the 00:35 ablation (+206 Elo), but
  every king+clock+deep build scores below `msf_cd`.
- **`obscuro` was dropped from the active pool at 22%** (0.314 over 102 games vs `misty_sf`/`msf_*`; one time
  forfeit; out of memory in the Azure oracle suite at 10.4 million boards).

## Records

### `particle_ev100` (arena v1)
- **What:** Step 3 particle tracker (64 particles, uniform opponent model) + safety agent; picks max `material − 100 × p_loss`.
- **Code:** `main` (registry `particle_ev100`), zip from `scripts/package.sh`.
- **Tests:** 0.617 vs Step 1–2 bot, 0.762 vs baseline (1,200 games each). Arena: 0-30 start (ADR 0020), 178-10-636 lifetime.
- **Status:** retired Dec 7. Its belief missed the attacker in about half of its arena losses.

### `misty` (arena v3)
- **What:** JJ's Python port of upstream Misty (PR 3, commit c592600) without Misty's Rust belief or Stockfish leaves: material-only leaves, 256-board cap.
- **Code:** `pr-3-misty`; registry `misty`.
- **Tests:** arena 13-2-43. 34 of 39 early losses came after its board list emptied (ADR 0036).
- **Status:** retired; the base of the hybrid line.

### `particle_ev100_prior10_diag` (β 10, arena v4/v5)
- **What:** `particle_ev100` with the arena-fitted move prior (β = 10, ADRs 0024, 0028).
- **Tests:** 0.528 vs Misty (600 games). No rated arena games.
- **Status:** retired; supplies the particles that refill the hybrids.

### `hybrid_rerank_refill_diag` (arena v6)
- **What:** Misty + top-3 rerank by particle risk + refill from β 10's particles (ADR 0036).
- **Code:** `hybrid-refill-dec7`.
- **Tests:** 0.787 [0.726, 0.839] vs β 10 (200 games). Arena 2-0-6. Oracle 0.300 (seed 0, ADR 0038).
- **Status:** retired.

### `hybrid_all_diag` (v7)
- **What:** v6 + heavy-capture guard, lowest-risk pick, calm king, clock spending, random ties, caution after rebuilds, learned rebuild table, clock-aware top-up (ADRs 0029, 0034, 0036).
- **Code:** `hybrid-refill-dec7` at 8f4fa91 (zip sha256 starts 2b8ab64a).
- **Tests:** 0.711 [0.552, 0.830] vs v6 (SPRT, 38 games). Arena 9-0-15, losing all 9 games vs teams ≥ 1487, 91% of material lost to unseen pieces (ADR 0043). Oracle 0.338 locally (Liam) / 0.431 on Azure. Quiz 10/33 (control).
- **Status:** retired; local yardstick for later bots.

### `hybrid_all_deep`
- **What:** v7 with two-core alpha-beta search over guessed boards instead of PCFR+ (ADR 0032).
- **Tests:** vs oracle 0.513 [0.424, 0.600], paired +0.175 over v7 (ADR 0038).
- **Status:** dropped; superseded by deep_book, then by engine-backed bots.

### `hybrid_all_deep_book` (deep_book, best v8)
- **What:** `hybrid_all_deep` + opening book (`bot/opening_book.py`).
- **Code:** `v8-hdfix` 14925f1; zip `dist/v8-hybrid_all_deep_book.zip` (built, not uploaded).
- **Tests:** 0.850 [0.640, 0.948] vs v7 (20 games, SPRT). Oracle 0.583 (36). Quiz 16/33 with the fewest moves made worse (6). Pooled round-robin −462 (1-2-10).
- **Status:** dropped (ADR 0048): material-only scoring; lost head to head to every engine-backed bot.

### `hybrid_all_deep_hd_book`, `hybrid_all_deep_hd_half_book`
- **What:** deep_book + hidden-danger penalty at full / half strength (after the ADR 0037 bug fixes).
- **Tests:** 0.604 [0.408, 0.772] and 0.667 [0.467, 0.820] vs v7 (24 games each).
- **Status:** dropped (ADR 0037): below deep_book.

### `sf_all` (arena v9)
- **What:** v7's belief and candidates, then Stockfish 19 (300 nodes) scores every filtered move on up to 16 sampled boards; 0.7 × mean + 0.3 × worst (ADR 0040).
- **Code:** `stockfish-belief-dec7` (built on v7 at 6be615c, before the arena v7 top-up).
- **Tests:** vs v7 0.950 (40, SPRT), 0.889 (27), 0.880 [0.802, 0.930] (100). Oracle 0.575 (40). Quiz 17/33; walks its king into check in lost endgames because "king capturable" and "lost" both score 0. Pooled round-robin −563 (1-1-13). Arena 3-0-3: three losses to unseen checks, ~150 s of clock unused per game.
- **Status:** dropped (ADRs 0046, 0048).

### `sf_top8`
- **What:** `sf_all` but Stockfish scores only Misty's top 8 at 500 nodes.
- **Tests:** vs v7 0.800 (40, SPRT), 0.849 (43), 0.845 [0.761, 0.903] (100). Oracle 0.613 (40). Pooled round-robin −286 (10-0-11).
- **Status:** dropped (ADR 0048).

### `v8_sf`, `v8_sf_book`
- **What:** `sf_all` rebuilt on the arena v7 (8f4fa91) with the arena fixes: spend the clock (32 boards), hidden-checker penalties, worst-case weight 0.5 for queen/rook moves, hidden-check override (play the best king-safe move unless 0.25 worse); `_book` adds the opening book. First builds 27e9548; final `v8_sf2` / `v8_sf_book2` 1d654c2 (exact branch-and-bound over penalties, lower spend caps).
- **Code:** `stockfish-belief-dec7`; zips `round-robin-dec8/v8_sf*.zip`.
- **Tests:** round-robin first builds −158 (10-1-16) and −197 (8-0-18) pooled; final builds −247 [−394, −132] (5-3-26) and −299 [−467, −186] (3-3-27) at 05:35 UTC, last of 11.
- **Status:** dropped (ADR 0048).

### `hybrid_all_sf` (sf-leaf)
- **What:** v7's search with Stockfish leaf values within the search instead of material (ADR 0041).
- **Code:** `sf-leaf-dec7` 093919e.
- **Tests:** vs v7 0.77 (15 games; one 18.9 s move, one engine drop). Oracle 0.700 (40). Quiz 14/33. Round-robin (`sf_leaf`) −139 pooled (16-1-29).
- **Status:** dropped (ADR 0048).

### `obscuro`
- **What:** upstream Misty v1.6 (open-source Obscuro rebuild): exact Rust belief, 2-KLUSS + one-sided GT-CFR, Stockfish 19 leaves, arena time settings; capped Python guards, clock tiers, known-position Stockfish override (ADR 0042).
- **Code:** `obscuro-dec7` ad46c7c (fb3edcf fixed a bug where the pushed 1cde32c always played its last legal move).
- **Tests:** vs v7 37/38 = 0.974 (harness), 6/6 referee games on 2 CPUs (max move 10.4 s). Oracle 0.944 (36), best of all. Round-robin −31 (05:35), −76 (05:45, current roster). v7 quiz: never finished; the process reached 8.2 GiB and was killed twice (exit 137), so check peak memory against the arena's 4 GiB before upload.
- **Status:** candidate. The Rust port and two-core search are in progress (ADR 0049).

### `misty_sf` (arena v10)
- **What:** Misty's exact Rust belief (no particles), every legal move scored by Stockfish on up to 32 sampled boards (0.7 mean + 0.3 worst), opening book, full Stockfish search when the board is known; belief repair when P empties; skip boards Stockfish refuses (ADR 0050).
- **Code:** `misty-sf-dec8` (eccf74e, fixes 68b1899); zip `round-robin-dec8/misty_sf.zip`.
- **Tests:** round-robin +4 (05:35), −47 (05:45 current roster), +143 pooled (41-3-28). Arena v10 8-1-1. First 6 games 5-1-0 vs 1215–1227 teams, with a won ending drawn by repetition (`docs/results/2026-12-08-v7-review/v10/`).
- **Status:** **live** (ADR 0047).

### `misty_sf_v2`, `misty_sf_v3`, `misty_sf_v4`, `misty_sf_v4_wide`, `misty_sf_v4_king`
- **What:** v2 = spend the clock (96 boards, 500 nodes), king safety first, worst-case 0.5 for Q/R. v3 = v2 + jittered belief repair + max_nodes 4000. v4 line = raw-score tie-break, repetition penalty, `worst_frac` (wide and king variants) (d614b66, ecb63de, 652dcab).
- **Tests (pooled round-robin):** v2 +208 (27-0-9), v3 +83 (21-2-13), v4 +136 (14-0-7), v4_wide +136 (18-1-9), v4_king +138 (12-1-6).
- **Status:** dropped as lines; their parts are tested one at a time by the `msf_*` ablation (ADR 0053).

### `msf_*` ablation (`msf_mate`, `msf_clock`, `msf_king`, `msf_deep`, `msf_heavy`, `msf_repair`, `msf_all`)
- **What:** `misty_sf` + the mate fix (raw-score / mate-distance tie-break, no repetition when ahead, 50-move guard, deep full-search candidates when every board is a clear win), each adding one change: clock (96 × 500, 90% budget, worst = mean of worst 1/32), king-first, deep (max_nodes 4000), heavy (Q/R worst 0.5), repair (jittered, ~400 boards), all (fa59530).
- **Tests (round-robin, current roster 05:45 UTC):** clock +126 (33-1-14), king +80 (24-0-15), all +54 (29-1-21), deep +46 (25-0-18), mate −24 (20-0-23), repair −69 (17-0-27), heavy −91 (16-0-30). Mate fix: won 3 of 4 bare-king endings that `misty_sf` drew 6 of 6. Oracle: queued on Azure.
- **Status:** keep clock, king-first, deep and mate; drop heavy and repair (ADRs 0050, 0053).

### `msf_kcd`
- **What:** planned: mate fix + clock + king-first + deep evals.
- **Status:** to build and test (ADR 0053).
