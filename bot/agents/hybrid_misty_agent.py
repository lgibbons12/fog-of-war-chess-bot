"""Experimental hybrid: Misty's search behind our worst-case king filter (Dec 7 overnight test).

Not a step deliverable; registered only for local experiments (see the hybrid
design plan and the Proposed ADR). Three switches on top of ``MistyAgent``:

- ``guard`` (always on here): before Misty searches, keep only the moves our
  ``PossibilityTracker`` says leave the king with no possible attacker
  (``king_safety(...).exposed`` empty), when at least one exists. Otherwise
  keep Misty's own roots. This is JJ's "conservative" filter
  (``harness/misty_guard_test.py::defend``) moved before the search, so it
  also covers Misty's no-belief fallback (which plays ``roots[0]``).
- ``prefilter``: if more than ``keep`` roots remain, always keep captures,
  king moves, and moves of a piece that a visible or possible enemy piece
  attacks; fill the rest with the ``keep`` best other roots by the β=10
  feature prior. Order follows Misty's original root order.
- ``refill``: when Misty's board list has fewer than ``refill_below`` worlds
  (including empty), top it up with up to ``refill_max`` distinct particle
  boards, so Misty never drops to its observation-only fallback while the
  particle tracker has boards.
- ``rewind`` (k > 0): use ``RewindTracker`` (replay from up to k older snapshots within
  ``rewind_budget`` seconds before a full rebuild).
- ``history_rebuild``: use ``RecoveryTracker(history=True)``: after a failed step-back,
  rebuild from the possibility supports with history weights and forced squares
  (Dec 7 rebuild study) instead of uniformly.
- ``topup``: as ``history_rebuild`` plus the learned placement table, and top the
  particle set back up to ``n`` (fresh boards share 20% of the mass) whenever it
  drops below 32 boards, not only when it empties.
- ``cautious``: for ``caution_moves`` of our moves after a full rebuild, use
  ``caution_lam`` in the rerank and, when no move is fully clean, keep only the roots
  with the fewest possible king attackers. ``caution_heavy_risk`` (if set) also drops
  Q/R captures of a cheaper piece guarded on more than that weight while cautious;
  ``caution_thin`` > 0 also makes the agent cautious while it has fewer boards than that.
- ``deep`` (Dec 7 evening, experimental): replace Misty's PCFR+ search with
  ``bot.deep_search`` (alpha-beta with quiescence on each sampled board, a reply
  blend of the opponent's best few replies and the learned reply model, a cheap
  static-exchange prune, iterative deepening to a deadline), on two processes when
  ``deep_parallel`` (``bot.deep_worker``), with its own move budget
  (``deep_budget``: more time in the middlegame and in tactical positions).
- ``book`` (Dec 7 night, experimental): play a short opening line (``bot.opening_book``)
  while it stays safe; see ``_book_filter`` for the exit rules. Off by default; when on,
  one extra ``random.Random`` is seeded from ``self.rng`` after every other draw.
- ``rerank``: after search, take Misty's top ``top_k`` roots by its own
  score whose one-ply mean is within ``margin`` of the best and whose score
  is within ``margin`` too; choose the one minimizing
  ``lam * p_loss - beta * prior`` (``p_loss`` from a 64-particle tracker;
  material units of 10 x piece value). Ties keep Misty's order.

Arena-loss fixes (Dec 7 afternoon test; each is a separate switch, all off by default;
"the boards" below are the particle tracker's weighted boards, which are current at
decision time, unlike Misty's list, which is only updated after the filter runs):

- ``heavy_guard`` (fix 2): drop queen or rook captures of a cheaper piece when the
  target square is attacked by an enemy piece after the move in more than
  ``heavy_risk`` of the boards' weight.
- ``risk_pick`` (fix 3): when the guard finds no fully clean move, keep only the roots
  whose king-loss probability over the boards is within ``risk_slack`` of the lowest.
- ``king_calm`` (fix 4): unless the king is under threat (a visible attacker, or more
  than ``threat_level`` of the boards' weight has our king attacked now), drop
  non-castling king moves and moves of a piece that shields the king from a hidden
  square or a visible enemy slider. Captures of a visible piece count as a reason.
- ``spend_clock`` (fix 5): own move budget, about 2.5 to 3 s in the middlegame and up
  to 4.5 s under threat, with a 15 s reserve and fast play below 20 s. Pair it with a
  larger ``max_expansions`` and ``search_worlds`` (registry) so search can use the time.
- ``random_ties`` (fix 6): break Misty's root-ranking ties with a seeded random key
  instead of alphabetical move text.

Each filter only removes roots when at least one root is left.

Invariants: sees only observations and its clock; the extra trackers have
their own ``random.Random`` seeded once from ``self.rng`` after MistyAgent's
own draws, and draw nothing from ``self.rng`` afterwards; any exception in the
extra components (outside strict mode) switches that component off for the
rest of the game and Misty plays on.
"""
from __future__ import annotations

