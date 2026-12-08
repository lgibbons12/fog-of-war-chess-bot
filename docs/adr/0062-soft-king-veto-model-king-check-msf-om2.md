# 0062. Make the king-safety veto soft, check king safety on the model's top boards too, and propose `msf_om2` as the next arena upload

- **Status:** Proposed (upload needs AJ's go)
- **Date:** 2026-12-08
- **Step:** Misty line / opponent model (ADRs 0058, 0061)
- **Decided by:** AJ (priorities: king check with the model, root cause before the final blunder, upload fast so the rating can climb), Claude Code (diagnosis, implementation, tests)
- **Source:** v12 arena review (`/mnt/project-files/v12-review/v12-arena-review.md`, true-board Stockfish curves `curves.json`); `docs/results/2026-12-08-msf-om2/`

## Context

- v11/v12 lose most games against 1600+ teams. Of 13 such losses, 7 were level or better until one blunder (true-board Stockfish, v12 review).
- Two deciding blunders moved a piece onto a square attacked by a **visible** pawn: 2nr57fh8 ply 72 Rb6-b2 (pawn on c3) and cnbwa9qa ply 76 Be4-f5 (pawn on g6).
- AJ: the king check (`wide_veto`) runs on 512 uniform boards and never uses the opponent model, while every loss ends with a hidden piece reaching our king.

## Diagnosis (verified, `replay/why2.py`)

`wide_veto` is a hard lexicographic filter: it counts, for every legal move, the uniform boards on which the move leaves our king capturable, and plays the best-scored move among those with the **lowest** count, whatever that move scores.

- 2nr57fh8 ply 72: the top-scored move a5-a6 (key 0.357) and every sound rook move had 30/512 risky boards; Rb2 had 14. Rb2 scored 0.019 (about 50th of the legal moves) and was played. Reproduced on 3 sampling seeds.
- cnbwa9qa ply 76: Bf5 had 0/512 against 10-22 for the top moves (Ne2 0.452, Bc2 0.419); Bf5 scored 0.123 and was played.

The hard veto trades material for small king-risk differences, which fits the review's finding that losses are usually decided by material lost before the final unseen check.

## Decision

1. **`veto_soft` (scale a):** when set, `wide_veto` scales each move's key by `1 - a x (risky boards / wide boards)` and plays the best scaled key, instead of filtering. a = 4 for the candidate.
2. **`om_king` (K):** the king checks (`wide_veto` and the book king check, ADR 0055) also run on the K boards the opponent model ranks highest (Rust `score_top_k`, deduplicated), on top of their uniform boards, so coverage only grows. K = 2000; the scan costs 0.03-0.08 s.
3. **Candidate `msf_om2`** = `msf_om1` (ADR 0061 weights: 64 model-top + 32 uniform Stockfish boards) + `veto_soft=4` + `om_king=2000`.

## Alternatives considered

- **Keep the hard veto, add model boards only:** on the turning moves `bc_ok2000`-style variants without the soft veto were not separable from v12 (not run separately; `om1` alone avoided 10/27 vs 7/27).
- **Margin-limited hard veto (only among moves within x of the best key):** similar effect, one more parameter; the scaled form is an expected-value argument (a risky board is roughly a lost game) with a risk-aversion factor.
- **Wait for the 60-game match before uploading:** AJ asked for a fast upload so the arena rating can climb; the match runs afterwards.

## Evidence

Replay test (verified, `replay/`): one belief replay per game side, every variant asked at the same positions with the same sampling seed; the chosen move is judged on the **true** board (king capturable; Stockfish 19, 200k nodes, enemy to move). Positions: **T** = 27 turning moves from 13 losses to 1600+ teams (our moves after which the true eval fell by 200+ cp from a position no worse than -400; top 4 per game), **K/H** = 46 final-blunder items from all 18 v11/v12 losses (16 king, 30 hanging queen/rook). "Better/worse" = true eval at least 50 cp above/below v12's (`bc`) choice.

| Variant | T: avoided the game move | T: better / worse than v12 | K: avoided | H: avoided | H: better / worse | mean s/decision (T) |
|---|---|---|---|---|---|---|
| v12 `msf_cd_bc` | 7/27 | - | 4/16 | 6/30 | - | 2.22 |
| soft veto only | 14/27 | 7 / 1 | 8/16 | 8/30 | 1 / 2 | 2.08 |
| soft + model king check | 13/27 | 7 / 1 | 9/16 | 6/30 | 0 / 4 | 2.19 |
| `msf_om1` | 10/27 | 6 / 4 | 3/16 | 4/30 | 2 / 3 | 1.92 |
| **`msf_om2`** | **16/27** | **11 / 3** | 4/16 | 8/30 | 4 / 4 | 2.14 |

- Most K items are already lost: every variant leaves the king capturable in 13-15 of 16 (the position had no safe move or the belief was wrong), so K mostly measures nothing.
- The true board was among the 96 scored boards in 10/27 T positions for every variant and in 16/30 H positions for model variants vs 11/30 uniform.
- Package check (verified): `scripts/package.sh msf_om2` + `scripts/check_package.sh` on the zip, won as White (28 plies) and Black (39 plies) vs baseline. Zip 82,148,488 bytes.
- Sanity match vs `msf_cd_bc` (verified, `sanity/`): **8-0** for `msf_om2` (4 as White, 4 as Black; seed 21, harness local referee, 2 workers on a 4-core cloud VM, `--lenient`), score 1.000 [0.676, 1.000]. All 8 ended "King capturable"; no errors. Clock: `msf_om2` mean 2.4 s/move, max 5.7 s, at most 171 s thinking in a 111-ply game (v12: max 4.8 s, 116 s). Meant as a crash/clock check; 8-0 is unlikely by chance at equal strength (p ~ 0.004), but 8 games is small.
- Zip sha256 `b95b6db2bf5812ec412b22f4781391732d6cb97e6d8e84f1191dcc6c9610e47a` (commit 135b8a0 tree; `zip.sha256`).
- **unverified:** strength. n = 27 turning positions; differences of 3-4 positions are within noise. False-block rate in normal play not measured beyond the sanity games. The 60-game match follows the upload.

## Consequences

- Upload `msf_om2` as v13 only with AJ's go; record it in `docs/uploads.md`.
- Follow-ups: 60-game match vs `msf_cd_bc`; tune a (2, 4, 8) and K; the 111-item quiz; board-mix experiment (ADR 0061 plan); swap in the larger refits when they finish.
