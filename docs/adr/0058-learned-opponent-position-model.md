# 0058. Learned opponent-position model: a two-stage reweighting of Misty's belief, starting with a linear stage-1 scorer

- **Status:** Proposed
- **Date:** 2026-12-08
- **Step:** experimental Misty line (builds on ADRs 0050, 0055-0057)
- **Decided by:** AJ (architecture, scope, data and compute choices), Claude Code (details and write-up)
- **Source:** design doc https://claude.ai/artifact/EZrs7jd69t91qfqB2M6U7f ; overnight quiz results in
  `docs/results/2026-12-08-overnight-variants/` (ADR 0056)

## Context

`msf_cd` (arena v11) treats every board in Misty's exact belief P as equally likely: it scores 96 uniformly
sampled boards with Stockfish (0.7 mean + 0.3 worst) and checks king safety on 512 uniform boards. On the
111-item strong-team quiz it solves about 50%. In 25 of its 29 failed king items it chose the move that was
safest under equal weights, and the true board was in P in 20 of those 29 (**verified**, ADR 0056 quiz,
`diag_failed_K.jsonl`). The true board's hidden threat ranks 0.554 on average within 256 belief boards and
lands in the top decile 14.7% of the time (**verified**, `calibration.jsonl`): equal weights underrate real
threats a little. Two hand-set reweightings tried overnight did not help: a counted placement prior
(`msf_cd_prior`, 54/111) and a threat tilt (no quiz gain) (**verified**, ADR 0056).

Constraints: arena runtime is 2 cores, 180 s + 2 s; `msf_cd` uses about 2 s a move and ends games with
94-184 s unused (**verified**, v11 replays). The bot may read only observations (AGENTS.md invariant 1). The
arena protocol does not name the opponent, so per-team models are impossible at game time.

## Decision

Learn, from arena replays, how likely each board in P is to be the true one, and use it to choose and weight
the boards the bot evaluates. Misty's exact P is kept: the model never adds or removes boards.

1. **Two stages (AJ).** Stage 1 chooses the 96 boards Stockfish scores. Stage 2 (later, after stage 1
   passes its gates) reweights those 96 using Stockfish's per-board output as an extra input, trained on
   stage-1-chosen lineups.
2. **Stage 1 is a cascade (AJ).** (a) A small linear scorer is run over **all** of P (up to the 1M cap)
   inside Misty's Rust code on both cores, with no random sampling, so no board is skipped before the model
   sees it; it returns the top ~1,000 (tuned between 500 and 2,000 against the clock). (b) A neural net
   (MLP or piece-set attention net) picks the 96 from that pool. A time-boxed scan is the fallback when P is
   too big for the clock. The net is trained on the frozen linear model's top-K pools, so the linear model
   is trained and frozen first.
3. **Linear model inputs** (`bot/opp_model.py`), all about enemy pieces on hidden squares, chosen so that
   Rust can compute them: placement (phase x type x square); memory (what we last saw on that square and how
   many plies ago: never / same piece / empty / other enemy piece / our piece, x 4 age buckets); enemy pieces
   missing from where we last saw them; hidden threats (checks, king-zone attacks, attacks on our Q/R/minor/
   pawns, undefended value attacked, hidden mobility); development (castled shape, pieces at home, pawn
   advance, queen out). 1,530 weights.
