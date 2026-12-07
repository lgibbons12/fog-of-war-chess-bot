"""Experimental: two recovery schemes for a collapsed particle set (Dec 7 rebuild study).

``RecoveryTracker`` extends ``ParticleTracker`` (``recovery="reexpand"``). When the
particle set empties it tries, in order:

1. Today's step-back: replay from the full set saved at the last resampling.
2. ``ladder`` (exponential rewind): snapshots of the full, pre-resampling set
   taken 1, 2, 4, 8 and 16 plies back. The snapshot ``d`` plies back keeps up to
   ``ladder_base * d`` boards (older = more boards, capped at ``ladder_max``).
   Replay forward from the shallowest depth first; stop at the first depth that
   ends with at least ``enough`` boards, else keep the largest survivor set.
3. ``history`` rebuild: draw boards from the possibility tracker's supports as it
   was ``d`` plies back (d in ``history_depths``, deepest first), weighting each
   square by how long it has been hidden ("age"), and replay them forward through
   every observation since. Survivors are consistent with those observations.
   Depth 0 is a same-ply weighted draw (no replay).
4. Today's uniform rebuild from current supports.

All of 2 and 3 share one wall-clock budget (``budget`` seconds per collapse); the
budget is checked before each replayed ply and every 16 boards inside an
expansion, so one board's expansion can overrun it slightly.

Invariants: without a collapse the tracker makes exactly the same ``rng`` calls as
``ParticleTracker`` (snapshots use a separate ``aux_rng``); recovery never reads
anything but observations, our moves, our castling rights and the possibility
tracker.
"""
from __future__ import annotations

import copy
import random
import time

import chess

from bot.particles import NO_REPETITIONS, Particle, ParticleTracker, SYMBOL_TYPES, particle_key
from referee import FowBoard, observation, outcome

LADDER = (1, 2, 4, 8, 16)


class _OutOfTime(Exception):
    pass