from collections import Counter
import dataclasses
import math
import random
import sys
import time
import traceback

import chess

from bot.agents.misty_agent import MistyAgent
from bot.misty_belief import _World
from bot.move_prior import FeaturePrior
from bot import diag as diag_module
from bot.particles import MODELS, ParticleTracker
from bot.rebuild_prior import RebuildPrior
from bot.possibility import PossibilityTracker
from bot.recovery_particles import RecoveryTracker
from bot.rewind_particles import RewindTracker
from bot.opening_book import OpeningBook
from bot import deep_search
from bot.hidden_danger import hidden_danger as hidden_danger_of, king_lookahead, square_probabilities
from bot.deep_worker import SearchHelper
from bot.misty_search import SearchResult
from bot.safety import VALUES, apply_move, attackers_of, king_safety
from referee import position_key

def deep_budget(remaining: float, increment: float, ply: int, phase: str, *, tactical: bool) -> float:
    """Seconds for one move with the deep search (whole decision, belief update included).

    Target by phase: 0.8 s for our first 4 moves, 1.5 s in the rest of the opening, 3 s in
    the middlegame, 2 s in the endgame; x1.6 in tactical positions (cap 5 s). Paced by the
    clock: never more than 0.9 x increment + (remaining - 20 s) / 30, so the bank shrinks
    gently and settles near the 20 s reserve in very long games; below 15 s, 0.2 s or less.
    """
    reserve = 20.0
    if remaining < 15.0:
        return max(0.0, min(0.2, 0.03 * remaining))
    if phase == "opening":
        target = 0.8 if ply < 8 else 1.5
    elif phase == "endgame":
        target = 2.0
    else:
        target = 3.0
    if tactical and ply >= 8:
        target = min(5.0, target * 1.6)
    paced = 0.9 * increment + max(0.0, remaining - reserve) / 30.0
    return max(0.05, min(target, paced, remaining - 10.0))


# Below this many seconds the particle tracker is switched off (same as ParticleAgent).
TIME_GUARD_SECONDS = 20.0


