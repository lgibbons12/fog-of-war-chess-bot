# Arena diagnosis (30 games, 836 decisions)

## Calibration of the played move's p_loss (particles mode only)

| bucket | moves | predicted losses (sum p) | actual losses |
|---|---|---|---|
| 0 | 712 | 0.00 | 3 |
| (0,.01] | 0 | 0.00 | 0 |
| (.01,.05] | 43 | 1.28 | 7 |
| (.05,.2] | 49 | 5.47 | 8 |
| >.2 | 32 | 11.62 | 12 |

Decision modes: {'particles': 836}

## Losing moves

| game | ply | move | p_loss | min safe p_loss | non-losing / legal | truly safe | best truly-safe p_loss | attackers (particle weight on that piece) |
|---|---|---|---|---|---|---|---|---|
| 2xqxmy4i | 82 | f4f5 | 0.391 | 0.000 | 25/25 | 4 | 0.000 | ba3 (0.39) |
| 3dp3p2zn | 28 | d2d4 | 0.067 | 0.067 | 15/15 | 0 | — | qb1 (0.03) |
| 3vcv98bx | 60 | e1f1 | 0.000 | 0.000 | 17/17 | 3 | 0.000 | rb8 (0.00) |
| 62pd2j4u | 37 | h4f2 | 0.183 | 0.000 | 23/23 | 2 | 0.000 | Rg8 (0.18) |
| 6c1ek84s | 71 | h6h7 | 0.156 | 0.156 | 5/5 | 3 | 0.375 | Qd7 (0.00) |
| 6cse9gp9 | 56 | a5a6 | 0.031 | 0.031 | 7/7 | 1 | 0.250 | qa1 (0.00) |
| 7d0ae521 | 15 | e8f8 | 1.000 | 1.000 | 1/18 | 0 | — | Bh6 (1.00) |
| 7dv8nuh1 | 41 | c8a6 | 0.125 | 0.125 | 14/14 | 0 | — | Nf7 (0.00) |
| 9a1db5gv | 90 | b3a3 | 0.422 | 0.125 | 8/8 | 5 | 0.203 | ra1 (0.00) |
| 9js7gh7e | 78 | h2g2 | 0.250 | 0.234 | 5/5 | 1 | 0.234 | rg8 (0.08) |
| boysp5ke | 124 | g2h2 | 0.281 | 0.281 | 8/8 | 6 | 0.281 | qc7 (0.02) |
| ecglmhyq | 79 | b8b7 | 0.286 | 0.048 | 5/5 | 4 | 0.048 | Qb4 (0.05) |
| fuj6ymcu | 68 | d1c2 | 0.234 | 0.234 | 5/5 | 1 | 0.266 | pd3 (0.05) |
| gavl0udz | 27 | e6f6 | 0.045 | 0.045 | 2/20 | 0 | — | Bg5 (0.01) |
| hi1dzbi5 | 81 | a5a4 | 0.083 | 0.083 | 8/8 | 4 | 0.111 | Qd4 (0.00) |
| ht6u9the | 43 | e8g8 | 0.031 | 0.000 | 29/29 | 28 | 0.000 | Qg3 (0.00) |
| i0cbypp9 | 45 | c8d8 | 1.000 | 1.000 | 2/9 | 0 | — | Bg5 (1.00) |
| i0gd9vd7 | 27 | e8f7 | 0.139 | 0.129 | 2/27 | 1 | 0.129 | Ne5 (0.14) |
| ld7rd68y | 33 | g8h7 | 0.000 | 0.000 | 3/21 | 2 | 0.000 | Qc2 (0.00) |
| n4nr5w6n | 60 | h2h1 | 0.635 | 0.477 | 13/13 | 0 | — | rf1 (0.00) |
| ncti5fz4 | 36 | e1e2 | 0.034 | 0.034 | 1/22 | 0 | — | ba6 (0.03) |
| pfpiojyr | 38 | e2f1 | 0.450 | 0.000 | 21/21 | 14 | 0.000 | re4 (0.00) |
| poj6h3i6 | 25 | e8f7 | 0.000 | 0.000 | 1/20 | 0 | — | Ng5 (0.00) |
| q3u497cm | 53 | a7b7 | 0.138 | 0.138 | 1/26 | 0 | — | Nd6 (0.00) |
| unio6yuu | 72 | d2d6 | 0.031 | 0.031 | 17/17 | 1 | 0.172 | qf1 (0.02) |
| vz1a3nyf | 23 | f8e8 | 0.500 | 0.500 | 24/24 | 0 | — | Qg6 (0.50) |
| wfz1cxwn | 24 | c3d5 | 0.047 | 0.047 | 23/23 | 1 | 0.906 | nf2 (0.05) |
| xybg07g8 | 85 | d7e8 | 0.154 | 0.000 | 8/8 | 4 | 0.000 | Pf7 (0.00), Rh8 (0.00) |
| yrptvx42 | 50 | h1g1 | 0.016 | 0.016 | 14/14 | 1 | 0.047 | rd1 (0.02) |
| zu55cs9z | 76 | h2g3 | 0.312 | 0.172 | 6/6 | 1 | 0.531 | qf2 (0.03) |

Losing moves: 30. With every true attacker absent from all particles: 13. With no truly safe move available: 10. Where p_loss was 0: 3.
