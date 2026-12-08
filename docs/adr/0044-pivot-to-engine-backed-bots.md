# 0044. Move from tuning v7 to engine-backed bots (Stockfish scoring, upstream Misty / Obscuro), several in parallel

- **Status:** Accepted (AJ's call, Dec 7 ~11 PM ET; recorded after the fact)
- **Date:** 2026-12-07
- **Step:** post-4b
- **Decided by:** AJ (direction and the parallel threads); Claude Code (assessment, research and this record)
- **Source:** `HANDOFF-dec7.md` and `critique/main-branch-critique.md` (project library); research artifact linked in the handoff; ADRs 0040, 0041, 0042, 0050

## Context

On Dec 7 the hybrid line (ADR 0036, v6 and v7) still sat around 61st of 65. The review threads found the root cause: our Misty port scored leaves by material only (`tanh(material/500)`) and capped beliefs at 256 boards. Local wins against our own bots kept failing to carry over (v6 0.787 locally, 2-0-6 on the arena). The bot is due Thu Dec 11.

## Decision

Stop tuning v7's filters. Build, in parallel, bots that put a real engine and a better belief behind each move:

| Track | Bot | ADR |
|---|---|---|
| Stockfish scores v7's candidate moves on sampled particle boards (StrangeFish2 recipe, 0.7 x mean + 0.3 x worst) | `sf_all`, `sf_top8`, later `v8_sf` | 0040, 0048 |
| Stockfish values at the leaves of v7's search | `hybrid_all_sf` (sf-leaf) | 0041 |
| Upstream Misty, an open-source Obscuro rebuild: exact Rust belief, GT-CFR search, Stockfish leaves | `obscuro` | 0042, 0049 |
| Misty's exact belief + `sf_all`'s Stockfish scoring + book | `misty_sf`, `msf_*` | 0050, 0053 |

v8's deep search plus opening book (`deep_book`, ADR 0037) stayed as the "small change" control.

## Alternatives considered

- **Upload `deep_book` (v8):** 0.85 vs v7 over 20 games but still material-only scoring, the kind of tuning that hadn't transferred. Built, not uploaded.
- **Learned board weighting (`learned-weighting-dec7`):** parked; it couldn't be trained and tested before the deadline.

## Evidence

See the linked ADRs. The pivot's outcome: every engine-backed bot beat v7 locally, and the Misty-belief bots lead the round-robin (ADR 0053).

## Consequences

Depends on ADR 0039 (outside code). Testing had to change too, since v7 stopped being a useful yardstick (ADR 0045).
