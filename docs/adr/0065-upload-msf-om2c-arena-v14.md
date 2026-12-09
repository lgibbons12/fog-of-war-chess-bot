# 0065. Upload `msf_om2c` (v13 + arena castling rule) as arena v14

- **Status:** Accepted (uploaded by AJ, Dec 9 ~02:00 UTC / 9:00 PM ET Dec 8)
- **Date:** 2026-12-09
- **Step:** 4 (ADR 0058)
- **Decided by:** AJ (upload), Claude Code (candidate and write-up)
- **Source:** ADR 0063 and its addendum, `docs/results/2026-12-08-msf-om4/`, commit 6bd8ef6

## Context

v13 (`msf_om2`, ADR 0062) went 12-8 in its first 20 arena games. One loss, q7i5634v, came from a
belief bug present in every msf agent since v10: belief boards were `chess.Board`, and python-chess
refuses castling through or into check even as a pseudo-legal move. The arena referee
(`referee.FowBoard`) allows it. So on the boards where castling walked into a hidden attacker, our
scorer never saw the castle, and in q7i5634v 40% of the boards had the bishop on c4.

ADR 0063 also tried a strict visible-aware king veto (`msf_om4`). It lost 13.5/36 to v13 with the
castling fix, so it was dropped.

## Decision

Upload `msf_om2c`: `msf_om2` exactly (same trial weights, soft veto 4.0, model king check 2000,
64 model + 32 uniform Stockfish boards) plus `FowRulesBoard`, a `chess.Board` subclass whose castling
generation follows the arena rule, used for every belief board.

## Alternatives considered

- **`msf_om4`** (castling fix + hard veto skipping moves into visible attackers): 13.5/36 = 0.375
  [0.236, 0.538] vs v13+fix. Rejected (verified).
- **Two-move king check (`king2`) and the net reranker (`msf_om5`)**: no clear gain on the replay set.
  Not adopted (verified, ADR 0063 addendum).
- **Wait for the model-ranked trim (ADR 0066)**: AJ chose to ship the castling fix alone now and test
  the trim on its own as v15, so the two effects aren't confounded.

## Evidence

- Castling fix: q7i5634v's castle is now scored on the boards where it walks into check (verified, ADR 0063).
- Package check passed (verified).
- No separate match for `msf_om2c` vs v13: the change only adds a legal move to belief boards, and
  `msf_om4`'s matches already ran with the fix on both sides (assumed safe, not measured alone).
- **Zip:** `msf_om2c.zip`, sha256 `925f15868a29d90d628387987a0b22e880bee29599d2e4703f8bb73292782ed2`,
  82,150,412 bytes, built in the cloud with `scripts/package.sh msf_om2` from commit 6bd8ef6 (the zip is named `msf_om2c`, but `run.sh` runs registry agent `msf_om2`, which carries the castling fix since that commit). Copy at
  `/mnt/project-files/opp-model-dec8/msf_om2c.zip`.

## Consequences

- v14 should no longer lose games like q7i5634v.
- The v13 losses not fixed here: the true board lost at the 1M cap (4 of 8 losses, ADR 0066), a
  Stockfish-startup gap (lv6nmh6f moves 2-4), and pieces hung to visible attackers. Those are the next
  candidates, one change at a time.