class HybridMistyAgent(MistyAgent):
    """MistyAgent with a pre-search king filter and optional prior pre-filter or post-search rerank."""

    def __init__(self, side: chess.Color, base: float, increment: float, seed: int | None,
                 strict: bool = False, *, prefilter: bool = False, rerank: bool = False,
                 refill: bool = False, refill_below: int = 8, refill_max: int = 64,
                 keep: int = 12, top_k: int = 3, margin: float = 0.2, score_margin: float = 0.5, lam: float = 100.0,
                 beta: float = 10.0, n: int = 64,
                 heavy_guard: bool = False, heavy_risk: float = 0.25,
                 risk_pick: bool = False, risk_slack: float = 0.02,
                 king_calm: bool = False, threat_level: float = 0.05,
                 spend_clock: bool = False, random_ties: bool = False,
                 rewind: int = 0, rewind_budget: float = 1.0, history_rebuild: bool = False, topup: bool = False,
                 cautious: bool = False, caution_moves: int = 8, caution_lam: float = 300.0,
                 diag: bool = False,
                 caution_heavy_risk: float | None = None, caution_thin: int = 0,
                 rebuild_prior: bool = False, deep: bool = False,
                 deep_parallel: bool = True, hidden_danger: float = 0.0,
                 king_look: float = 0.0, book: bool = False, book_hang: float = 0.25,
                 book_loss: float = 0.02, **misty_kwargs):
        self.random_ties = random_ties
        self.tie_rng: random.Random | None = None
        super().__init__(side, base, increment, seed, strict, **misty_kwargs)
        self.heavy_guard = heavy_guard
        self.heavy_risk = heavy_risk
        self.risk_pick = risk_pick
        self.risk_slack = risk_slack
        self.king_calm = king_calm
        self.threat_level = threat_level
        self.spend_clock = spend_clock
        self.danger = False
        self.deep = deep
        self.tactical_now = False
        self.helper = None
        if deep and deep_parallel:
            try:
                self.helper = SearchHelper()
            except Exception:
                if strict:
                    raise
                self.helper = None
        self.prefilter = prefilter
        self.rerank = rerank
        self.hidden_danger = hidden_danger
        self.king_look = king_look
        self.refill = refill
        self.refill_below = refill_below
        self.refill_max = refill_max
        self.refills = 0
        self.cautious = cautious
        self.caution_moves = caution_moves
        self.caution_lam = caution_lam
        self.caution_heavy_risk = caution_heavy_risk
        self.caution_thin = caution_thin
        self.caution_left = 0
        self.cautious_now = False
        self._last_rebuilds = 0
        self.keep = keep
        self.top_k = top_k
        self.margin = margin
        self.score_margin = score_margin
        self.lam = lam
        self.beta = beta
        self.possibility: PossibilityTracker | None = PossibilityTracker(side, strict=strict)
        self.prior: FeaturePrior | None = FeaturePrior(side) if (prefilter or rerank) else None
        extra_rng = random.Random(self.rng.getrandbits(64))
        prior_table = RebuildPrior() if rebuild_prior else None
        self.particles: ParticleTracker | None = (
            (RecoveryTracker(side, n, MODELS["uniform"](), extra_rng, strict=strict, history=True, move_p=0.02,
                             budget=1.0, learned=topup, topup=topup) if (history_rebuild or topup) else
             RewindTracker(side, n, MODELS["uniform"](), extra_rng, strict=strict, recovery="reexpand",
                           k=rewind, budget=rewind_budget, rebuild_prior=prior_table) if rewind else
             ParticleTracker(side, n, MODELS["uniform"](), extra_rng, strict=strict, recovery="reexpand",
                             rebuild_prior=prior_table))
            if (rerank or refill or heavy_guard or risk_pick or king_calm) else None)
        if random_ties:
            self.tie_rng = random.Random(self.rng.getrandbits(64))
        self.book: OpeningBook | None = None
        self.book_hang = book_hang
        self.book_loss = book_loss
        self._book_own = 16
        if book:
            self.book = OpeningBook(side, random.Random(self.rng.getrandbits(64)))
        self._reset_stats()
        self.off: list[str] = []
        self.diag = diag                     # stderr diagnostics (bot/diag.py), read-only
        self.probe = diag_module.ObservationProbe(side) if diag else None
        if diag:
            diag_module.emit("DIAGV", [f"v={diag_module.VERSION}", "agent=hybrid",
                                       f"side={'w' if side else 'b'}"])

    def _reset_stats(self) -> None:
        self.stats = {"guard_applied": False, "guard_dropped": 0, "prefilter_dropped": 0,
                      "rerank_changed": False, "rerank_candidates": 0, "no_clean": False,
                      "heavy_dropped": 0, "risk_dropped": 0, "risk_min": None, "calm_dropped": 0,
                      "king_threat": None, "refilled": 0, "danger_played": None, "danger_changed": False}

    # ----- component bookkeeping -------------------------------------------------------------

    def _component_failed(self, name: str, off: object = None) -> None:
        """Switch one extra component off for the rest of the game (re-raise in strict mode).

        ``off`` is the value that means "disabled" for that attribute. Object components use
        None; numeric weights must pass 0.0, because code that compares them with numbers
        (``self.hidden_danger <= 0.0``) would raise on None every move from then on.
        """
        if self.strict:
            raise
        traceback.print_exc(file=sys.stderr)
        print(f"hybrid: {name} off at ply {self.ply}", file=sys.stderr, flush=True)
        setattr(self, name, off)
        self.off.append(name)

    def observe(self, obs: str) -> None:
        super().observe(obs)
        if self.possibility is not None:
            try:
                self.possibility.on_observation(obs, self.ply, self.last_move, self.tracker.previous)
            except Exception:
                self._component_failed("possibility")
        if self.prior is not None:
            try:
                self.prior.observe(obs)
            except Exception:
                self._component_failed("prior")
        if self.particles is not None:
            if self.probe is not None:
                self.probe.before(self.particles, obs, self.ply)
            try:
                self.particles.on_observation(obs, self.ply, self.last_move, self.possibility,
                                              self.tracker.rights)
                if self.probe is not None:
                    self.probe.after(self.particles, obs, self.ply)
            except Exception:
                self._component_failed("particles")

    def _select(self, remaining: float) -> chess.Move:
        if isinstance(self.particles, RecoveryTracker):
            self.particles.clock = remaining
        self._reset_stats()
        self.danger = False
        if self.cautious and self.particles is not None:
            # Extra caution for ``caution_moves`` of our moves after a full rebuild of the boards.
            rebuilds = self.particles.regenerations
            self.caution_left = self.caution_moves if rebuilds > self._last_rebuilds else max(0, self.caution_left - 1)
            self._last_rebuilds = rebuilds
            self.cautious_now = self.caution_left > 0
            if not self.cautious_now and self.caution_thin:
                # Also cautious while the boards are thin (fewer than caution_thin particles).
                try:
                    self.cautious_now = len(self.particles.particles()) < self.caution_thin
                except Exception:
                    self._component_failed("particles")
        else:
            self.cautious_now = False
        self.stats["cautious"] = self.cautious_now
        if self.particles is not None and remaining < TIME_GUARD_SECONDS:
            print(f"hybrid: particles off at ply {self.ply}: time_guard", file=sys.stderr, flush=True)
            self.particles = None
            self.off.append("particles")
        move = super()._select(remaining)
        if self.diag:
            self._print_diag(remaining, move)
        return move

    def _print_diag(self, remaining: float, move: chess.Move) -> None:
        """One ``HDIAG`` line per decision (see bot/diag.py and scripts/parse_diag.py). Never raises.

        Read-only apart from wall time (~1 ms for p_loss of the played move, after it is chosen).
        """
        try:
            d = self.last_decision or {}
            tracker = self.particles
            n, top, ent = diag_module.particle_health(tracker)
            p_loss = -1.0
            if tracker is not None and tracker.available:
                p_loss = tracker.loss_probability(move) or 0.0
            fields = [
                f"p={self.ply}", f"m={move.uci()}", f"L={d.get('legal_moves', -1)}",
                f"R={d.get('search_roots', -1)}", f"w={d.get('belief_worlds', -1)}",
                f"bd={int(bool(d.get('belief_depleted')))}", f"rf={d.get('refilled', 0)}",
                f"rft={self.refills}", f"gd={d.get('guard_dropped', 0)}",
                f"rc={int(bool(d.get('rerank_changed')))}",
                f"n={n}", f"t={top:.3f}", f"H={ent:.2f}",
                f"d={getattr(tracker, 'depletions', -1)}", f"x={getattr(tracker, 'reexpansions', -1)}",
                f"g={getattr(tracker, 'regenerations', -1)}", f"pl={p_loss:.3f}",
                f"sd={d.get('search_depth', 0)}", f"se={d.get('search_expansions', 0)}",
                f"bud={1000 * d.get('budget_seconds', 0):.0f}",
                f"dt={1000 * d.get('decision_seconds', 0):.0f}", f"c={remaining:.1f}",
            ]
            if self.off:
                fields.append("off=" + ",".join(self.off))
            diag_module.emit("HDIAG", fields)
        except Exception:
            pass

    # ----- hooks ------------------------------------------------------------------------------

    def _update_belief(self, deadline: float) -> bool:
        """Misty's update, then (with ``refill``) top up a thin or empty board list from particles.

        Particle boards agree with the current observation (ParticleTracker invariant), so
        after Misty has processed every queued view they are valid worlds for its search
        and for its exact tracking from here on. Repetition counts restart at 1 (a refilled
        world may misjudge a threefold draw). Highest-weight particles first, deduplicated
        by ``position_key``; no extra randomness.
        """
        timed_out = super()._update_belief(deadline)
        if not self.refill or self.particles is None or self.pending_views:
            return timed_out
        worlds = self.belief._worlds
        if len(worlds) >= self.refill_below:
            return timed_out
        try:
            seen = {position_key(w.board) for w in worlds}
            added = 0
            ranked = sorted(self.particles.particles(), key=lambda p: -p.weight)
            for particle in ranked:
                if len(worlds) >= self.refill_max:
                    break
                board = particle.board
                if board.turn != self.side:
                    continue
                key = position_key(board)
                if key in seen:
                    continue
                seen.add(key)
                worlds.append(_World(board.copy(stack=False), Counter({key: 1})))
                added += 1
            self.belief._reserve = []
            if added:
                self.refills += 1
            self.stats["refilled"] = added
        except Exception:
            self._component_failed("particles")
        return timed_out

    def _prior_scores(self, moves: list[chess.Move]) -> dict[chess.Move, float]:
        """Prior score per move; zeros when the prior is off."""
        if self.prior is None:
            return {move: 0.0 for move in moves}
        try:
            return dict(zip(moves, self.prior.scores(self.tracker.rights, moves)))
        except Exception:
            self._component_failed("prior")
            return {move: 0.0 for move in moves}

    def _filter_roots(self, view: str, moves: list[chess.Move],
                      roots: list[chess.Move]) -> list[chess.Move]:
        """Guard, then (optionally) the prior pre-filter. Never returns an empty list."""
        exposure: dict[chess.Move, int] = {}
        if self.possibility is not None:
            try:
                exposure = {m: len(king_safety(apply_move(view, m, self.side), self.side,
                                               self.possibility).exposed) for m in roots}
                clean = [m for m in roots if exposure[m] == 0]
            except Exception:
                self._component_failed("possibility")
                clean = []
            if clean:
                self.stats["guard_applied"] = len(clean) < len(roots)
                self.stats["guard_dropped"] = len(roots) - len(clean)
                roots = clean
            else:
                self.stats["no_clean"] = True
                if self.cautious_now and exposure:
                    fewest = min(exposure.values())
                    roots = [m for m in roots if exposure[m] == fewest]
                if self.risk_pick:
                    roots = self._risk_filter(roots)
        if self.cautious_now and self.caution_heavy_risk is not None:
            roots = self._heavy_filter(view, roots, self.caution_heavy_risk)
        elif self.heavy_guard:
            roots = self._heavy_filter(view, roots)
        if self.spend_clock and not self.king_calm:
            threat = self._king_threat(view)
            self.stats["king_threat"] = round(threat, 3)
            self.danger = king_safety(list(view), self.side).known_loss or threat > self.threat_level
        if self.book is not None and self.book.open:
            # Before the calm filter on purpose: it drops every move of a piece that shields
            # the king from a hidden square, which in the opening is d- and e-pawn pushes.
            book_move = self._book_filter(view, moves, roots)
            if book_move is not None:
                self.stats["book"] = book_move.uci()
                self.tactical_now = False
                return [book_move]
            self.stats["book_exit"] = self.book.exit_reason
        if self.king_calm:
            roots = self._calm_filter(view, roots)
        if self.prefilter and len(roots) > self.keep:
            forced = [m for m in roots if self._tactical(view, m)]
            others = [m for m in roots if m not in set(forced)]
            scores = self._prior_scores(others)
            best = sorted(others, key=lambda m: (-scores[m], others.index(m)))[: self.keep]
            chosen = set(forced) | set(best)
            kept = [m for m in roots if m in chosen]
            self.stats["prefilter_dropped"] = len(roots) - len(kept)
            roots = kept
        if self.deep:
            self.tactical_now = self._is_tactical(view, moves, roots)
        return roots

    # ----- opening book (Dec 7 night) -------------------------------------------------------

    def record(self, move: chess.Move) -> None:
        super().record(move)
        if self.book is not None:
            self.book.played_move(move)

    def _book_filter(self, view: str, moves: list[chess.Move],
                     roots: list[chess.Move]) -> chess.Move | None:
        """The book's next move if it is still safe to play; otherwise close the book (None).

        Tries the unplayed line moves in order and returns the first safe one. Leaves the
        book (for the rest of the game) when: the next line move is illegal; we lost a
        piece; a visible enemy piece attacks one of our pieces; or no line move is safe. A
        move is unsafe when it is not among the
        filtered roots (guard: some other move leaves the king with no possible attacker
        while this one doesn't, or the calm/heavy filters dropped it); the particles give
        it a king-loss chance above ``book_loss``; or the moved piece lands on a square
        where, on more than ``book_hang`` of the particle weight, an enemy piece attacks it
        and it is either undefended or attacked by a cheaper piece. Never raises: any
        error closes the book. Draws no randomness.
        """
        book = self.book
        try:
            candidates = book.candidates(moves)
            if not candidates:
                return None
            own = str.isupper if self.side else str.islower
            count = sum(1 for c in view if c not in "-?" and own(c))
            if count < self._book_own:
                book.close("lost_piece")
                return None
            for sq, c in enumerate(view):
                if c not in "-?" and own(c) and attackers_of(list(view), sq, self.side)[0]:
                    book.close("visible_threat")
                    return None
            reason = None
            for move in candidates:
                reason = self._book_unsafe(view, move, roots)
                if reason is None:
                    return move
            book.close(reason)
            return None
        except Exception:
            if self.strict:
                raise
            traceback.print_exc(file=sys.stderr)
            book.close("error")
            return None

    def _book_unsafe(self, view: str, move: chess.Move, roots: list[chess.Move]) -> str | None:
        """Why one book move is unsafe now (None if it is safe); see ``_book_filter``."""
        if move not in roots:  # guard (a cleaner move exists) or heavy filter dropped it
            return "filtered"
        if self.possibility is not None:
            if king_safety(apply_move(view, move, self.side), self.side, self.possibility).exposed:
                return "king_exposed"
        if self.particles is not None and self.particles.available:
            if (self.particles.loss_probability(move) or 0.0) > self.book_loss:
                return "p_loss"
            if self._book_hang_weight(view, move) > self.book_hang:
                return "hang"
        return None

    def _book_hang_weight(self, view: str, move: chess.Move) -> float:
        """Particle weight where the moved piece can be taken badly (see ``_book_filter``)."""
        enemy = not self.side
        value = VALUES[view[move.from_square].lower()]
        bad = 0.0
        for particle in self._boards():
            board = particle.board
            board.push(move)
            try:
                to = move.to_square
                attackers = board.attackers(enemy, to)
                if attackers:
                    cheapest = min(VALUES[board.piece_at(a).symbol().lower()] for a in attackers)
                    if cheapest < value or not board.is_attacked_by(self.side, to):
                        bad += particle.weight
            finally:
                board.pop()
        return bad

    # ----- deep search (Dec 7 evening) ------------------------------------------------------

    def _is_tactical(self, view: str, moves: list[chess.Move], roots: list[chess.Move]) -> bool:
        """Visible capture available, king visibly attacked, the guard dropped moves, or we
        lost material since our last move (a piece of ours disappeared)."""
        own = str.isupper if self.side else str.islower
        if king_safety(list(view), self.side).known_loss or self.stats.get("guard_dropped"):
            return True
        for move in roots:
            target = view[move.to_square]
            if target not in "-?" and not own(target):
                return True
        count = sum(1 for c in view if c not in "-?" and own(c))
        lost = getattr(self, "_own_count", count) > count
        self._own_count = count
        return lost

    def _run_search(self, boards, roots: list[chess.Move], deadline: float):
        if not self.deep:
            return super()._run_search(boards, roots, deadline)
        helper = self.helper if (self.helper is not None and self.helper.alive) else None
        try:
            r = deep_search.search(boards, roots, self.side, deadline=deadline, helper=helper)
        except Exception:
            self._component_failed("deep")  # re-raises in strict mode; else Misty's search from now on
            self.deep = False
            self.close()
            return super()._run_search(boards, roots, deadline)
        self.stats.update(deep_depth=r.depth, deep_nodes=r.nodes, deep_pruned=r.pruned,
                          deep_parallel=r.parallel, deep_timed_out=r.timed_out,
                          deep_depth_seconds=[round(t, 3) for t in r.seconds_by_depth])
        return SearchResult(r.move, 0, r.depth, r.boards, r.nodes, r.depth, r.depth, 0, r.timed_out,
                            0, 0, 0, r.root_scores, r.root_means)

    def close(self) -> None:
        if self.helper is not None:
            self.helper.close()
            self.helper = None

    def __del__(self) -> None:
        try:
            self.close()
        except Exception:
            pass

    # ----- arena-loss fixes -------------------------------------------------------------------

    def _boards(self) -> list:
        """Current weighted particle boards (our side to move); empty if unavailable."""
        if self.particles is None:
            return []
        try:
            return self.particles.particles()
        except Exception:
            self._component_failed("particles")
            return []

    def _risk_filter(self, roots: list[chess.Move]) -> list[chess.Move]:
        """Fix 3: keep roots whose king-loss probability is within risk_slack of the lowest."""
        if self.particles is None or len(roots) < 2:
            return roots
        try:
            risks = [self.particles.loss_probability(m) for m in roots]
        except Exception:
            self._component_failed("particles")
            return roots
        if any(r is None for r in risks):
            return roots
        low = min(risks)
        kept = [m for m, r in zip(roots, risks) if r <= low + self.risk_slack]
        self.stats["risk_min"] = round(low, 3)
        self.stats["risk_dropped"] = len(roots) - len(kept)
        return kept

    def _heavy_filter(self, view: str, roots: list[chess.Move],
                      risk: float | None = None) -> list[chess.Move]:
        """Fix 2: drop Q/R captures of a cheaper piece onto squares the boards say are guarded."""
        boards = self._boards()
        if not boards or len(roots) < 2:
            return roots
        enemy = not self.side
        own = str.isupper if self.side else str.islower
        kept = []
        for move in roots:
            piece, target = view[move.from_square], view[move.to_square]
            risky = False
            if (piece.lower() in "qr" and own(piece) and target not in "-?" and not own(target)
                    and VALUES[target.lower()] < VALUES[piece.lower()]):
                guarded = 0.0
                for particle in boards:
                    board = particle.board
                    board.push(move)
                    try:
                        if board.is_attacked_by(enemy, move.to_square):
                            guarded += particle.weight
                    finally:
                        board.pop()
                risky = guarded > (self.heavy_risk if risk is None else risk)
            if not risky:
                kept.append(move)
        if not kept:
            return roots
        self.stats["heavy_dropped"] = len(roots) - len(kept)
        return kept

    def _king_threat(self, view: str) -> float:
        """Weighted fraction of boards in which an enemy piece attacks our king now."""
        boards = self._boards()
        if not boards:
            return 0.0
        king = view.index("K" if self.side else "k")
        enemy = not self.side
        return sum(p.weight for p in boards if p.board.is_attacked_by(enemy, king))

    def _shields(self, view: str) -> dict[int, tuple[int, ...]]:
        """Own pieces that are the first piece on a ray from our king with a hidden square
        or a visible enemy slider of the right kind directly behind them (empty squares
        skipped). Maps the shield square to the squares of its ray between king and threat."""
        own = str.isupper if self.side else str.islower
        king = view.index("K" if self.side else "k")
        kf, kr = chess.square_file(king), chess.square_rank(king)
        shields: dict[int, tuple[int, ...]] = {}
        for df, dr in ((1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (1, -1), (-1, 1), (-1, -1)):
            diagonal = df != 0 and dr != 0
            line: list[int] = []
            shield = None
            f, r = kf + df, kr + dr
            while 0 <= f < 8 and 0 <= r < 8:
                sq = chess.square(f, r)
                c = view[sq]
                line.append(sq)
                if c == "-":
                    pass
                elif shield is None:
                    if not own(c):
                        break
                    shield = sq
                else:
                    if c == "?" or (not own(c) and c.lower() in ("qb" if diagonal else "qr")):
                        shields[shield] = tuple(line)
                    break
                f, r = f + df, r + dr
        return shields

    def _calm_filter(self, view: str, roots: list[chess.Move]) -> list[chess.Move]:
        """Fix 4: no king walks or unshielding moves unless the king is under threat."""
        if len(roots) < 2:
            return roots
        known = king_safety(list(view), self.side).known_loss
        threat = self._king_threat(view)
        self.stats["king_threat"] = round(threat, 3)
        if known or threat > self.threat_level:
            self.danger = True
            return roots
        own = str.isupper if self.side else str.islower
        shields = self._shields(view)
        kept = []
        for move in roots:
            piece, target = view[move.from_square], view[move.to_square]
            if target not in "-?" and not own(target):
                kept.append(move)  # capturing a visible piece is a reason
                continue
            if piece.lower() == "k":
                if abs(chess.square_file(move.from_square) - chess.square_file(move.to_square)) == 2:
                    kept.append(move)  # castling
                continue
            line = shields.get(move.from_square)
            if line is not None and move.to_square not in line:
                continue
            kept.append(move)
        if not kept:
            return roots
        self.stats["calm_dropped"] = len(roots) - len(kept)
        return kept

    def _tie_key(self, move: chess.Move):
        """Fix 6: seeded random tie-break (UCI text otherwise)."""
        if self.random_ties and self.tie_rng is not None:
            return self.tie_rng.random()
        return move.uci()

    def _budget(self, remaining: float, threatened: bool, phase) -> float:
        """With ``deep`` (and not ``spend_clock``): ``deep_budget``. Otherwise fix 5 / Misty's."""
        if self.deep and not self.spend_clock:
            return deep_budget(remaining, self.increment, self.ply, phase,
                               tactical=self.tactical_now or threatened)
        return self._budget_fix5(remaining, threatened, phase)

    def _budget_fix5(self, remaining: float, threatened: bool, phase) -> float:
        """Fix 5: spend about 2.5-3 s a move, up to 4.5 s when the king is under threat; keep a 15 s reserve."""
        if not self.spend_clock:
            return super()._budget(remaining, threatened, phase)
        reserve = 15.0
        if remaining < 20.0:
            return max(0.0, min(0.3, 0.05 * remaining))
        target = 0.8 * self.increment + (remaining - reserve) / 40.0
        if self.ply < 8:
            cap = 1.0
        elif self.danger:
            cap = 4.5
        elif phase == "middlegame":
            cap = 3.0
        else:
            cap = 2.5
        return max(0.0, min(cap, target, remaining - reserve))

    def _tactical(self, view: str, move: chess.Move) -> bool:
        """Captures (visible enemy or en passant), king moves, and moves of a possibly attacked piece."""
        own = str.isupper if self.side else str.islower
        target = view[move.to_square]
        if target not in "-?" and not own(target):
            return True
        piece = view[move.from_square]
        if piece.lower() == "k":
            return True
        if piece.lower() == "p" and chess.square_file(move.from_square) != chess.square_file(move.to_square):
            return True  # pawn capture onto '-': en passant
        known, possible = attackers_of(list(view), move.from_square, self.side, self.possibility)
        return bool(known or possible)

    def _danger_adjust(self, result, roots: list[chess.Move]):
        """Penalize each root for danger from *possible* hidden enemy pieces (bot.hidden_danger).

        Penalty in centipawns: ``hidden_danger`` x 100 x expected material loss of our pieces,
        plus ``king_look`` x P(a hidden piece can give a check we cannot answer next move).
        Scores are on Misty's tanh(cp / 500) scale; the penalty is applied in centipawns and
        mapped back. The search's move is replaced only by a root that is both less dangerous
        and better after the penalty. Returns (scores, move); unchanged when both weights are
        0, without scores, or on any failure.
        """
        scores = result.root_scores
        if ((self.hidden_danger <= 0.0 and self.king_look <= 0.0) or not scores or len(roots) < 2
                or self.possibility is None):
            return scores, result.move
        try:
            view = self.tracker.current
            danger = [0.0] * len(roots)
            if self.hidden_danger > 0.0:
                table = square_probabilities(self.possibility)
                danger = [self.hidden_danger * 100.0 * hidden_danger_of(view, m, self.side, self.possibility, table)
                          for m in roots]
            if self.king_look > 0.0:
                danger = [d + self.king_look * king_lookahead(view, m, self.side, self.possibility)[1]
                          for d, m in zip(danger, roots)]
        except Exception:
            # Both weights are numbers: switch them off with 0.0, never None (see _component_failed).
            self._component_failed("hidden_danger", 0.0)
            self.king_look = 0.0
            return scores, result.move
        adjusted = []
        for score, d in zip(scores, danger):
            clipped = max(-0.99, min(0.99, score))
            cp = 250.0 * math.log((1.0 + clipped) / (1.0 - clipped))  # 500 * atanh
            adjusted.append(math.tanh((cp - d) / 500.0))
        best = max(range(len(roots)), key=lambda i: (adjusted[i], -i))
        base = roots.index(result.move) if result.move in roots else best
        if danger[best] < danger[base] - 1e-9 and adjusted[best] > adjusted[base]:
            move = roots[best]
        else:
            move = result.move
        self.stats["danger_played"] = round(danger[roots.index(move)], 1)
        self.stats["danger_changed"] = move != result.move
        return tuple(adjusted), move

    def _final_move(self, result, roots: list[chess.Move]) -> chess.Move:
        """Hidden-danger adjustment (if enabled), then rerank the near-best roots by
        lam * p_loss - beta * prior (if enabled)."""
        scores, danger_move = self._danger_adjust(result, roots)
        if danger_move != result.move:
            result = dataclasses.replace(result, move=danger_move)
        if not self.rerank or not scores or len(roots) < 2:
            return result.move
        means = result.root_means
        order = sorted(range(len(roots)), key=lambda i: (-scores[i], -means[i], i))
        best = order[0]
        candidates = [i for i in order[: self.top_k]
                      if scores[i] >= scores[best] - self.score_margin and means[i] >= means[best] - self.margin]
        if roots[best] != result.move:
            # Misty's tie-breaking differs from ours; keep its choice as the anchor.
            anchor = roots.index(result.move)
            candidates = [anchor] + [i for i in candidates if i != anchor]
        self.stats["rerank_candidates"] = len(candidates)
        if len(candidates) < 2:
            return result.move
        moves = [roots[i] for i in candidates]
        prior = self._prior_scores(moves)
        keyed = []
        for rank, move in enumerate(moves):
            p_loss = 0.0
            if self.particles is not None:
                try:
                    p_loss = self.particles.loss_probability(move) or 0.0
                except Exception:
                    self._component_failed("particles")
            lam = self.caution_lam if self.cautious_now else self.lam
            keyed.append((lam * p_loss - self.beta * prior[move], rank, move))
        move = min(keyed)[2]
        self.stats["rerank_changed"] = move != result.move
        return move

    def _extra_record(self) -> dict:
        record = dict(self.stats)
        record["hybrid_off"] = list(self.off)
        record["refills_total"] = self.refills
        return record
