# 0066. Trim the belief at the 1M cap by opponent-model rank (with a random slice), not uniformly

- **Status:** Accepted: uploaded as arena v15 (`msf_om2t`, 80/20) by AJ, Dec 9 ~03:50 UTC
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

## Final split results (Dec 9, ~02:55 UTC) and choice: 80/20

**Survival, all 256 game-sides** (verified, `surv-final.jsonl`, `surv-report.txt`): 364 cap events in
83 game-sides; the true board was already gone before 12 of them (earlier events on the 80/20 path).
On the other 352:

```
  pre-trim |P|    n  uniform   60/40   80/20   100/0  rank<=1M
         1M-2M  109    0.732   0.994   0.993   0.991  108/109
         2M-5M  108    0.347   0.908   0.907   0.935  101/108
           5M+  135    0.129   0.676   0.719   0.741  100/135
           all  352    0.382   0.846   0.861   0.878  309/352
P(true board survives every cap in the game): uniform 0.213, 60/40 0.709, 80/20 0.728, 100/0 0.747
true board's rank among the model's top 1M: median 37k, p75 208k, p90 463k; outside the top 1M: 43 of 352
```

**Move quality** (verified, `movequality/`): each build replays our 5 loss games that hit the cap
(ahj33tsz, qvrrk3t0, r65rwdjw, lv6nmh6f, 337r13t5) on its own belief path, and at each of our 159 moves
from the first cap on its choice is judged on the true board (Stockfish 100k nodes):

```
build        king captures  true board in P  mean true eval  vs v13's game move (±200cp) better/worse
v14 uniform        4           105/159           -640              11 / 3
60/40              5           156/159           -651               5 / 4
80/20              5           159/159           -648              10 / 4
100/0              5           155/159           -640              11 / 3
```

Keeping the true board did not change move quality measurably on these games: most of these
positions were already lost (mean eval -640), and the true board is one of up to 1M boards, so it
moves the 96-board Stockfish sample only a little. The gain shows up as fewer emptied beliefs and
`_repair` rebuilds, not yet as better moves on this small set. Arena data is the real test.

**Time:** move time unchanged (mean 2.8 s, max 7-9 s). Observe spikes on cap plies: max 28 s for v14
vs 42-46 s for the trim builds, measured with 8 processes on 4 cores (about 2x slowdown); the trim
itself adds 2-5 s per cap event, a few times per game at most.

**Choice: 80/20 (`msf_om2t`).** 100/0 is ~2 points higher on average, but it loses the true board for
certain whenever the model ranks it outside the top 1M (43 of 352 events), which is AJ's reason for
the random slice. 60/40 is lower on big lists. AJ asked to ship the trim alone tonight to get arena data.

**Zip:** `msf_om2t.zip`, sha256 `cd6de427243eeae5a8678716275e87371361710b4c28c4d6698fef979be21738`,
82,151,168 bytes, `scripts/package.sh msf_om2t` from this commit's code. **Correction (Dec 9 ~07:10 UTC):** this zip carries the INTERIM weights (2,687 games, commit 7e16253, `bot/data/opp_model.json` sha256 51987837...), not v14's trial weights (1,182 games, 499d86f5...): the laptop's interim commit was merged into this branch before packaging. So v15 = v14 + trim + interim weights, two changes, not one. The interim refit was +1-3 points of true-board survival over trial (ADR 0061 addendum), small next to the trim's effect.
Package check passed (`check_package.txt`).

**Sanity match `msf_om2t` vs v14 (`msf_om2`)** (verified, `sanity/`): **4-0-4** = 0.500 [0.215, 0.785],
4 pairs, seed 300, harness local referee, 4 games at a time on a 4-core VM. No errors, no trim fallbacks.
The trim fired 25 times in 8 games (2.2-9.6 s under that load). Our think time per game 28-127 s of
180 s, max 6.8 s per move. Too few games to show a strength difference either way; the point is
that nothing breaks and the clock holds.

**Status:** uploaded as v15 by AJ (Dec 9 ~03:50 UTC).

## Addendum (Dec 9, ~04:20 UTC): v14's two losses to Troup replayed through v15

AJ asked whether v15 would have seen the hidden pieces in v14's losses to Troup (1854). Each game was
replayed with v15 (`msf_om2t`) and v14 (`msf_om2`) on their own belief paths; at each turning move,
the move was chosen again with a fixed seed and judged on the true board (Stockfish 200k nodes).
Verified, `docs/results/2026-12-09-model-trim/troup/`.

```
move (1-based ply)       hidden   cap fired before?   true board in P   attacker on SF boards   attacker on 512 veto boards   replay choice (true eval)   game move (true eval)
obirccc5 37 Ra4-a7       q c5     no (|P| 25k)        yes (both)        10/96 (both)            62/512 (both)                 d3d4 (-121) both            Ra7 (-788)
bzpn9hdh 56 Ne4          P f3     yes, 4x (1.99-4.5M)  yes (both)        15/96 (both)            273 v15 / 280 v14             h6h5 (-466) both            Ne4 (-654)
bzpn9hdh 58 Rxb2         N d3     yes, 4x             yes (both)        12 v15 / 17 v14         95 v15 / 76 v14               Rxb2 (-852) both            Rxb2 (-859)
```

- The trim was not the cause of these losses: the true board stayed in the belief for v14 as well
  (in bzpn9hdh the uniform trim happened to keep it). v15 behaves the same as v14 here.
- The hidden attacker was on 10-16% of the 96 Stockfish boards and the true board itself was never
  among them. So the bot saw the danger only as a minority of boards and averaged it away.
- In the replay both builds avoid Ra7 and Ne4, which they played in the arena: those choices are
  close calls that flip with the board sample and timing. By Rxb2 the game was already lost.
- Implication: these losses are about how a 10-25% minority of dangerous boards is weighed
  (0.7 mean + 0.3 worst-1/32), not about belief coverage. That is the hanging-piece / risk-weighting
  question, still on hold with AJ.

## Addendum (Dec 9, ~07:10 UTC): weight correction

v15 (`msf_om2t`) and the v16 candidates (`msf_om2tg`, `msf_om2tg_rust`) all ship the interim weights
(2,687 games); v13 and v14 shipped the trial weights (1,182 games). Found by hashing
`bot/data/opp_model.json` inside each zip. The full retrain on 6,555 games finished on the laptop at
00:57 ET: top-96 true-board share on held-out hard positions 0.638 vs interim 0.625 vs trial 0.619
(uniform 0.182), so the three weight sets are within ~2 points of each other.
