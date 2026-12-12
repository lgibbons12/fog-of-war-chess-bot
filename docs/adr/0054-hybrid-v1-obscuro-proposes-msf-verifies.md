# 0054. hybrid_v1: Obscuro proposes, msf verifies (plus msf_cd_tm and the deep-vs-wide variants)

- **Status:** Proposed (in the Dec 8 cloud round-robin)
- **Date:** 2026-12-08
- **Decided by:** Claude Code (direction requested by AJ; design doc https://claude.ai/artifact/VYYVHP9FLaWY5XJ5Regz1r)
- **Code:** `bot/agents/hybrid_agent.py`, `bot/agents/misty_sf_agent.py`, registry in `bot/agents/__init__.py`

## Context

Round-robin (Dec 8, ~06:10 UTC, ~17-40 games each): msf_cd 71%, msf_clock 61%, msf_kcd_wide 60%,
msf_king 57%, msf_deep 56%, misty_sf 47%, msf_kcd 45%, obscuro 22%. Obscuro is best against the oracle
king attacker (0.944) but loses to the msf family in the middlegame (depth-1 leaves). Both families use
the same exact Misty belief.

## Decision

1. **hybrid_v1** (`HybridAgent`, subclass of `ObscuroAgent`): one Misty belief (Obscuro's engine
   `PEnumerator`, `p_max_size=200_000`, `FOW_BOTTOMK_EXPANSION=1`, misty_sf's plain repair when P
   empties, run on Obscuro's worker thread). Per move: visible king capture; msf conversion mode when
   every sampled board is a clear win (incl. the fog K+R rule); otherwise Obscuro's GT-CFR for 45% of
   the budget gives its committed move plus the top root-strategy moves (3 total); msf_cd scores all
   moves (35%); the proposals and msf's best are rescored at 1,500 nodes on 32 boards; play the best
   Obscuro proposal unless msf's move is better by `margin` (0.25; `hybrid_v1_m10` uses 0.10); final
   512-board king veto among candidates. Budget (remaining - 10)/35 + 1.6 s, cap 5 s; Obscuro skipped
   below 25 s; Obscuro failure -> plain msf. One Stockfish binary (`bot/engine_bin`) via `FOW_STOCKFISH`.
2. **msf_cd_tm**: msf_cd + time management. Base (remaining - 20)/max(15, 45 - 0.4 n) + increment;
   x0.3 when <= 2 legal moves; up to x2 when critical (|P| > 2000, our king attacked on a sampled board);
   keeps scoring to 3x (ceiling 12 s, at most a third of the spare clock) while the top two scores are
   within 0.03; extra time buys boards (up to 256) and nodes (x1 to x2.5).
3. **msf_cd_deepnodes / _2t**: deep vs wide at msf_cd_tm's time: 32 boards x 4,000 nodes (max 8,000),
   1 or 2 Stockfish threads (own engine when threads > 1).
4. **msf_kcd2**: msf_kcd + fog endings (no underpromotion; reaching K+R vs bare K scores 0.6).

## Evidence (verified by this session; small samples)

- hybrid_v1 vs msf_cd, 1 in-process pair: 1-1; 2.9 s/move mean, 4.7 s max, lowest clock 145 s; 49
  Obscuro picks, 9 conversion, 1 veto. Referee smoke games (Python 3.14, clean unzip) won; peak RSS of
  the bot process tree ~0.9 GB (hybrid_v1), ~0.4 GB (msf_cd_deepnodes_2t).
- msf_cd_tm vs msf_cd, 1 pair: 0-2; 4.1 s/move mean, 12.2 s max, lowest clock 81.7 s.
- Stockfish 19 on 2 pinned cores: 1 thread 0.74 ms/eval at 500 nodes, 4.19 at 4,000; 2 threads 0.96
  and 2.72. A second thread only pays at high node counts.

## Consequences

Round-robin decides. Ship hybrid_v1 only if it beats the best msf variant head to head and keeps an
oracle score near Obscuro's; otherwise ship the best msf variant.
