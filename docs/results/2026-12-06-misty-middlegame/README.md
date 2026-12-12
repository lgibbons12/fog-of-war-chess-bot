# Middlegame continuations and opponent scouting

Each variant played from the same 16 arena middlegames, with eight starts against each local opponent. The harness restored observation history, clocks and repetition counts, then forked the position. Only Misty's middlegame decisions were eligible for the defensive override. Seeds 101–116, starts at plies 16, 23, 28 and 35, both colors. Wall-clock search can vary between continuations.

| Misty variant | Hunter W–D–L | NeuMan v1 W–D–L | Total score |
|---|---|---|---:|
| Original | 6–0–2 | 4–1–3 | 65.6% |
| Conservative | 4–0–4 | 3–2–3 | 50.0% |
| Minimum exposure | 5–1–2 | 4–3–1 | 68.8% |

The conservative rule reduced avoidable immediate losses on the previous held-out middlegame probes from eight to seven in 144 eligible decisions. Minimum exposure reduced them to five. In the continuation matches its lead over original Misty was half a point in 16 starts. The sample supports further testing before changing the deployed policy. [Continuation move lists](continuations.jsonl)

We also scored 1,702 actual middlegame moves across five named team versions. For each team we split unique eligible games chronologically and counted each event against turns where it could occur. Here a passed capture means that a legal move could safely take an immediately undefended knight, bishop, rook or queen on the true board, and the team chose another move. A different move can have greater strategic value.

| Team | Games with middlegame turns | Passed capture, earlier half | Later half |
|---|---:|---:|---:|
| 441A v2 | 13 | 15/28 | 9/25 |
| In Pawn Sight v14 | 12 | 6/20 | 2/22 |
| Knight Vision v37 | 10 | 2/11 | 2/6 |
| Troup v8 | 30 | 14/41 | 2/22 |
| smusebots v12 | 27 | 6/25 | 4/32 |

441A repeatedly passed these captures across nine different games. In Pawn Sight took 34/42, which makes a genuinely undefended piece a poor bet against that version. Troup failed to escape two of nine initially hidden, escapable king threats in two separate games. The remaining teams had few such opportunities. These observations suggest specific tactical tests. Whether deliberately offering a piece or creating a hidden threat improves match score remains unverified. The sample mixes cached public replays with eight additional downloads; a service error interrupted the refresh. Opponent schedules differ across samples.

Run from the project root on the original Apple M5 Pro environment with the replay caches available:

```sh
python3 -m harness.misty_middlegame
python3 -m harness.middlegame_scout
python3 -m pytest -q tests/test_scout_opponents.py tests/test_misty_agent.py
```

The seven focused tests passed. [Team counts and source game IDs](scout-summary.json) · [Per-turn scouting observations](scout-turns.jsonl.gz)
