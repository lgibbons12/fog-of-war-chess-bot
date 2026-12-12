# `misty_clock` versus `hybrid_all_deep`

The opponent was run from the isolated `hybrid-v13-test` checkout at commit `1430385`. Its registry entry is `hybrid_all_deep` with reranking, particle refill, heavy capture guard, risk filtering, king calming, clock spending, top-up and learned rebuild prior, plus deep search, 16 search worlds and 800 expansions. This is the repository implementation identified as the v13 candidate. The public arena API identifies v13 as active, but does not expose the uploaded ZIP for byte-for-byte comparison.

Two color-swapped referee smoke games used 20 seconds plus 0.25 seconds per move and a 120-ply cap. Misty used the current checkout's `misty_clock` protocol. Hybrid used the isolated checkout's protocol.

| White | Black | Result | Reason | Plies |
|---|---|---|---|---:|
| `misty_clock` | `hybrid_all_deep` | 0-1 | King capturable | 79 |
| `hybrid_all_deep` | `misty_clock` | 0-1 | King capturable | 45 |

The smoke result is 1–1. It is a protocol and tactical sanity check, not a strength estimate. The first game logged hybrid's particle time guard at ply 3, which is expected under the deliberately short 20-second clock. The full 180+2 test was started, but the deep search exceeded the laptop's practical test window after two completed games, so it was stopped rather than treated as a completed benchmark.

## Port assessment

The recent changes are already present in stronger form in `hybrid_all_deep`.

- Hidden-attacker defense is implemented by `PossibilityTracker` guard filtering. `risk_pick`, `heavy_guard` and `king_calm` add particle-weighted risk checks.
- Belief recovery is implemented by `RecoveryTracker`, rewind/reexpand support, learned rebuild placement and top-up refill. `ParticleTracker._expand` and `_filter` already merge duplicate states by adding weights, so the probability-mass bug found in the current Misty implementation does not require a port.
- Phase-aware timing already exists, but `hybrid_all_deep` sets both `deep=True` and `spend_clock=True`. That routes it through `_budget_fix5`, so the separate `deep_budget` function is bypassed. This is the clearest candidate for a follow-up. A controlled test should compare the current budget against a mode that uses `deep_budget` while preserving the 15-second reserve.
- Weighted opponent branching is available through `FeatureModel`, but the v13 registry uses a uniform particle move model. The learned rebuild prior still influences recovery. The earlier feature-model gameplay gate was weak, so changing the live branch model should be tested as an isolated variant.

The exact source and tests are in the isolated checkout at `/Users/jjdetweiler/Desktop/6.7980/hybrid-v13-test`. [Smoke replays](.)
