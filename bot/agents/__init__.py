"""Registry of agent factories by name (used by the protocol and the harness).

Each entry is called as ``factory(side, base, increment, seed, strict=...)``.
Safety variants are sort-key variants of one class, not separate classes.
"""
from __future__ import annotations

from functools import partial
from typing import Callable

from bot.agent import Agent
from bot.agents.baseline_agent import BaselineAgent
from bot.agents.hunter_agent import HunterAgent
from bot.agents.hybrid_misty_agent import HybridMistyAgent
from bot.agents.misty_agent import MistyAgent
from bot.agents.hybrid_agent import HybridAgent
from bot.agents.misty_sf_agent import MistySfAgent
from bot.agents.obscuro_agent import ObscuroAgent
from bot.agents.particle_agent import ParticleAgent
from bot.agents.random_agent import RandomAgent
from bot.agents.stockfish_agent import StockfishAgent
from bot.agents.safety_agent import (BINARY_FIRST, COUNT_FIRST, MATERIAL_FIRST, MATERIAL_ONLY,
                                     SafetyAgent)

REGISTRY: dict[str, Callable[..., Agent]] = {
    "random": RandomAgent,
    "baseline": BaselineAgent,
    # Step 1: exposure from the observation alone.
    "safety": partial(SafetyAgent, key=COUNT_FIRST),
    "safety_binary": partial(SafetyAgent, key=BINARY_FIRST),
    "safety_v2": partial(SafetyAgent, key=MATERIAL_FIRST),
    "safe_material": partial(SafetyAgent, key=MATERIAL_ONLY),
    # Step 2: exposure from the possibility tracker.
    "tracked_v2": partial(SafetyAgent, key=MATERIAL_FIRST, tracked=True),
    "tracked_count": partial(SafetyAgent, key=COUNT_FIRST, tracked=True),
    "tracked_binary": partial(SafetyAgent, key=BINARY_FIRST, tracked=True),
    # Step 3: particle-estimated loss probability (n = 64, uniform, re-expand; ADRs 0016, 0018).
    "particle_v2": partial(ParticleAgent, lam=None),
    "particle_ev30": partial(ParticleAgent, lam=30),   # grid extension: best of {100,300,1000} was 100
    "particle_ev100": partial(ParticleAgent, lam=100),
    "particle_ev300": partial(ParticleAgent, lam=300),
    "particle_ev1000": partial(ParticleAgent, lam=1000),
    # Ablations of each EV agent: particle count ("does more compute help?") and the capture
    # opponent model. particle_ev300_n32 is also the consistency tests' fast agent (spec Test 1);
    # particle_ev300_n512 was used only by the timing run.
    **{f"particle_ev{lam}_n{n}": partial(ParticleAgent, lam=lam, n=n)
       for lam in (30, 100, 300, 1000) for n in (32, 128, 256)},
    **{f"particle_ev{lam}_capture": partial(ParticleAgent, lam=lam, model="capture")
       for lam in (30, 100, 300, 1000)},
    "particle_ev300_n512": partial(ParticleAgent, lam=300, n=512),
    # Step 4: v2 candidate, particle_ev100 with the opponent model fitted to arena replays.
    "particle_ev100_features": partial(ParticleAgent, lam=100, model="features"),
    # Exploratory: a larger risk penalty with the fitted model (ADR 0020 follow-up).
    **{f"particle_ev{lam}_features": partial(ParticleAgent, lam=lam, model="features") for lam in (300, 1000)},
    # Step 4b Part B: v1 plus beta * the fitted feature model's score of our own move.
    **{f"particle_ev100_prior{beta}": partial(ParticleAgent, lam=100, prior="features", beta=beta)
       for beta in (3, 10, 30)},
    # particle_ev100_prior10 plus one DIAG stderr line per move (arena v5 diagnostics).
    "particle_ev100_prior10_diag": partial(ParticleAgent, lam=100, prior="features", beta=10,
                                           diag=True),
    # Step 4 Part E: test opponent that plays the fitted opponent model (not a candidate).
    "hunter": HunterAgent,
    "misty": MistyAgent,
    # Upstream Misty (Obscuro reimplementation): Rust exact beliefs, KLUSS + GT-CFR, Stockfish leaves.
    "obscuro": ObscuroAgent,
    "obscuro_v1_2": partial(ObscuroAgent, profile="v1.2"),
    "misty_core": partial(MistyAgent, use_profile=False),
    "misty_fixed": partial(MistyAgent, use_profile=False, fixed_seconds=0.20),
    "misty_coverage": partial(MistyAgent, use_profile=False, fixed_seconds=0.20, coverage_priority=True),
    "misty_deep": partial(MistyAgent, use_profile=False, fixed_seconds=0.20, depth_priority=True),
    "misty_combined": partial(MistyAgent, use_profile=False, fixed_seconds=0.20,
                              coverage_priority=True, depth_priority=True),
    "misty_clock": partial(MistyAgent, use_profile=False, clock_target=0.20,
                           coverage_priority=True, depth_priority=True),
    # Experimental hybrid (Dec 7 overnight test; Proposed ADR): Misty + our worst-case king filter,
    # optionally with the beta=10 prior as a soft pre-filter or a post-search rerank with p_loss.
    "hybrid_guard": HybridMistyAgent,
    "hybrid_prefilter": partial(HybridMistyAgent, prefilter=True),
    "hybrid_rerank": partial(HybridMistyAgent, rerank=True),
    "hybrid_rerank_refill": partial(HybridMistyAgent, rerank=True, refill=True),
    # On top of hybrid_rerank_refill (Dec 7 evening test; experimental).
    "hrr_rewind": partial(HybridMistyAgent, rerank=True, refill=True, rewind=10, rewind_budget=1.0),
    "hrr_history": partial(HybridMistyAgent, rerank=True, refill=True, history_rebuild=True),
    "hrr_topup": partial(HybridMistyAgent, rerank=True, refill=True, topup=True),
    "hrr_cautious": partial(HybridMistyAgent, rerank=True, refill=True, cautious=True),
    "hrr_extra_safe": partial(HybridMistyAgent, rerank=True, refill=True, cautious=True,
                              caution_heavy_risk=0.10, caution_thin=8),
    # Arena-loss fixes on top of the rerank variant (Dec 7 afternoon test; experimental).
    "fix_heavy": partial(HybridMistyAgent, rerank=True, heavy_guard=True),
    "fix_risk": partial(HybridMistyAgent, rerank=True, risk_pick=True),
    "fix_calm": partial(HybridMistyAgent, rerank=True, king_calm=True),
    "fix_clock": partial(HybridMistyAgent, rerank=True, spend_clock=True,
                         max_seconds=4.5, max_expansions=800, search_worlds=16),
    "fix_ties": partial(HybridMistyAgent, rerank=True, random_ties=True),
    "fix_all": partial(HybridMistyAgent, rerank=True, heavy_guard=True, risk_pick=True,
                       king_calm=True, random_ties=True, spend_clock=True,
                       max_seconds=4.5, max_expansions=800, search_worlds=16),
    # fix_all plus the beta 10 board refill (Dec 7 evening test; experimental).
    "fix_all_refill": partial(HybridMistyAgent, rerank=True, refill=True, heavy_guard=True, risk_pick=True,
                              king_calm=True, random_ties=True, spend_clock=True,
                              max_seconds=4.5, max_expansions=800, search_worlds=16),
    # hybrid_rerank_refill plus stderr diagnostics (bot/diag.py); plays the same.
    "hybrid_rerank_refill_diag": partial(HybridMistyAgent, rerank=True, refill=True, diag=True),
    # Experimental (Dec 7): full particle rebuilds drawn from arena-learned placement weights.
    "hybrid_rerank_refill_rp": partial(HybridMistyAgent, rerank=True, refill=True, rebuild_prior=True),
    # Dec 7 evening: everything combined on hybrid_rerank_refill (experimental).
    "hybrid_all": partial(HybridMistyAgent, rerank=True, refill=True, heavy_guard=True, risk_pick=True,
                          king_calm=True, random_ties=True, spend_clock=True,
                          max_seconds=4.5, max_expansions=800, search_worlds=16,
                          topup=True, cautious=True, caution_heavy_risk=0.10,
                          caution_thin=8, rebuild_prior=True),
    # hybrid_all plus stderr diagnostics (bot/diag.py); plays the same.
    "hybrid_all_diag": partial(HybridMistyAgent, rerank=True, refill=True, heavy_guard=True, risk_pick=True,
                               king_calm=True, random_ties=True, spend_clock=True,
                               max_seconds=4.5, max_expansions=800, search_worlds=16,
                               topup=True, cautious=True, caution_heavy_risk=0.10,
                               caution_thin=8, rebuild_prior=True, diag=True),
    # hybrid_rerank_refill with the deeper search (bot/deep_search.py, two cores; Dec 7 evening).
    "hybrid_deep": partial(HybridMistyAgent, rerank=True, refill=True, deep=True),
    "hybrid_deep_1core": partial(HybridMistyAgent, rerank=True, refill=True, deep=True, deep_parallel=False),
    # hybrid_all with the deeper search (Dec 7 evening; same switches, Misty's PCFR+ replaced).
    "hybrid_all_deep": partial(HybridMistyAgent, rerank=True, refill=True, heavy_guard=True, risk_pick=True,
                               king_calm=True, random_ties=True, spend_clock=True,
                               max_seconds=4.5, max_expansions=800, search_worlds=16,
                               topup=True, cautious=True, caution_heavy_risk=0.10,
                               caution_thin=8, rebuild_prior=True, deep=True),
    # v7 / deep plus the hidden-danger penalty (bot/hidden_danger.py; Dec 7 evening, experimental).
    "hybrid_all_hd": partial(HybridMistyAgent, rerank=True, refill=True, heavy_guard=True, risk_pick=True,
                             king_calm=True, random_ties=True, spend_clock=True,
                             max_seconds=4.5, max_expansions=800, search_worlds=16,
                             topup=True, cautious=True, caution_heavy_risk=0.10,
                             caution_thin=8, rebuild_prior=True, hidden_danger=0.7, king_look=600.0),
    "hybrid_all_deep_hd": partial(HybridMistyAgent, rerank=True, refill=True, heavy_guard=True, risk_pick=True,
                                  king_calm=True, random_ties=True, spend_clock=True,
                                  max_seconds=4.5, max_expansions=800, search_worlds=16,
                                  topup=True, cautious=True, caution_heavy_risk=0.10,
                                  caution_thin=8, rebuild_prior=True, deep=True, hidden_danger=0.7,
                                  king_look=600.0),
    # Dec 7 night (experimental, ADR 0042): the same agents with the opening book (bot/opening_book.py).
    "hybrid_all_book": partial(HybridMistyAgent, rerank=True, refill=True, heavy_guard=True, risk_pick=True,
                               king_calm=True, random_ties=True, spend_clock=True,
                               max_seconds=4.5, max_expansions=800, search_worlds=16,
                               topup=True, cautious=True, caution_heavy_risk=0.10,
                               caution_thin=8, rebuild_prior=True, book=True),
    "hybrid_all_deep_book": partial(HybridMistyAgent, rerank=True, refill=True, heavy_guard=True, risk_pick=True,
                                    king_calm=True, random_ties=True, spend_clock=True,
                                    max_seconds=4.5, max_expansions=800, search_worlds=16,
                                    topup=True, cautious=True, caution_heavy_risk=0.10,
                                    caution_thin=8, rebuild_prior=True, deep=True, book=True),
    # v8 candidates (Dec 7 night, experimental): deep + hidden-danger checks + opening book,
    # and deep with the checks at half strength (hidden_danger 0.35, king_look 300), with and without the book.
    "hybrid_all_deep_hd_book": partial(HybridMistyAgent, rerank=True, refill=True, heavy_guard=True, risk_pick=True,
        king_calm=True, random_ties=True, spend_clock=True,
        max_seconds=4.5, max_expansions=800, search_worlds=16,
        topup=True, cautious=True, caution_heavy_risk=0.10,
        caution_thin=8, rebuild_prior=True, deep=True, hidden_danger=0.7, king_look=600.0, book=True),
    "hybrid_all_deep_hd_half": partial(HybridMistyAgent, rerank=True, refill=True, heavy_guard=True, risk_pick=True,
        king_calm=True, random_ties=True, spend_clock=True,
        max_seconds=4.5, max_expansions=800, search_worlds=16,
        topup=True, cautious=True, caution_heavy_risk=0.10,
        caution_thin=8, rebuild_prior=True, deep=True, hidden_danger=0.35, king_look=300.0),
    "hybrid_all_deep_hd_half_book": partial(HybridMistyAgent, rerank=True, refill=True, heavy_guard=True, risk_pick=True,
        king_calm=True, random_ties=True, spend_clock=True,
        max_seconds=4.5, max_expansions=800, search_worlds=16,
        topup=True, cautious=True, caution_heavy_risk=0.10,
        caution_thin=8, rebuild_prior=True, deep=True, hidden_danger=0.35, king_look=300.0, book=True),
    # Dec 7 Stockfish experiment (experimental): v7 (hybrid_all) with the final pick made by
    # Stockfish on sampled particle boards, 0.7 * mean + 0.3 * worst (bot/agents/stockfish_agent.py).
    "sf_top8": partial(StockfishAgent, sf_top_k=8, misty_share=0.5),
    "sf_all": partial(StockfishAgent, sf_top_k=None, misty_share=0.3, sf_nodes=300),
    # Dec 8 (experimental): Misty's exact Rust belief + sf_all scoring + v8 book + known-board search.
    "misty_sf": MistySfAgent,
    "misty_sf_nobook": partial(MistySfAgent, book=False),
    # v2: spend the unused clock (up to 96 boards, 500 nodes, 70% of the budget), king safety
    # first (king_first), and a heavier worst-case weight for queen and rook moves.
    "misty_sf_v2": partial(MistySfAgent, sf_boards=96, sf_nodes=500, spend=0.7, king_first=True,
                           heavy_w_mean=0.5),
    # v3: v2 plus the jittered belief repair (misty_sf_agent.REPAIR_TARGET) and deeper evals
    # when few boards remain (max_nodes 4000).
    "misty_sf_v3": partial(MistySfAgent, sf_boards=96, sf_nodes=500, spend=0.7, king_first=True,
                           heavy_w_mean=0.5, max_nodes=4000, repair_target=400),
    # Dec 8 ablation (AJ): misty_sf + the won-ending fix ("mate": raw-score / mate-distance
    # tie-break, no repeated placement when ahead, 50-move guard, Stockfish full-search candidates
    # scored deep once every board is a clear win), each with ONE change from v2/v3, then all.
    "msf_mate": partial(MistySfAgent, tiebreak=True, convert=True),
    # (b) spend the clock: 96 boards x 500 nodes, 90% of the budget; worst case = mean of the
    # worst 1/32 of boards so more boards do not make the score more pessimistic.
    "msf_clock": partial(MistySfAgent, tiebreak=True, convert=True, sf_boards=96, sf_nodes=500,
                         spend=0.9, worst_frac=1 / 32),
    # (c) king safety first (v2's king_first).
    "msf_king": partial(MistySfAgent, tiebreak=True, convert=True, king_first=True),
    # (d) cautious queen / rook moves (worst-case weight 0.5 instead of 0.3).
    "msf_heavy": partial(MistySfAgent, tiebreak=True, convert=True, heavy_w_mean=0.5),
    # (e) v3's jittered belief repair (~400 varied boards when P empties).
    "msf_repair": partial(MistySfAgent, tiebreak=True, convert=True, repair_target=400),
    # (f) deeper evals when few boards remain (max_nodes 4000 instead of 2000).
    "msf_deep": partial(MistySfAgent, tiebreak=True, convert=True, max_nodes=4000),
    # (h) the round-robin's best singles together: king safety, clock, deeper evals (+ mate fix).
    "msf_kcd": partial(MistySfAgent, tiebreak=True, convert=True, king_first=True, sf_boards=96,
                       sf_nodes=500, spend=0.9, worst_frac=1 / 32, max_nodes=4000, wide_veto=True),
    # msf_kcd follow-ups (Dec 8, after heavy / repair / mate-only were dropped):
    # bigger clock: budget (remaining - 10) / 25 + 1.6 s, cap 6.5 s (about 4 to 6 s a move early),
    # all of it spent, up to 160 boards x 700 nodes.
    "msf_kcd_clock2": partial(MistySfAgent, tiebreak=True, convert=True, king_first=True, sf_boards=160,
                              sf_nodes=700, spend=1.0, worst_frac=1 / 32, max_nodes=4000, wide_veto=True,
                              moves_to_go=25.0, max_move_s=6.5),
    # clock + deep without king-first: does king-first still help once the clock is spent?
    "msf_cd": partial(MistySfAgent, tiebreak=True, convert=True, sf_boards=96, sf_nodes=500, spend=0.9,
                      worst_frac=1 / 32, max_nodes=4000, wide_veto=True),
    # Dec 8 overnight variants of msf_cd (ADR 0056), one change each:
    # deepen: time left after all sampled boards are scored re-scores the top 6 moves at 2x nodes.
    "msf_cd_deepen": partial(MistySfAgent, tiebreak=True, convert=True, sf_boards=96, sf_nodes=500,
                             spend=0.9, worst_frac=1 / 32, max_nodes=4000, wide_veto=True, deepen=True),
    # fog: -0.1 x share of boards where the enemy then has a check we would not see.
    "msf_cd_fog": partial(MistySfAgent, tiebreak=True, convert=True, sf_boards=96, sf_nodes=500,
                          spend=0.9, worst_frac=1 / 32, max_nodes=4000, wide_veto=True, fog_check=0.1),
    # cap1m: belief cap 1,000,000 boards instead of 200,000 (true board dropped less often).
    "msf_cd_cap1m": partial(MistySfAgent, tiebreak=True, convert=True, sf_boards=96, sf_nodes=500,
                            spend=0.9, worst_frac=1 / 32, max_nodes=4000, wide_veto=True,
                            p_max_size=1_000_000),
    # hedge: once the cap has fired and under 64 boards remain, add 2 one-move-off copies per board.
    "msf_cd_hedge": partial(MistySfAgent, tiebreak=True, convert=True, sf_boards=96, sf_nodes=500,
                            spend=0.9, worst_frac=1 / 32, max_nodes=4000, wide_veto=True, hedge=2),
    # prior: score on boards drawn from P weighted by where hidden pieces stand in public arena games.
    "msf_cd_prior": partial(MistySfAgent, tiebreak=True, convert=True, sf_boards=96, sf_nodes=500,
                            spend=0.9, worst_frac=1 / 32, max_nodes=4000, wide_veto=True, prior_beta=0.5),
    # fog weight sweep (quiz first): 0.25 and 0.5, and fog 0.25 over all moves' top 12 on 48 boards.
    "msf_cd_fog25": partial(MistySfAgent, tiebreak=True, convert=True, sf_boards=96, sf_nodes=500,
                            spend=0.9, worst_frac=1 / 32, max_nodes=4000, wide_veto=True, fog_check=0.25),
    "msf_cd_fog50": partial(MistySfAgent, tiebreak=True, convert=True, sf_boards=96, sf_nodes=500,
                            spend=0.9, worst_frac=1 / 32, max_nodes=4000, wide_veto=True, fog_check=0.5),
    "msf_cd_fog25w": partial(MistySfAgent, tiebreak=True, convert=True, sf_boards=96, sf_nodes=500,
                             spend=0.9, worst_frac=1 / 32, max_nodes=4000, wide_veto=True, fog_check=0.25,
                             fog_top=12, fog_boards=48),
    # veto4k: wide_veto's king check also on 4096 boards (top 8 of the 512-board-safest moves).
    "msf_cd_veto4k": partial(MistySfAgent, tiebreak=True, convert=True, sf_boards=96, sf_nodes=500,
                             spend=0.9, worst_frac=1 / 32, max_nodes=4000, wide_veto=True, veto_boards=4096),
    # Dec 8 morning candidate (ADRs 0055-0057): msf_cd + book king check on 2000 boards + 1M belief cap
    # (the two wave-1 variants that scored above 0.5 vs msf_cd); every msf agent now also has the
    # no-engine fixes (engine restart, capture-aware material fallback).
    "msf_cd_bc": partial(MistySfAgent, tiebreak=True, convert=True, sf_boards=96, sf_nodes=500,
                         spend=0.9, worst_frac=1 / 32, max_nodes=4000, wide_veto=True,
                         book_king_boards=2000, p_max_size=1_000_000),
    # msf_cd_bc + learned opponent-position model, stage 1 (ADR 0058): 64 of the 96 Stockfish boards are
    # the boards the linear model (trained on arena replays) rates most likely after scanning all of P.
    "msf_om1": partial(MistySfAgent, tiebreak=True, convert=True, sf_boards=96, sf_nodes=500,
                       spend=0.9, worst_frac=1 / 32, max_nodes=4000, wide_veto=True,
                       book_king_boards=2000, p_max_size=1_000_000, om=True),
    # Model-backed king check (ADR 0062): king-safety checks also on the model's top om_king boards.
    "msf_bc_ok500": partial(MistySfAgent, tiebreak=True, convert=True, sf_boards=96, sf_nodes=500,
                       spend=0.9, worst_frac=1 / 32, max_nodes=4000, wide_veto=True,
                       book_king_boards=2000, p_max_size=1_000_000, om=True, om_king=500, om_top=0),
    "msf_bc_ok2000": partial(MistySfAgent, tiebreak=True, convert=True, sf_boards=96, sf_nodes=500,
                       spend=0.9, worst_frac=1 / 32, max_nodes=4000, wide_veto=True,
                       book_king_boards=2000, p_max_size=1_000_000, om=True, om_king=2000, om_top=0),
    "msf_om1_ok2000": partial(MistySfAgent, tiebreak=True, convert=True, sf_boards=96, sf_nodes=500,
                       spend=0.9, worst_frac=1 / 32, max_nodes=4000, wide_veto=True,
                       book_king_boards=2000, p_max_size=1_000_000, om=True, om_king=2000),
    "msf_bc_soft": partial(MistySfAgent, tiebreak=True, convert=True, sf_boards=96, sf_nodes=500,
                       spend=0.9, worst_frac=1 / 32, max_nodes=4000, wide_veto=True,
                       book_king_boards=2000, p_max_size=1_000_000, om=True, om_top=0, om_king=0, veto_soft=4.0),
    "msf_bc_soft_ok2000": partial(MistySfAgent, tiebreak=True, convert=True, sf_boards=96, sf_nodes=500,
                       spend=0.9, worst_frac=1 / 32, max_nodes=4000, wide_veto=True,
                       book_king_boards=2000, p_max_size=1_000_000, om=True, om_top=0, om_king=2000, veto_soft=4.0),
    # Fast-path arena candidate (ADR 0062): msf_om1 (model picks 64 of 96 Stockfish boards) + soft king
    # veto (scale 4) + king checks also on the model's top 2,000 boards.
    "msf_om2": partial(MistySfAgent, tiebreak=True, convert=True, sf_boards=96, sf_nodes=500,
                       spend=0.9, worst_frac=1 / 32, max_nodes=4000, wide_veto=True,
                       book_king_boards=2000, p_max_size=1_000_000, om=True, om_king=2000, veto_soft=4.0),
    # v14 candidate (ADR 0063): msf_om1 + model king check + hard king veto that never forces a move
    # into a visible attacker; every msf agent now scores castling under the arena rule (FowRulesBoard).
    "msf_om4": partial(MistySfAgent, tiebreak=True, convert=True, sf_boards=96, sf_nodes=500,
                       spend=0.9, worst_frac=1 / 32, max_nodes=4000, wide_veto=True,
                       book_king_boards=2000, p_max_size=1_000_000, om=True, om_king=2000, veto_visible=True),
    # msf_om4 + two-move king check on 256 boards (ADR 0063 addendum).
    "msf_om6": partial(MistySfAgent, tiebreak=True, convert=True, sf_boards=96, sf_nodes=500,
                       spend=0.9, worst_frac=1 / 32, max_nodes=4000, wide_veto=True,
                       book_king_boards=2000, p_max_size=1_000_000, om=True, om_king=2000, veto_visible=True,
                       king2=256),
    # v14 + model-ranked belief trim, 80/20 by score / random (ADR 0066).
    "msf_om2t": partial(MistySfAgent, tiebreak=True, convert=True, sf_boards=96, sf_nodes=500,
                       spend=0.9, worst_frac=1 / 32, max_nodes=4000, wide_veto=True,
                       book_king_boards=2000, p_max_size=1_000_000, om=True, om_king=2000, veto_soft=4.0,
                       trim_model=0.8),
    # v15 (80/20 model trim) + low-clock guard (ADR 0068): no model trim under 90 s, P shrunk to 200k under 60 s.
    "msf_om2tg": partial(MistySfAgent, tiebreak=True, convert=True, sf_boards=96, sf_nodes=500,
                       spend=0.9, worst_frac=1 / 32, max_nodes=4000, wide_veto=True,
                       book_king_boards=2000, p_max_size=1_000_000, om=True, om_king=2000, veto_soft=4.0,
                       trim_model=0.8, guard_clock=90.0, guard_small_clock=60.0),
    # v17 candidate (ADR 0072): v16 + A/B blend key 0.25 mean + 0.25 prob-weighted mean + 0.5 prob-weighted
    # CVaR 10% - 0.05 x hang share (512 uniform) x net pawns lost; soft king veto, book, guard unchanged.
    "msf_om2tg_blend": partial(MistySfAgent, tiebreak=True, convert=True, sf_boards=96, sf_nodes=500,
                       spend=0.9, worst_frac=1 / 32, max_nodes=4000, wide_veto=True,
                       book_king_boards=2000, p_max_size=1_000_000, om=True, om_king=2000, veto_soft=4.0,
                       trim_model=0.8, guard_clock=90.0, guard_small_clock=60.0,
                       blend=(0.25, 0.25, 0.5, 0.05)),
    # v16 + learned move scorer (LightGBM trees, ADR 0071) in place of the 0.7/0.3 key; soft king veto kept.
    "msf_om2tg_ms": partial(MistySfAgent, tiebreak=True, convert=True, sf_boards=96, sf_nodes=500,
                       spend=0.9, worst_frac=1 / 32, max_nodes=4000, wide_veto=True,
                       book_king_boards=2000, p_max_size=1_000_000, om=True, om_king=2000, veto_soft=4.0,
                       trim_model=0.8, guard_clock=90.0, guard_small_clock=60.0,
                       move_scorer=True),
    # v16 + tail-heavier split (0.5 mean / 0.5 worst 10 boards) + soft hanging penalty 0.05 per net pawn (ADR 0070).
    "msf_om2tg_hang": partial(MistySfAgent, tiebreak=True, convert=True, sf_boards=96, sf_nodes=500,
                       spend=0.9, worst_frac=1 / 32, max_nodes=4000, wide_veto=True,
                       book_king_boards=2000, p_max_size=1_000_000, om=True, om_king=2000, veto_soft=4.0,
                       trim_model=0.8, guard_clock=90.0, guard_small_clock=60.0,
                       w_mean=0.5, worst_k=10, hang_pawn=0.05),
    # v14 + model-ranked belief trim, 60/40 by score / random (ADR 0066).
    "msf_om2t6": partial(MistySfAgent, tiebreak=True, convert=True, sf_boards=96, sf_nodes=500,
                       spend=0.9, worst_frac=1 / 32, max_nodes=4000, wide_veto=True,
                       book_king_boards=2000, p_max_size=1_000_000, om=True, om_king=2000, veto_soft=4.0,
                       trim_model=0.6),
    # v14 + model-ranked belief trim, 100/0 by score / random (ADR 0066).
    "msf_om2t10": partial(MistySfAgent, tiebreak=True, convert=True, sf_boards=96, sf_nodes=500,
                       spend=0.9, worst_frac=1 / 32, max_nodes=4000, wide_veto=True,
                       book_king_boards=2000, p_max_size=1_000_000, om=True, om_king=2000, veto_soft=4.0,
                       trim_model=1.0),
    # Board-selection experiment (ADR 0061): 96 Stockfish boards = top / model-sampled / uniform.
    "om_t64_u32": partial(MistySfAgent, tiebreak=True, convert=True, sf_boards=96, sf_nodes=500,
                       spend=0.9, worst_frac=1 / 32, max_nodes=4000, wide_veto=True,
                       book_king_boards=2000, p_max_size=1_000_000, om=True, om_top=64, om_model=0),
    "om_t96": partial(MistySfAgent, tiebreak=True, convert=True, sf_boards=96, sf_nodes=500,
                       spend=0.9, worst_frac=1 / 32, max_nodes=4000, wide_veto=True,
                       book_king_boards=2000, p_max_size=1_000_000, om=True, om_top=96, om_model=0),
    "om_m96": partial(MistySfAgent, tiebreak=True, convert=True, sf_boards=96, sf_nodes=500,
                       spend=0.9, worst_frac=1 / 32, max_nodes=4000, wide_veto=True,
                       book_king_boards=2000, p_max_size=1_000_000, om=True, om_top=0, om_model=96),
    "om_t32_m64": partial(MistySfAgent, tiebreak=True, convert=True, sf_boards=96, sf_nodes=500,
                       spend=0.9, worst_frac=1 / 32, max_nodes=4000, wide_veto=True,
                       book_king_boards=2000, p_max_size=1_000_000, om=True, om_top=32, om_model=64),
    "om_t32_u64": partial(MistySfAgent, tiebreak=True, convert=True, sf_boards=96, sf_nodes=500,
                       spend=0.9, worst_frac=1 / 32, max_nodes=4000, wide_veto=True,
                       book_king_boards=2000, p_max_size=1_000_000, om=True, om_top=32, om_model=0),
    "om_t64_m32": partial(MistySfAgent, tiebreak=True, convert=True, sf_boards=96, sf_nodes=500,
                       spend=0.9, worst_frac=1 / 32, max_nodes=4000, wide_veto=True,
                       book_king_boards=2000, p_max_size=1_000_000, om=True, om_top=64, om_model=32),
    "om_t32_m32_u32": partial(MistySfAgent, tiebreak=True, convert=True, sf_boards=96, sf_nodes=500,
                       spend=0.9, worst_frac=1 / 32, max_nodes=4000, wide_veto=True,
                       book_king_boards=2000, p_max_size=1_000_000, om=True, om_top=32, om_model=32),
    # tilt: draw scored boards with weight exp(tilt x hidden threat to our king zone / pieces).
    "msf_cd_tilt05": partial(MistySfAgent, tiebreak=True, convert=True, sf_boards=96, sf_nodes=500,
                             spend=0.9, worst_frac=1 / 32, max_nodes=4000, wide_veto=True, tilt=0.5),
    "msf_cd_tilt1": partial(MistySfAgent, tiebreak=True, convert=True, sf_boards=96, sf_nodes=500,
                            spend=0.9, worst_frac=1 / 32, max_nodes=4000, wide_veto=True, tilt=1.0),
    # msf_cd + book king check on up to 2000 belief boards (the 32-board sample missed a hidden
    # Qa5 and lost at ply 7 on the arena, game 9ltddqm7).
    "msf_cd_book": partial(MistySfAgent, tiebreak=True, convert=True, sf_boards=96, sf_nodes=500, spend=0.9,
                           worst_frac=1 / 32, max_nodes=4000, wide_veto=True, book_king_boards=2000),
    # msf_cd + real time management: base (remaining - 20) / expected moves left + increment,
    # x0.3 forced, up to x2 critical, up to 3x (ceiling 12 s) while the top two moves are close;
    # extra time buys boards (up to 256) and nodes (x1 to x2.5).
    "msf_cd_tm": partial(MistySfAgent, tiebreak=True, convert=True, sf_boards=256, sf_nodes=500,
                         worst_frac=1 / 32, max_nodes=4000, wide_veto=True, tm=True),
    # Deep vs wide at msf_cd_tm's time: 32 boards x 4000 nodes (x1 to x2.5 with time), 1 or 2
    # Stockfish threads (2 threads: 1.5x faster at 4000 nodes on 2 pinned cores, slower at 500).
    "msf_cd_deepnodes": partial(MistySfAgent, tiebreak=True, convert=True, sf_boards=32, sf_nodes=4000,
                                worst_frac=1 / 32, max_nodes=8000, wide_veto=True, tm=True),
    "msf_cd_deepnodes_2t": partial(MistySfAgent, tiebreak=True, convert=True, sf_boards=32,
                                   sf_nodes=4000, worst_frac=1 / 32, max_nodes=8000, wide_veto=True,
                                   tm=True, sf_threads=2),
    # Dec 8 hybrid (design doc "Obscuro proposes, msf verifies"; bot/agents/hybrid_agent.py):
    # shared Misty belief (200k bottom-K cap + repair), Obscuro's top 3 + msf_cd's best rescored
    # deeper, msf's own move only if better by the margin, 512-board king veto, msf conversion.
    "hybrid_v1": HybridAgent,
    "hybrid_v1_m10": partial(HybridAgent, margin=0.10),
    # boards vs nodes at kcd's time: twice the boards (192) at half the nodes (250).
    "msf_kcd_wide": partial(MistySfAgent, tiebreak=True, convert=True, king_first=True, sf_boards=192,
                            sf_nodes=250, spend=0.9, worst_frac=1 / 32, max_nodes=4000, wide_veto=True),
    # msf_kcd + fog-of-war endings (2026 paper: KR vs K is not a forced win in FoW, KQ / KRR vs K are):
    # underpromotions score 0.3, reaching K+R vs bare K scores 0.6 instead of Stockfish's mate.
    "msf_kcd2": partial(MistySfAgent, tiebreak=True, convert=True, king_first=True, sf_boards=96,
                        sf_nodes=500, spend=0.9, worst_frac=1 / 32, max_nodes=4000, wide_veto=True,
                        fog_endings=True),
    # (g) everything above together.
    "msf_all": partial(MistySfAgent, tiebreak=True, convert=True, sf_boards=96, sf_nodes=500,
                       spend=0.9, worst_frac=1 / 32, king_first=True, heavy_w_mean=0.5,
                       repair_target=400, max_nodes=4000),
    "misty_clock_arena": partial(MistyAgent, use_profile=False, clock_target=0.40,
                                 coverage_priority=True, depth_priority=True),
}