class RecoveryTracker(ParticleTracker):
    """ParticleTracker with optional exponential-rewind and history-constrained recovery."""

    def __init__(self, *args, ladder: bool = False, ladder_fill: bool = False, history: bool = False, budget: float = 1.0,
                 ladder_base: int = 128, ladder_max: int = 1024, enough: int = 8,
                 history_depths: tuple[int, ...] = (0,), history_draws: int = 64,
                 move_p: float = 0.15, history_weights: bool = True, history_forced: bool = True,
                 learned: bool = False, topup: bool = False, topup_below: int = 32, topup_share: float = 0.2,
                 topup_budget: float = 0.5, reach_budget: bool = False,
                 aux_seed: int = 0, **kwargs):
        kwargs.setdefault("recovery", "reexpand")
        super().__init__(*args, **kwargs)
        self.ladder = ladder
        self.ladder_fill = ladder_fill
        self.history = history
        self.budget = budget
        self.ladder_base = ladder_base
        self.ladder_max = ladder_max
        self.enough = enough
        self.history_depths = history_depths
        self.history_draws = history_draws
        self.move_p = move_p
        self.history_weights = history_weights
        self.history_forced = history_forced
        self.learned = None
        if learned:
            from bot.rebuild_prior import RebuildPrior
            self.learned = RebuildPrior()
        self.topup = topup
        self.topup_below = topup_below
        self.topup_share = topup_share
        self.topup_budget = topup_budget
        self.reach_budget = reach_budget   # joint move budget from bot.reach (needs ReachPossibilityTracker)
        self.budget_fail = 0
        self.topups = 0
        self.clock: float | None = None   # our remaining seconds, set by the agent each move
        self.topup_added = 0
        self.topup_seconds: list[float] = []
        self.aux_rng = random.Random(aux_seed)
        keep = max(LADDER + tuple(history_depths)) + 1
        self._keep = keep
        self._log: list[tuple[str, int, chess.Move | None]] = []        # last `keep` updates
        self._snaps: dict[int, tuple[list[Particle], str]] = {}         # ply -> (full set, obs)
        self._poss: dict[int, tuple[object, str, int, list[int]]] = {}   # ply -> (possibility, obs, rights, seen)
        self._seen = [0] * 64                                           # ply each square was last visible
        self._ply = 0
        self._deadline = float("inf")
        # Counters for the study.
        self.ladder_ok = 0
        self.ladder_depths: list[int] = []
        self.history_ok = 0
        self.history_used_depths: list[int] = []
        self.recovery_seconds: list[float] = []

    # ----- bookkeeping --------------------------------------------------------

    def on_observation(self, obs, ply, our_last_move, possibility, our_rights) -> None:
        self._ply = ply
        self._log.append((obs, ply, our_last_move))
        del self._log[:-self._keep]
        self._our_rights = our_rights
        self._possibility = possibility
        for sq, ch in enumerate(obs):
            if ch != "?":
                self._seen[sq] = ply
        if (self.history or self.ladder_fill or self.topup) and possibility is not None:
            # The possibility tracker has already processed obs (ParticleTracker contract).
            _track_entries(possibility, ply)
            self._poss[ply] = (copy.deepcopy(possibility), obs, our_rights, list(self._seen))
            for old in [p for p in self._poss if p < ply - self._keep]:
                del self._poss[old]
        super().on_observation(obs, ply, our_last_move, possibility, our_rights)
        if self.topup and 0 < len(self._particles) < self.topup_below and ply in self._poss:
            self._top_up(ply)

    def _resample(self, obs: str) -> None:
        if self.ladder and self._particles:
            full = self._particles
            if len(full) > self.ladder_max:
                full = _systematic(full, self.ladder_max, self.aux_rng)
            self._snaps[self._ply] = ([Particle(p.board.copy(stack=False), p.weight) for p in full], obs)
            for old in [p for p in self._snaps if p < self._ply - LADDER[-1]]:
                del self._snaps[old]
        super()._resample(obs)

    # ----- recovery -------------------------------------------------------------

    def _reexpand(self) -> bool:
        """Step-back, then ladder, then history rebuild. True iff boards are in place."""
        if super()._reexpand():
            return True
        if not (self.ladder or self.history):
            return False
        started = time.perf_counter()
        self._deadline = started + self.time_budget(self.budget)
        try:
            if self.ladder and self._ladder():
                return True
            if self.history and self._history_rebuild():
                return True
            return False
        finally:
            self._deadline = float("inf")
            self.recovery_seconds.append(time.perf_counter() - started)

    def time_budget(self, base: float) -> float:
        """Clock-aware budget for one top-up or recovery (seconds).

        Unknown clock: ``base``. Under 30 s left: 0.05 s. Otherwise grows with the
        spare clock, ``(clock - 30) / 40``, between 0.25 s and 3 s (about 3 s at
        the start of a 180 s game, 1 s at 70 s left).
        """
        if self.clock is None:
            return base
        if self.clock < 30.0:
            return 0.05
        return max(0.25, min(3.0, (self.clock - 30.0) / 40.0))

    def _top_up(self, ply: int) -> None:
        """Add fresh history-weighted boards (up to ``n`` in all) when the set is thin.

        Survivors keep ``1 - topup_share`` of the mass, the new boards share
        ``topup_share`` evenly. Every new board matches the current observation.
        Runs after resampling, so the set never exceeds ``n`` here.
        """
        started = time.perf_counter()
        self._deadline = started + self.time_budget(self.topup_budget)
        try:
            poss, obs, rights, seen = self._poss[ply]
            keys = {particle_key(p.board) for p in self._particles}
            fresh = [p for p in self._weighted_draw(poss, obs, ply, rights, seen, self.n - len(self._particles))
                     if particle_key(p.board) not in keys]
        finally:
            self._deadline = float("inf")
        if fresh:
            for p in self._particles:
                p.weight *= 1.0 - self.topup_share
            for p in fresh:
                p.weight = self.topup_share / len(fresh)
            self._particles += fresh
            self.topups += 1
            self.topup_added += len(fresh)
        spent = time.perf_counter() - started
        self.topup_seconds.append(spent)
        self.last_update_seconds += spent

    def _replay(self, particles: list[Particle], prev_obs: str, steps, cap: int) -> list[Particle]:
        """Replay ``steps`` (log entries) from ``particles``; returns survivors ([] on death or timeout)."""
        self._particles = particles
        try:
            for obs, ply, move in steps:
                if time.perf_counter() > self._deadline:
                    return []
                self._advance(obs, ply, move, prev_obs)
                if not self._particles:
                    return []
                if len(self._particles) > cap:
                    self._particles = self._systematic(self._particles, cap)
                prev_obs = obs
        except _OutOfTime:
            return []
        return self._particles

    def _steps_after(self, ply: int):
        return [s for s in self._log if s[1] > ply]

    def _ladder(self) -> bool:
        best: list[Particle] = []
        best_depth = 0
        for depth in LADDER:
            start_ply = self._ply - depth
            snap = self._snaps.get(start_ply)
            if snap is None:
                continue
            if time.perf_counter() > self._deadline:
                break
            cap = min(self.ladder_max, self.ladder_base * depth)
            saved, snap_obs = snap
            boards = saved if len(saved) <= cap else _systematic(saved, cap, self.aux_rng)
            boards = [Particle(p.board.copy(stack=False), p.weight) for p in boards]
            if self.ladder_fill and len(boards) < cap and start_ply in self._poss:
                poss, pobs, rights, seen = self._poss[start_ply]
                keys = {particle_key(p.board) for p in boards}
                extra = [p for p in self._weighted_draw(poss, pobs, start_ply, rights, seen, cap - len(boards))
                         if particle_key(p.board) not in keys]
                if extra:
                    # Half the mass to the tracker's own boards, half to the fresh draws.
                    share = 0.5 if boards else 1.0
                    for p in extra:
                        p.weight = share / len(extra)
                    for p in boards:
                        p.weight *= 1.0 - share
                    boards += extra
            survivors = self._replay(boards, snap_obs, self._steps_after(start_ply), cap)
            if len(survivors) > len(best):
                best, best_depth = survivors, depth
            if len(best) >= self.enough:
                break
        self._particles = best
        if best:
            self.ladder_ok += 1
            self.ladder_depths.append(best_depth)
            self.reexpansions += 1
            return True
        return False

    def _history_rebuild(self) -> bool:
        for depth in self.history_depths:
            if time.perf_counter() > self._deadline:
                break
            start_ply = self._ply - depth
            snap = self._poss.get(start_ply)
            if snap is None:
                continue
            poss, obs, rights, seen = snap
            boards = self._weighted_draw(poss, obs, start_ply, rights, seen)
            if not boards:
                continue
            if depth:
                cap = 8 * self.n
                survivors = self._replay(boards, obs, self._steps_after(start_ply), cap)
            else:
                survivors = boards
            if survivors:
                self._particles = survivors
                self._normalize()
                self.history_ok += 1
                self.history_used_depths.append(depth)
                self.regenerations += 1
                return True
        self._particles = []
        return False

    def _weighted_draw(self, poss, obs: str, ply: int, our_rights: int, seen: list[int],
                       limit: int | None = None) -> list[Particle]:
        """Up to ``history_draws`` distinct boards consistent with ``obs``, squares weighted by age."""
        enemy = not self.side
        hyps = poss.pieces()
        base = FowBoard(None)
        for square, char in enumerate(obs):
            if char not in "?-" and char.isupper() == (self.side == chess.WHITE):
                base.set_piece_at(square, chess.Piece.from_symbol(char))
        visible_enemy = {sq: ch for sq, ch in enumerate(obs)
                         if ch not in "?-" and ch.isupper() != (self.side == chess.WHITE)}
        if self.history_weights:
            weights = [_square_weights(h, self.move_p) for h in poss.hyps]
        else:
            weights = [{sq: 1.0 for sq in chess.scan_forward(h.squares)} for h in poss.hyps]
        learned_p = None
        if self.learned is not None:
            learned_p = self.learned.p[self.learned.bucket(ply)]
            from bot.rebuild_prior import TYPES, _origins
            for i, h in enumerate(poss.hyps):
                origins = _origins(h.types)
                for sq in list(weights[i]):
                    rel = sq if enemy == chess.WHITE else chess.square_mirror(sq)
                    m = sum(learned_p[o][TYPES.index(t)][rel] for o in origins for t in h.types)
                    weights[i][sq] *= m
        self._type_probs = (learned_p, enemy, poss.hyps) if learned_p is not None else None
        forced = _forced_squares(base, visible_enemy, obs, self.side) if self.history_forced else ()
        budget = _budget_windows(poss) if self.reach_budget else None
        turn = chess.WHITE if ply % 2 == 0 else chess.BLACK
        back = 0 if enemy == chess.WHITE else 7
        found: dict[tuple, Particle] = {}
        tries = 0
        limit = self.history_draws if limit is None else limit
        while len(found) < limit and tries < 20 * limit:
            tries += 1
            if tries % 8 == 0 and time.perf_counter() > self._deadline:
                break
            board = self._draw_weighted(base, hyps, visible_enemy, enemy, weights, forced, budget)
            if board is None:
                continue
            rights = our_rights & (chess.BB_RANK_1 if self.side == chess.WHITE else chess.BB_RANK_8)
            if board.piece_at(chess.square(4, back)) == chess.Piece(chess.KING, enemy):
                for rook_file in (0, 7):
                    rook = chess.square(rook_file, back)
                    if board.piece_at(rook) == chess.Piece(chess.ROOK, enemy):
                        rights |= chess.BB_SQUARES[rook]
            board.castling_rights = rights
            board.turn = turn
            board.ep_square = None
            board.halfmove_clock = 0
            board.fullmove_number = ply // 2 + 1
            if observation(board, self.side) != obs or outcome(board, NO_REPETITIONS) is not None:
                continue
            key = particle_key(board)
            if key not in found:
                found[key] = Particle(board, 1.0)
        boards = list(found.values())
        for p in boards:
            p.weight = 1.0 / len(boards)
        return boards

    def _pick_type(self, types, square: int) -> str:
        """Uniform over ``types``, or (with ``learned``) weighted by the table at ``square`` (5% floor)."""
        ordered = sorted(types)
        tp = getattr(self, "_type_probs", None)
        if tp is None or len(ordered) == 1:
            return self.rng.choice(ordered)
        from bot.rebuild_prior import TYPES, _origins
        probs, enemy, _ = tp
        rel = square if enemy == chess.WHITE else chess.square_mirror(square)
        origins = _origins(frozenset(types))
        w = [sum(probs[o][TYPES.index(t)][rel] for o in origins) for t in ordered]
        total = sum(w) or 1.0
        w = [0.95 * x / total + 0.05 / len(ordered) for x in w]
        return self.rng.choices(ordered, w)[0]

    def _draw_weighted(self, base, hyps, visible_enemy, enemy, weights, forced=(), budget=None) -> FowBoard | None:
        """One assignment of hypotheses to squares and types, or None.

        Squares that must hold an enemy piece (visible enemy pieces, then ``forced``
        hidden squares that would be visible if empty) are filled first, each by a
        free hypothesis chosen with probability proportional to its weight there.
        The other hypotheses then pick a free square from their support by weight.
        Types are uniform over a hypothesis's types (fixed for visible pieces).

        ``budget`` (from ``_budget_windows``): every choice must keep, in every
        window, the moves used so far plus this piece's distance plus the other
        unplaced pieces' minimum distances within the window's enemy turns. The true
        board always passes (the distances are lower bounds), so nothing true is lost.
        """
        board = base.copy(stack=False)
        if budget is not None:
            spent_w = [0] * len(budget)
            rest = [sum(mins) for _, _, mins in budget]

            def fits(i: int, sq: int) -> bool:
                for w, (turns, dists, mins) in enumerate(budget):
                    if spent_w[w] + dists[i].get(sq, 99) + rest[w] - mins[i] > turns:
                        return False
                return True

            def spend(i: int, sq: int) -> None:
                for w, (turns, dists, mins) in enumerate(budget):
                    spent_w[w] += dists[i].get(sq, 99)
                    rest[w] -= mins[i]
        else:
            fits = None
        taken: set[int] = set()
        used: set[int] = set()
        kinds: dict[int, str] = {}
        must = list(visible_enemy) + [sq for sq in forced if sq not in visible_enemy]
        for sq in must:
            bit = chess.BB_SQUARES[sq]
            want = visible_enemy.get(sq, "?").upper()
            cands = [i for i, h in enumerate(hyps)
                     if i not in used and h.squares & bit and (want == "?" or want in h.types)
                     and (fits is None or fits(i, sq))]
            if not cands:
                return None
            i = self.rng.choices(cands, [weights[i].get(sq, 1e-9) for i in cands])[0]
            if fits is not None:
                spend(i, sq)
            used.add(i)
            taken.add(sq)
            kinds[i] = want if want != "?" else self._pick_type(hyps[i].types, sq)
            board.set_piece_at(sq, chess.Piece(SYMBOL_TYPES[kinds[i]], enemy))
        order = list(range(len(hyps)))
        if fits is not None:
            self.rng.shuffle(order)   # no piece gets first claim on the shared budget
        for i in order:
            h = hyps[i]
            if i in used:
                continue
            squares = [sq for sq in chess.scan_forward(h.squares) if sq not in taken
                       and (fits is None or fits(i, sq))]
            if not squares:
                return None
            square = self.rng.choices(squares, [weights[i].get(sq, 1e-9) for sq in squares])[0]
            if fits is not None:
                spend(i, square)
            taken.add(square)
            kinds[i] = self._pick_type(h.types, square)
            board.set_piece_at(square, chess.Piece(SYMBOL_TYPES[kinds[i]], enemy))
        if sum(k == "K" for k in kinds.values()) != 1:
            return None
        return board

    def _expand(self, obs, prev_obs) -> None:
        if self._deadline == float("inf"):
            return super()._expand(obs, prev_obs)
        # Same as ParticleTracker._expand, in chunks so the deadline is honoured.
        particles = self._particles
        out: list[Particle] = []
        for i in range(0, len(particles), 16):
            if time.perf_counter() > self._deadline:
                raise _OutOfTime
            self._particles = particles[i:i + 16]
            total = sum(p.weight for p in self._particles)
            super()._expand(obs, prev_obs)
            for p in self._particles:
                p.weight *= total
            out.extend(self._particles)
        merged: dict[tuple, Particle] = {}
        for p in out:
            key = particle_key(p.board)
            if key in merged:
                merged[key].weight += p.weight
            else:
                merged[key] = p
        self._particles = list(merged.values())
        self._normalize()


