# Handoff (Dec 9, 2026, ~03:00 UTC / 10 PM ET Dec 8)

Deadlines: bot Thu Dec 11 11:59 pm, report Sun Dec 13 11:59 pm. Upload history: `docs/uploads.md`.

## Arena
- **v14 live** = `msf_om2c` (ADR 0065): v13 + the arena castling rule on belief boards. Uploaded by AJ Dec 9 ~02:00 UTC.
- v13 = `msf_om2` (ADR 0062): soft king veto, model king check on 2,000 boards, 64 model + 32 uniform Stockfish boards. 12-8 in 20 games.
- Arena reviews of v11/v12/v13: `docs/results/2026-12-09-arena-review/`.

## Where v13 loses (ADR 0066)
- True board dropped from the belief at the 1M cap in 4 of 8 losses (uniform trim keeps it with odds 1M/size).
- q7i5634v: castling bug, fixed in v14.
- lv6nmh6f: moves 2-4 played without Stockfish (engine not ready yet).
- Several losses decided by pieces lost to visible attackers well before the end.

## Linear opponent model
- Trial weights in the bot; interim refit on 2,687 games is +1-3 points (near ceiling).
- On v13's own games: true board in model top 96 = 0.80 / 0.47 / 0.21 / ~0.15 by |P| band (97-1k / 1k-10k / 10k-100k / 100k+); uniform 96 = 0.38 / 0.04 / 0.004 / 0. `docs/results/2026-12-09-linear-on-v13/`.
- Full retrain on all ~9,000 game-sides running on AJ's laptop (Dec 8 8:05 PM ET); swap in with an ADR addendum only if better.

## Next (in order, one change at a time)
1. **v15 candidate = v14 + model-ranked trim alone** (ADR 0066): splits 60/40, 80/20, 100/0 (`msf_om2t6`, `msf_om2t`, `msf_om2t10`). Survival per cap event measured; still to do: move quality on loss replays, sanity match vs v14, package check, then AJ decides the upload.
2. Stockfish startup fix (approved by AJ): block in the 15 s init until `readyok`, retry on the next move. Added only after the trim result.
3. On hold: soft hanging check for queen/rook moves; two-move king check (no gain); NN reranker (ADR 0064, no clear gain, parked).

## Branches
- `claude/project-thread-j2lbq5`: this line (ADRs 0061-0066, all msf_om* agents). Never push to main.
- `claude/nn-rerank-dec8`, `claude/nn-rerank-om4`: NN reranker (ADR 0064).
- Older history: `claude/project-thread-dxybhe` (v1-v12), `docs/HANDOFF-opp-model.md`.