4. **Objective.** At each replayed position (one game, one observer side, the observer's turn), softmax over
   the true board and 31 boards drawn uniformly from P; minimize the cross-entropy of the true board, with an
   L2 penalty chosen on validation games. Positions weighted by the hidden side's rating,
   clip((Elo - 1300) / 400, 0.25, 1.5), x1.5 for our own games.
5. **Data (AJ).** Replays through the same Misty belief the bot uses, at the 1M cap. Every game-side whose
   hidden side is rated 1700+, both sides of a game when both qualify (9,266 public game-sides in the Dec 5
   dump, plus our 353 games vs 1300+), built on Azure; a first, smaller pass (2,753 strong-weighted
   game-sides) runs in the cloud for an early read. All public games since Dec 5 are being downloaded for a
   freshness check and a second round.
6. **Splits.** By game: test 15% (hash of the game id), validation 15%; three strong teams held out entirely
   (Foggy Fischer, Farsight, Ex Republics) to check generalization to unseen teams.
7. **How stage 1 is judged against today's uniform sampling** (offline gate 1): on test games, the true
   board's estimated rank in the whole list (from a 4,000-board uniform sample per position): how often it is
   in the top 1,000 and in the top 96, and the chance it is among 96 boards drawn by model weight, each against
   the uniform figure (1000/|P|, 96/|P|, 1-(1-1/|P|)^96). Proposed bars: top 1,000 in at least 50% of
   positions with |P| > 1,000; draw-96 inclusion at least 5x uniform; holds on held-out teams.
8. **Later gates.** Strong-team quiz (111 items, `msf_cd` about 50%) with a king-check sweep (model as
   tie-break only, full weight behind a 25% floor, behind a 50% floor); then 60 games vs `msf_cd_bc` on Azure.
   The opening-book king check stays uniform. Registry name for the bot: `msf_om1`.

## Alternatives considered

- **Uniform 4,000-board sample instead of a full-list scan:** rejected by AJ: sampling can drop the true
  board before any model sees it, which is how hidden attacks get through.
- **One model for both stages:** rejected by AJ: the stages run at different sizes (whole list vs 96) and
  stage 2 can use Stockfish's output.
- **Board conv net for stage 1:** too slow for 1M or even 4,000 boards a move (about 27 GFLOP per 4,000);
  kept as a stage-2 candidate.
- **Opponent move model** (weight boards by the likelihood of the move history behind them): P keeps boards,
  not histories, so this needs deep changes to Misty; not doable by Dec 11.
- **Counted placement prior / threat tilt** (ADR 0056): hand-set, not trained to pick the true board, no
  memory input; no quiz gain.

## Evidence

- Feature reading costs about 0.04 ms per board in Python (**verified**, one 199-board belief, Dec 8).
- Replays at the 1M cap cost about 15 CPU-seconds per game-side (**verified**, 3 games); one worker peaks
  above 2 GB (**verified**, `top`).
- **Gate 1 (verified, 422 game-sides, `docs/results/2026-12-08-opp-model-stage1/cloud-422/`):** with
  |P| > 1,000 on test games the true board is in the model's top 1,000 in 50% of positions (uniform 15%) and
  among 96 boards drawn by model weight in 16% (uniform 1.4%, so about 11x); 1800+ hidden side 57% / 19%;
  held-out teams 55-59% / 15%. Bars met. Threat inputs add nothing, so the deployed scorer drops them (a
  64 x 13 table per move; exact otherwise, `tests/test_opp_model.py`).
- **Rust scan (verified):** `score_top_k` added to Misty's `fow_rust`; the rebuilt library reproduces the
  shipped belief on 224 positions; a full scan of 1M boards takes 0.19-0.30 s on 2 threads of a busy VM and
  under 0.05 s at the sizes met in replayed arena games.
- **Bot `msf_om1` (Claude Code, for tonight's upload):** `msf_cd_bc` with the 96 Stockfish boards = the 64
  the model ranks highest after scanning all of P (time box 0.5 s) + 32 uniform from P, as a margin while
  the model is young. Equal weights within those 96 (0.7 mean + 0.3 worst as before). King checks (512-board
  veto, 2,000-board book check) stay uniform: the quiz sweep of model weight in the king check is not run yet.
- **Quiz (verified, 109 of 111 items graded):** msf_om1 52, msf_cd_bc 51 (4 vs 3 items only one solves);
  29 vs 26 on items from games not in the training list. Within noise; no harm seen.
- **Match vs msf_cd_bc:** local referee games, see the results README (small sample; not yet the 60-game
  Azure match, which needs AJ's laptop online).
- The weights shipped are the 422-game-side cloud model; the full Azure pass (9,266 game-sides) retrain
  replaces them when it finishes.

## Consequences

Adds `bot/opp_model.py` (features, `SquareMemory`, linear scorer; standard library), `scripts/opp_model/`
(data builder, Azure fan-out, trainer). Training needs SciPy (dev only). The deployed scorer needs a rebuilt
Misty Rust library (source on branch `obscuro-dec7`), which must reproduce the shipped belief exactly and pass
the zip check. Open: pool size, the king-check setting, stage 2, whether a net beats the linear scorer enough
to pay its time.

## Decisions made on Dec 8 (in order, with who decided)

1. Learn where hidden enemy pieces are from arena replays, to climb against 1700+ teams (AJ).
2. Design discussed in full before any training (AJ); design doc linked above.
3. Two separate models: stage 1 picks which boards Stockfish scores; stage 2 reweights them after
   Stockfish (AJ). Only stage 1 is being built now (AJ).
4. No random sampling before the model: stage 1 scores ALL of Misty's list in Rust, so the true board
   cannot be dropped by a sample (AJ). A time box is only a fallback.
5. Linear model first, judged against today's uniform sampling; the neural net comes later and is
   trained on the frozen linear model's top-K pools (AJ).
6. Data: every 1700+ game-side, both sides of a game where both qualify, plus our own games; all public
   games downloaded; Azure approved for data, replays, training and evaluation (AJ). Arena uploads still
   need AJ's go.
7. Goal: an upload candidate tonight for overnight arena results (AJ).
8. `msf_om1` = 64 model-picked boards + 32 uniform boards; king checks stay uniform (Claude Code, as the
   cautious first version for tonight).
9. Spread concern (AJ, 3 PM ET): top-ranked boards may collapse onto near-copies. Measured: on big lists the
   top 64 cover 7 enemy king squares vs 16 for random boards. Variants to compare after the full retrain
   (AJ): top 64 + 32 uniform (current), top 64 + 32 drawn by model weight, 32 top + 32 weighted + 32
   uniform; judged by true-board survival and spread, then the quiz.
10. Order of work (AJ): finish and test the full Azure retrain BEFORE any change to the king check or the
    board mix. A different model for the safety check is an open question, parked until then.

## Status (Dec 8, 2:15 PM ET)

- **Done:** features and linear trainer; first model on 422 game-sides (gate passed); Rust full-list
  scorer (parity and timing verified); `msf_om1` built, zipped, package check passed; quiz 52 vs 51
  (noise); 8-game local match 3-5 (White won 7 of 8; tells little); full test suite 149 passed, 1 failure
  that predates this change (`test_leakage` flags the vendored `fow_chess` import used since `misty_sf`).
- **Running:** full Azure replay pass and retrain (9,266 game-sides) from AJ's laptop.
- **Next:** swap in the retrained weights; re-measure survival by list size and spread; compare the
  three board-mix variants; quiz; 60-game Azure match vs `msf_cd_bc`; upload only with AJ's go.