def _budget_windows(poss) -> list | None:
    """Binding move-budget windows of a ``ReachPossibilityTracker`` (None for a plain tracker).

    Each entry is (enemy turns, per-hypothesis {square: min moves}, per-hypothesis min).
    Windows that can never bind (turns >= sum of every piece's largest distance) are dropped.
    """
    view = getattr(poss, "budget_view", None)
    if view is None:
        return None
    out = []
    for turns, dists in view():
        mins = [min(d.values()) if d else 0 for d in dists]
        if sum(mins) > turns:
            continue   # inconsistent (should not happen); ignore the window rather than fail
        if turns >= sum(max(d.values()) if d else 0 for d in dists):
            continue
        out.append((turns, dists, mins))
    return out or None


def _forced_squares(base: FowBoard, visible_enemy: dict[int, str], obs: str, side: chess.Color) -> list[int]:
    """Hidden squares that must hold an enemy piece: they would be visible if empty.

    Starts from our pieces plus the visible enemy pieces, and repeatedly marks
    every '?' square that ``observation`` would show, placing a dummy enemy knight
    there (it blocks our rays like any piece, and knights never change what we
    see). Needs the observation's side to move; we only ever see our own moves.
    """
    board = base.copy(stack=False)
    enemy = not side
    for sq, ch in visible_enemy.items():
        board.set_piece_at(sq, chess.Piece.from_symbol(ch))
    board.turn = side
    forced: list[int] = []
    for _ in range(8):
        seen = observation(board, side)
        new = [sq for sq in range(64) if obs[sq] == "?" and seen[sq] != "?" and sq not in forced]
        if not new:
            break
        for sq in new:
            board.set_piece_at(sq, chess.Piece(chess.KNIGHT, enemy))
        forced += new
    return forced


