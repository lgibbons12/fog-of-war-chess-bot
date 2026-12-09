# 0063. Score castling under the arena rule, go back to the hard king veto but never force a move into a visible attacker, and propose `msf_om4` as v14

- **Status:** Proposed
- **Date:** 2026-12-08
- **Step:** Misty line / opponent model (ADRs 0058, 0061, 0062)
- **Decided by:** Claude Code, under AJ's standing instruction (away, full permissions) to keep testing on replays and fix what v13's games show
- **Source:** v13 arena games (`docs/results/2026-12-08-arena-v13/games.txt`), the 111-item strong-team quiz, the replay sets of ADR 0062; `docs/results/2026-12-08-msf-om4/`

## Context

- v13 (`msf_om2`, ADR 0062) started 5-1. Its loss, q7i5634v vs TA Baseline S (22 plies, Black), was castling e8g8 into a hidden bishop that had just gone d3-c4.
- The strong-team quiz (63-66 king items) showed the soft veto letting more king captures through than v12's hard veto: 34-36 vs 27-29.

## Diagnosis (verified, `replay/why4.py`, `why5.py`)

1. **Castling bug (all msf agents, v10-v13).** Belief boards were plain `chess.Board`. python-chess refuses castling through or into an attacked square even as a pseudo-legal move, so `_value` and `_risk` skipped castling ("this board disagrees with our move") on exactly the boards where it loses. In q7i5634v, 40% of the 185 belief boards held the bishop on c4, yet castling was scored only on the other 60% (key 0.701, top move). v12 and v13 both castle there. The arena referee (`referee.FowBoard`) allows castling through or into check, and the king is then capturable.
2. **Soft veto too soft.** Scaling keys by `1 - 4 x risk share` keeps most of a move's score when only a few boards are risky, and on the king quiz that let more king captures through.

## Decision

1. **`FowRulesBoard`** (`bot/agents/misty_sf_agent.py`): a `chess.Board` subclass with the referee's castling generation (rights, rook, empty squares; no attack test). Every belief board the msf agents build is one, so a castle into an attacked square is now scored as a king capture.
2. **`veto_visible`:** keep the hard `wide_veto` (fewest king-capturable boards, then score), but drop from its candidates any move that puts a piece (not the king) on a square a *visible* enemy piece attacks, where it is undefended or the cheapest visible attacker is worth less. If every move would be dropped, nothing is dropped. This removes the Rb2 / Bf5 failure (ADR 0062) without softening the king check.
3. **`msf_om4`** = `msf_om1` (model picks 64 of 96 Stockfish boards, 1,182-game refit) + `om_king=2000` + `veto_visible=True` (+ the castling rule, which every msf agent now has). `veto_soft` is off. The name `msf_om3` belongs to the neural-reranker branch (ADR 0064).

## Alternatives considered

- **Stricter soft veto (scale 16):** same king-capture count as scale 4 on the quiz (34/64, pre-castling-fix run).
- **Hard veto limited to moves within 0.10 / 0.20 of the best key:** 32 and 31 of 64 king captures, worse than the hard veto with model king boards (29).
- **Keep v13:** king captures 36 vs 29-30.

## Evidence

Replay test with the castling fix in all variants (verified, `replay/`): one belief replay per game side, all variants asked at the same positions with the same sampling seed, each choice judged on the true board (king capturable; Stockfish 19 at 200k nodes). K = king items (63 from the strong-team quiz + our own), T = turning moves from our losses to 1600+ teams (the true eval fell 200+ cp).

| Variant | K: king captured (of 68) | T: avoided the game move (of 18) | T: better / worse than v12 |
|---|---|---|---|
| v12 `msf_cd_bc` (+castling fix) | 31 | 7 | - |
| v13 `msf_om2` (+castling fix) | 38 | 10 | 5 / 1 |
| **`msf_om4`** | **32** | **10** | **4 / 0** |

91 of 93 positions graded (the run was cut by a container restart); raw rows in `replay/results.jsonl`.

- q7i5634v ply 21 (verified): with the castling fix, v12, v13 and `msf_om4` all play Nd7 or b5 instead of castling, on 3 of 3 seeds.
- 2nr57fh8 ply 72 and cnbwa9qa ply 76 (verified): `msf_om4` plays a6 and Bb1/Bd5, not Rb2/Bf5.
- Package check (verified): `scripts/package.sh msf_om4` + `scripts/check_package.sh`, won both colours vs baseline.
- Sanity match vs `msf_om2` (verified, `sanity/`): `msf_om4` **5-3** (3-1 as White, 2-2 as Black; seed 31, 2 workers, 4-core VM), no errors, mean 2.3 s/move, max 6.1 s. Both sides run the castling fix there, so this checks crashes and clock more than strength.
- Zip: sha256 `0c44849340be3ea0922d9beb11b757549726df1ab7c9dd311d5de9f423670d2b` (`zip.sha256`), built with the **1,182-game trial weights** that the replay tests used; the 2,687-game interim refit (ADR 0061 addendum) is on the branch but not in this zip.
- Match v13 `msf_om2` vs v12 `msf_cd_bc` (verified, `match60/`): **36/58 = 0.621 [0.492, 0.734]** (one pair per seed, seeds 100-128, harness local referee, 2 games at a time on a 4-core VM; max think 7.3 s). Seeds 100-122 as shipped; seeds 123-128 with the castling fix on both sides. The last pair was cut by a container restart.
- v13 arena so far (verified, `docs/results/2026-12-08-arena-v13/`): 7-1 (TA Baseline S 3-1, Nightjar 2-0, smusebots 2-0); the loss is the castling game.
- **unverified:** arena strength; small samples throughout.

## Consequences

- Upload `msf_om4` as v14 once the sanity match shows no crash or clock problem.
- The neural reranker (ADR 0064, branch `claude/nn-rerank-dec8`) should be rebased on these settings before it is matched or uploaded.

## Addendum (Dec 9, ~00:45 UTC): `msf_om4` loses to v13 in play; recommend v14 = v13 + castling fix only

- **Match `msf_om4` vs `msf_om2`, both with the castling fix** (verified, `docs/results/2026-12-08-msf-om4/match-vs-om2/`): **13.5/36 = 0.375 [0.236, 0.538]** (one pair per seed, seeds 200-217, harness local referee, 2 games at a time on a 4-core VM; cut at 36 games by a container restart). The hard veto with `veto_visible` scores fewer king captures on the replay items (29-32 vs 36-38) but plays worse games: its false blocks in normal play cost more than the king captures it saves.
- **Two-move king check** (`king2`, ADR 0065 draft, code on this branch, off by default): on the full replay set (verified, `replay-king2/`), king captures v13+fix 48/80, v13+fix+king2 49/80, `msf_om4`+king2 (`msf_om6`) 43/80; turning moves 14 / 14 / 13 of 27. It fixes qvrrk3t0 ply 51 (Bh4 instead of Rg8) but not ahj33tsz ply 103. Not adopted.
- **Net reranker** (`msf_om5`, ADR 0064): 12 vs 11 of 27 turning moves vs `msf_om4`, 4 better / 3 worse. Not adopted.
- **Recommendation:** v14 = `msf_om2` with the castling fix and nothing else (same trial weights as v13). Zip `dist/msf_om2c.zip`, sha256 `925f15868a29d90d628387987a0b22e880bee29599d2e4703f8bb73292782ed2`, package check passed. `msf_om4` is not proposed for upload.
