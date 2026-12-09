# 0066. Trim the belief at the 1M cap by opponent-model rank (with a random slice), not uniformly

- **Status:** Proposed (testing; v15 candidate = v14 + this change alone)
- **Date:** 2026-12-09
- **Step:** 4 (ADR 0058)
- **Decided by:** AJ (idea, 80/20 split, test plan: trim alone first), Claude Code (analysis, code, tests)
- **Source:** `docs/results/2026-12-09-linear-on-v13/`, `docs/results/2026-12-09-model-trim/`, `docs/results/2026-12-09-arena-review/`

## Context

**Where v13 loses.** v13 (`msf_om2`) went 12-8 in its first 20 arena games. Replaying all 20 with the
true board known (`docs/results/2026-12-09-linear-on-v13/`):

- The true board dropped out of Misty's exact belief P in **4 of the 8 losses** (r65rwdjw and ahj33tsz
  vs Strongly Invisible, qvrrk3t0, lv6nmh6f), and in none of the wins. We are 0-4 vs Strongly Invisible.
- Each drop happened when |P| passed the 1M cap (`p_max_size`, ADR 0057). Rust's `downsample` keeps a
  uniform random 1M, so the true board survives with probability 1M / pre-trim size, about 10-30% at the
  3.5M-10M sizes we saw. Once it is gone, P later empties and `_repair` rebuilds approximate boards:
  the bot then plays on a belief that can't contain the real position.
- The other losses: q7i5634v (castling bug, fixed in v14, ADR 0065); lv6nmh6f also played moves 2-4
  without Stockfish (startup gap); several losses were decided by pieces lost to visible attackers.

**How good the linear model is on v13's own games** (trial weights; share of positions where the
true board is in the model's top K, by |P|): 97-1k: top64 0.72, top1000 0.98; 1k-10k: 0.41 / 0.85;
10k-100k: 0.19 / 0.47; 100k+: ~0.12 / ~0.30. A uniform 96 gets 0.38 / 0.04 / 0.004 / ~0. So the model
is far better than random at every size, but weakest exactly when the list is huge.

## Decision

When |P| passes the cap, score every board with the linear model (Rust `score_top_k`, full scan) and
keep `trim_model x cap` boards with the highest scores, plus `(1 - trim_model) x cap` drawn uniformly
from the rest. Rebuild P (`fow_rust.PEnumState`) from the kept boards. Falls back to the uniform trim
on any error. Parameter `trim_model` on `MistySfAgent`; registry `msf_om2t6` (60/40), `msf_om2t`
(80/20), `msf_om2t10` (100/0), each = v14 + this change only.

**Why not a pure-model trim (AJ):** the model's ranking is weakest when the belief is huge. If it ever
scores the true board low, a 100/0 cut throws it away every time, not just sometimes. A random slice
caps that risk. AJ approved 80/20 and asked for 60/40, 80/20 and 100/0 to be measured side by side.

## Alternatives considered

- **Raise the cap:** observe time already reaches ~14-18 s on 10M lists; memory is 4 GiB per bot.
- **Hedge boards after the cap** (ADR 0056 `hedge`): not adopted then; doesn't target the dropped board.
- **Uniform trim (v14):** the baseline below.

## Evidence (in progress)

**True-board survival per cap event, all splits from one run** (verified; `surv.py`, tracker only, no
Stockfish). Game-sides: our 20 v13 games, then both sides of ~118 public arena games (256 total).
Following the 80/20 path, at each cap event we record whether the true board is in P and its rank among
the model's top 1M. Expected survival for split s: 1 if rank < s x cap, else (cap - s x cap) / (size - s x cap);
uniform: cap / size. Caveat: later events depend on the 80/20 path.

Interim (game-sides finished 63, errors 0; cap events 90 in 23 game-sides; true board in P before the trim: 89/90):

```
  pre-trim |P|    n  uniform   60/40   80/20   100/0  rank<=1M
         1M-2M   33    0.720   0.981   0.977   0.970  32/33
         2M-5M   30    0.358   0.890   0.908   0.933  28/30
           5M+   26    0.122   0.597   0.699   0.692  18/26
           all   89    0.423   0.838   0.873   0.876  78/89
s0 mean P(survive every cap in the game) = 0.149
s60 mean P(survive every cap in the game) = 0.662
s80 mean P(survive every cap in the game) = 0.701
s100 mean P(survive every cap in the game) = 0.696
```

At this point 100/0 and 80/20 keep the true board about equally often on average (0.89), both twice uniform (0.43); 60/40 is a little lower (0.85). But 100/0 loses it for certain on the events where the model ranks it outside the top 1M (9 of 85 so far), which 80/20 still survives sometimes. Per-event rows: `surv-interim.jsonl`.

**Our 4 lost games, replayed with the trim** (verified, `replay80/`; ahj and r65 at 70/30, the other
two at 80/20): the true board stays in P at every checked ply in r65rwdjw, ahj33tsz and qvrrk3t0, where
v13 lost it at plies 19-21, 21 and 51. In lv6nmh6f both lose it at ply 45: that cap event has a 9.3M list
and the model ranks the true board outside its top 1M, so the cut drops it (it is the cap, not the
tracker). Uniform would have kept it with 11% odds, 80/20 with 2%, 100/0 never: AJ's risk case.

**Cost:** each model trim takes 1.7-5 s (scan + rebuild); total observe time per game rose from 24-38 s
to 30-46 s in the replays. Clock is 180 s + 2 s; acceptable but not free.

**Still to measure:** move quality on the loss replays per split (turning moves avoided, judged on the
true board), a sanity match vs v14, package check.

## Consequences

- If adopted, v15 = v14 + the trim alone. The Stockfish-startup fix (block in the 15 s init until the
  engine answers `readyok`, retry on the next move; lv6nmh6f moves 2-4) is approved but will be added
  only after the trim result is in. The soft hanging check for queen/rook moves is on hold.
- The trim trusts the model most where it is weakest; the random slice is the hedge.
