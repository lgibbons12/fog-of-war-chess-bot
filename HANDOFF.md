# Fog-of-war bot: team handoff (Dec 7, 11 PM ET)

Load this into your Claude session for context. Repo: https://github.com/lgibbons12/fog-of-war-chess-bot
Deadlines: bot Thu Dec 11 11:59 PM, report Sun Dec 13 11:59 PM.
Arena: Linux amd64, Python 3.14/C++/Rust, 2 physical cores shared, 4 GiB, 3+2 clock, 15 s init, 5 min offline build, run.sh at the zip root. Bundling binaries such as Stockfish is fine.

## Where we stand
- Live arena bot: v7 `hybrid_all_diag` (branch `hybrid-refill-dec7`, 8f4fa91, top-up recovery). About #61 of 65, roughly 1040 Elo. `origin/main` is stale.
- v6 won 0.787 locally but went 2-0-6 on the arena, so local wins against our own bots do not carry over reliably. v7 is a weak yardstick.
- Root cause of weakness: our Misty port (JJ, commit c592600) deliberately dropped Misty's Rust belief enumerator and its Stockfish leaf eval. Its leaf is material only (tanh(material/500)) and it caps beliefs at 256 boards. Decisions are shallow, with no piece safety and no offense.
- Research: Obscuro (arXiv 2506.01242) is superhuman at FoW chess on a 6-core desktop but released no code. Misty (github.com/brianhliou/misty, GPL-3) is an open-source Obscuro reimplementation with a Rust belief core, KLUSS, GT-CFR/PCFR+ and Stockfish leaves. StrangeFish2 (RBC) recipe: Stockfish scores each move on sampled boards, combined as 0.7 × mean + 0.3 × worst.
- Docs: assessment https://claude.ai/artifact/5rc2N91j3Xq2JfjDvR7J4a , research https://claude.ai/artifact/8xeWYHsehTRFWe16cLvbVA , summary docs/results-dec7.md on branch results-dec7.

## Candidates (local scores vs v7; caveats below)
| Candidate | Branch | What | Score vs v7 |
|---|---|---|---|
| sf_all | stockfish-belief-dec7 | v7 beliefs plus Stockfish scoring every safe move on sampled boards | 0.95/40 SPRT, 0.889/27 confirm |
| sf_top8 | stockfish-belief-dec7 | Stockfish scores only Misty's top 8 | 0.80/40, 0.849/43 |
| Obscuro build (upstream Misty) | obscuro-dec7 | full Misty with Rust core and Stockfish 19, about 3–4 s/move | 16.5/17, possibly invalid: see bug |
| sf-leaf | sf-leaf-dec7 | Stockfish leaf inside v7's GT-CFR | 0.77/15 (one 18.9 s move, one engine drop) |
| deep_book | v8-hdfix | v8 deep search plus opening book, no hidden danger | 0.85/20 |
| deep_hd_half_book / deep_hd_book | v8-hdfix | plus the hidden-danger penalty | 0.67/24, 0.60/24 |

Caveats:
- sf_* were built on v7 at 6be615c (old "rewind 10" recovery), not the arena v7, and their "vs v7" scores were against that older v7. A rebuild on the real v7 (8f4fa91), named v8_sf (plus v8_sf_book), is in progress.
- Possible bug on obscuro-dec7 1cde32c: in bot/agents/obscuro_agent.py lines 230–233, `return move` is dedented, so _select may always return the last legal move. Verify before trusting the Obscuro results.
- Obscuro build open issues: one 24 s move (unbounded at large belief sets) and a startup timeout on a busy machine.
- Hidden-danger had a double-count bug (one piece counted once per possible type). It is fixed on v8-hdfix but still isn't helping.
- The deep search (`deep=True`, used by deep_book) starts its second-core helper only on POSIX (`bot/deep_worker.py`), so every Windows-laptop deep result ran on one core. On the Linux arena it uses two. (From Liam's lgibbons/local-testing README; assumed from code.)
- Liam's oracle-attacker suite (lgibbons/local-testing): v7 scores 0.338 against a true-board opponent, hybrid_all_deep 0.513; deep − v7 = +0.175 [+0.067, +0.279] over 60 pairs. It ranks bots more like the arena than head-to-head does.

## Arena action
- sf_all.zip (rebuilt so "ready" comes back in about 1 s) is being uploaded by AJ. Watch both validation games.

## In flight
1. Round-robin: every candidate head to head in both colors, plus Liam's lgibbons/local-testing suite (branch roundrobin-dec7).
2. v7 arena game review: main loss causes and whether each candidate fixes them (branch v7-review-dec7).
3. misty_sf: Misty's exact Rust tracker plus the sf_all chooser, opening book, and full Stockfish when the board is known (cloud, branch misty-sf-dec8).
4. v8_sf rebuild on the real v7.
5. Azure: the leftover group fow-match-20261207-180444-6g56ypcg was holding all 30 cores. It is being downloaded to replays/azure/leftover-180444/ and then cleaned up with scripts/azure_match.py --cleanup.

## Recommended next steps
- Ship whichever wins the round-robin. The current bet is sf_all, then misty_sf or the Obscuro build once they're verified and bounded in time.
- Judge candidates against each other and the arena, not against v7. Use SPRT, because fixed 60-game runs only detect scores above about 0.62.
- Parked: a learned board-weighting network (plan in docs/learned-board-weighting.md on learned-weighting-dec7). It must start by Dec 9 to make it in.
- ADR numbers collide across branches (0037 is used several times), so renumber when merging.