def _track_entries(possibility, ply: int) -> None:
    """Record, per hypothesis object, the ply each square (re)entered its support.

    A hypothesis pinned to one square (seen, or deduced) restarts at that ply. New
    hypotheses (start, or merged after a capture) start with every square at ``ply``.
    Stored as ``h._entry`` (dict square -> ply) and ``h._anchor`` (ply of the last pin).
    """
    for h in possibility.hyps:
        squares = list(chess.scan_forward(h.squares))
        entry = getattr(h, "_entry", None)
        if entry is None or len(squares) == 1:
            h._entry = {sq: ply for sq in squares}
            h._anchor = ply
            continue
        h._entry = {sq: entry.get(sq, ply) for sq in squares}


def _square_weights(h, p: float) -> dict[int, float]:
    """P(piece on square) under "each enemy ply, this piece moves with probability p".

    Level k = number of enemy plies between the anchor and the square's entry (k >= 1
    means at least one move needed; a square that left the support and came back
    enters late, so needs a later move). Level mass is binomial(m, p) for m enemy plies
    since the anchor, with the tail beyond the last level added to it, spread evenly
    over the level's squares.
    """
    from math import comb
    anchor = getattr(h, "_anchor", None)
    entry = getattr(h, "_entry", None)
    if entry is None or anchor is None:
        return {sq: 1.0 for sq in chess.scan_forward(h.squares)}
    levels: dict[int, list[int]] = {}
    for sq, e in entry.items():
        levels.setdefault(max(0, (e - anchor + 1) // 2), []).append(sq)
    ks = sorted(levels)
    m = max(ks[-1], 1) if ks else 1
    mass = {k: comb(m, k) * p ** k * (1 - p) ** (m - k) for k in range(m + 1)}
    out: dict[int, float] = {}
    total = 0.0
    for idx, k in enumerate(ks):
        w = mass.get(k, 0.0)
        if idx == len(ks) - 1:
            w += sum(v for j, v in mass.items() if j > k)
        w = max(w, 1e-9)
        for sq in levels[k]:
            out[sq] = w / len(levels[k])
    return out


def _systematic(particles: list[Particle], k: int, rng: random.Random) -> list[Particle]:
    """Systematic resampling to ``k`` draws with ``rng`` (copies weights, not boards)."""
    offset = rng.random()
    total = sum(p.weight for p in particles)
    drawn = 0
    cumulative = 0.0
    kept = []
    for particle in particles:
        cumulative += particle.weight / total
        count = 0
        while drawn < k and (offset + drawn) / k < cumulative:
            count += 1
            drawn += 1
        if count:
            kept.append(Particle(particle.board, float(count) / k))
    return kept
