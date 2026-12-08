# 0056. Four one-change variants of `msf_cd` from the v11 arena losses (deepen, fog, cap1m, hedge)

- **Status:** Proposed
- **Date:** 2026-12-08
- **Step:** experimental Misty line (no step spec; see ADRs 0050, 0054, 0055)
- **Decided by:** Claude Code (overnight run asked for by AJ)
- **Source:** arena v11 (`msf_cd`) games `flahw63w`, `337r13t5`, `fm9b4pkb` (losses) and `lav8l4c5` (win);
  replay scripts and outputs in the project files folder `overnight-dec8/`; plan doc "NeuMan overnight plan".

## Context

`msf_cd` went 1-3 in its first four arena games. Replaying each game through `msf_cd`'s own belief with the
arena moves forced (`analyze.py`, `caps.py`) showed four problems (all **verified** by those replays):

1. Heavy pieces were taken by hidden attackers that stood on their square in only 2-25% of our belief boards
   (Qd5 6%, Rf5 4%, Re4 10%, Qe8 forked by a knight 25%, Rc2 2%).
2. When the belief is small, scoring finishes in 0.3-0.5 s and the rest of the move's budget is unused. All four
   games ended with 104-169 s on our clock. In `337r13t5` a losing capture sequence was played with 15 boards
   at ~533 nodes per eval.
3. In `fm9b4pkb` the 200,000-board cap fired 7 times from ply 54 and the true board was dropped at ply 62. The
   belief stayed wrong for the last 20 plies. Replaying with a 1,000,000 cap kept the true board throughout.
4. Endings were lost to checks we could not see: in the last 10 plies every move carried 3-30% king risk.

## Decision

Add four switches to `MistySfAgent`, each off by default (every existing registry entry is unchanged), and four
registry entries that are `msf_cd` plus exactly one switch:

| Agent | Switch | What it does |
| --- | --- | --- |
| `msf_cd_deepen` | `deepen=True` | After every sampled board is scored, while time remains before the move's deadline, re-score the top 6 moves (by the plain 0.7 mean + 0.3 min score) on the same boards at doubled node counts, repeatedly (cap 32,000 nodes). All top moves are re-scored together per board, so on one board they are always compared at the same depth. |
| `msf_cd_fog` | `fog_check=0.1` | For the top 8 moves, on up to 24 scored boards: the share of boards where, after our move, some enemy non-king move attacks our king from a square none of our pieces attacks (so our next observation would not show the checker). Key minus 0.1 x that share. |
| `msf_cd_cap1m` | `p_max_size=1_000_000` | Belief cap 1M boards instead of 200k. Upstream Misty's code comments its production cap as 5M. |
| `msf_cd_hedge` | `hedge=2` | Once the cap has fired at least once, and fewer than 64 boards remain, add 2 copies of each sampled board in which one hidden enemy non-king piece made a different quiet move between two squares hidden in our current view. Every copy still matches the current observation. |

## Alternatives considered

- **Heavier worst-case weight for queen/rook moves:** `msf_heavy` (ADR 0050) was tried and dropped.
- **Learned opponent model to weight boards:** the most promising fix for problem 1, but several hours of work.
  Listed in the plan doc, not built tonight.
- **No cap at all:** a replay with a 3M cap took up to 15.6 s for one observation update (below), too slow for
  the arena clock.

## Evidence

- **verified** (replay timing, `obstime.py` on `fm9b4pkb`, one process on the 4-core cloud VM): total
  observation-update time over the game 12.9 s / 33.2 s / 52.2 s and worst single update 2.3 s / 7.4 s /
  15.6 s for caps of 200k / 1M / 3M; peak memory 0.6 / 1.4 / 1.5 GB.
- **verified** (replays of single positions): `msf_cd_deepen` used about 4.5 s where `msf_cd` used 0.4 s,
  reaching 17k-51k nodes. It still played the arena's ply-33 bishop capture (Nd6 on 25% of boards) in `337r13t5`,
  and changed 2 of 6 later choices. `msf_cd_fog` played the same ply-33 move with a fog share of 0. `msf_cd_hedge`
  still lost the final position of `fm9b4pkb`, where every move had about 28% king risk.
- Matches: see `docs/results/2026-12-08-overnight-variants/` (to be filled in when the runs finish).

## Review (Claude Code self-review of the diff)

- Defaults keep old behavior: `deepen=False`, `fog_check=0.0`, `hedge=0`, and `p_max_size` is unchanged unless set.
- Determinism: `_hedge_boards` uses `self.sample_rng` (seeded), and runs only when the switch is on. No global
  `random`; no set iteration drives a choice.
- Information: all four use only belief boards, our observation string (`self.tracker.current`) and our clock.
  `fog` approximates "visible" by "attacked by one of our pieces"; it ignores en passant (assumed harmless).
- Time: `deepen` spends up to the existing deadline (`budget x spend`), so it never exceeds the old per-move
  budget. `fog` costs about 8 x 24 x 30 board copies per move (about 0.1-0.3 s, assumed). `cap1m` raises
  observation time (above), which counts against our clock.
- Risk: `fog` only re-ranks the top 8, so a ninth move could in principle overtake penalised ones. Accepted.

## Consequences

- Whichever variants beat `msf_cd` get combined and played against `msf_clock`, `misty_sf` and v7 (`hybrid_all`).
- Bot registry entries (for `docs/bots/README.md`): the four agents above, code on branch
  `claude/project-thread-ghqpmi`. Status: experimental.
