"""Experimental (Dec 7): v7 (``hybrid_all``) with candidate moves scored by Stockfish on sampled boards.

``live=True`` uses the arena v7 settings (top-up recovery, ``V7_LIVE_SETTINGS``); the default keeps
the rewind-tracker settings that ``sf_all``/``sf_top8`` were first measured with.

StrangeFish2-style move choice on top of the live bot. Everything v7 does before
its final pick stays: the king guard and the other root filters, Misty's belief and
search, the particle tracker. Then:

1. Candidates: Misty's top ``sf_top_k`` roots by its own (score, mean), or all the
   filtered roots when ``sf_top_k`` is None or Misty did not search.
2. Boards: up to ``sf_boards`` distinct particle boards, drawn by weight without
   replacement (Efraimidis-Spirakis keys from ``sf_rng``), weights renormalized over the
   sample. Misty's worlds (equal weights) stand in when the particles are unavailable.
3. Value of candidate m on board b, from our side, in [0, 1]:
   - 1 if m captures the enemy king on b;
   - 0 if after m the enemy can capture our king on b;
   - otherwise ``win_probability(-cp)``, where cp is Stockfish's score for the enemy
     (side to move) after ``sf_nodes`` nodes.
4. Score(m) = ``w_mean`` * weighted mean + (1 - ``w_mean``) * min over the boards.
   Play the argmax; ties keep Misty's order.

Time: v7's own per-move budget T is split; Misty gets ``misty_share`` * T, Stockfish
the rest of T, measured from the start of the decision. Boards are scored one at a
time (every candidate on a board) and a board that would not finish in time is
skipped, so the score always averages over whole boards. With no finished board, with
fewer than 20 s on the clock, or if the engine is missing or fails, v7's move stands.

Invariants: sees only observations and its clock (the engine sees only our sampled
hypothetical boards); ``sf_rng`` is seeded once from ``self.rng`` after all of v7's
draws, so v7's own random streams are unchanged; the engine is single-threaded and
node-limited, and its hash is cleared at the start of every game, so a game replays
identically given the same seeds and wall-clock cutoffs.
"""
from __future__ import annotations

import random
import sys
import threading
import time

import chess

from bot.agents.hybrid_misty_agent import HybridMistyAgent
from bot.safety import apply_move, king_safety
from bot.stockfish_engine import EngineError, Stockfish, find_binary, win_probability

# hybrid_all's settings (the v7 arena agent minus its stderr diagnostics).
V7_SETTINGS = dict(rerank=True, refill=True, heavy_guard=True, risk_pick=True,
                   king_calm=True, random_ties=True, spend_clock=True,
                   max_seconds=4.5, max_expansions=800, search_worlds=16,
                   rewind=10, rewind_budget=1.0, cautious=True, caution_heavy_risk=0.10,
                   caution_thin=8, rebuild_prior=True)
# hybrid_all as live on the arena (v7 since 8f4fa91): top-up recovery instead of the rewind tracker.
V7_LIVE_SETTINGS = dict(rerank=True, refill=True, heavy_guard=True, risk_pick=True,
                        king_calm=True, random_ties=True, spend_clock=True,
                        max_seconds=4.5, max_expansions=800, search_worlds=16,
                        topup=True, cautious=True, caution_heavy_risk=0.10,
                        caution_thin=8, rebuild_prior=True)

SF_MIN_CLOCK = 20.0
MAX_RESTARTS = 5
SPEND_RESERVE = 30.0
SPEND_CAP = 4.0
SPEND_CAP_REBUILT = 5.0  # right after a particle rebuild (v7's cautious window), when boards are least sure
ENGINE_WAIT = 3.0
# Status flags that python-chess's fen() already repairs (castling rights, en passant square).
IGNORED_STATUS = chess.STATUS_BAD_CASTLING_RIGHTS | chess.STATUS_INVALID_EP_SQUARE
PIECE_VALUES = {chess.PAWN: 1, chess.KNIGHT: 3, chess.BISHOP: 3, chess.ROOK: 5, chess.QUEEN: 9}


def counts_ok(board: chess.Board) -> bool:
    """True if each side's piece counts are possible in real chess: one king, at most 8 pawns,
    at most 16 pieces, and no more promoted extras (queens beyond 1, rooks/bishops/knights beyond 2)
    than missing pawns. Stockfish exits on a FEN that breaks these (e.g. "Too many pieces"),
    and particle boards can break them, since fog-of-war promotions are not constrained."""
    for color in (chess.WHITE, chess.BLACK):
        pawns = len(board.pieces(chess.PAWN, color))
        extras = (max(0, len(board.pieces(chess.QUEEN, color)) - 1)
                  + sum(max(0, len(board.pieces(piece, color)) - 2)
                        for piece in (chess.ROOK, chess.BISHOP, chess.KNIGHT)))
        if (len(board.pieces(chess.KING, color)) != 1 or pawns > 8 or extras > 8 - pawns
                or chess.popcount(board.occupied_co[color]) > 16):
            return False
    return True


def material(board: chess.Board, side: chess.Color) -> int:
    """Material balance for ``side`` in pawns (P1 N3 B3 R5 Q9)."""
    return sum(value * (len(board.pieces(piece, side)) - len(board.pieces(piece, not side)))
               for piece, value in PIECE_VALUES.items())

_ENGINE: Stockfish | None = None
_ENGINE_FAILED = False


def shared_engine() -> Stockfish | None:
    """One engine per process, started on first use and reused by later games (None if unavailable)."""
    global _ENGINE, _ENGINE_FAILED
    if _ENGINE is not None and _ENGINE.proc.poll() is None:
        return _ENGINE
    if _ENGINE_FAILED:
        return None
    path = find_binary()
    if path is None:
        print("stockfish: no binary found; playing v7's moves", file=sys.stderr, flush=True)
        _ENGINE_FAILED = True
        return None
    try:
        _ENGINE = Stockfish(path, threads=1, hash_mb=64)
    except Exception as error:  # noqa: BLE001 - any start failure means no engine
        print(f"stockfish: failed to start ({error}); playing v7's moves", file=sys.stderr, flush=True)
        _ENGINE_FAILED = True
        _ENGINE = None
    return _ENGINE


class StockfishAgent(HybridMistyAgent):
    """v7 plus a final Stockfish pick over sampled belief boards (see module docstring)."""

    def __init__(self, side: chess.Color, base: float, increment: float, seed: int | None,
                 strict: bool = False, *, sf_boards: int = 16, sf_nodes: int = 500,
                 sf_top_k: int | None = 8, w_mean: float = 0.7, misty_share: float = 0.5,
                 live: bool = False, spend: bool = False, risk_loss: float = 0.0,
                 risk_exposed: float = 0.0, w_mean_heavy: float | None = None,
                 check_override: float | None = None, **kwargs):
        settings = dict(V7_LIVE_SETTINGS if live else V7_SETTINGS)
        settings.update(kwargs)
        super().__init__(side, base, increment, seed, strict, **settings)
        self.sf_rng = random.Random(self.rng.getrandbits(64))
        self.sf_boards = sf_boards
        self.sf_nodes = sf_nodes
        self.sf_top_k = sf_top_k
        self.w_mean = w_mean
        self.misty_share = misty_share
        self.spend = spend
        self.risk_loss = risk_loss
        self.risk_exposed = risk_exposed
        self.w_mean_heavy = w_mean_heavy
        self.check_override = check_override
        self._sf_start = 0.0
        self._sf_total = 0.0
        self._sf_remaining = 0.0
        self.sf_stats: dict = {}
        self.sf_restarts = 0
        self.sf_fallbacks = 0
        # Start the engine off the init path so `ready` never waits on it (15 s arena limit);
        # the first move waits up to ENGINE_WAIT seconds for it, later moves retry.
        self.engine: Stockfish | None = None
        self._engine_ready: Stockfish | None = None
        self._engine_thread: threading.Thread | None = threading.Thread(target=self._start_engine, daemon=True)
        self._engine_thread.start()

    def _start_engine(self) -> None:
        engine = shared_engine()
        if engine is not None:
            try:
                engine._send("ucinewgame")
                engine._send("isready")
                engine._wait_for("readyok")
            except EngineError as error:
                print(f"stockfish: start failed ({error})", file=sys.stderr, flush=True)
                engine = None
        self._engine_ready = engine

    def _restart_engine(self) -> None:
        global _ENGINE
        if self.engine is not None:
            self.engine.close()
        self.engine = None
        _ENGINE = None
        self.sf_restarts += 1
        if self.sf_restarts <= MAX_RESTARTS:
            self.engine = shared_engine()
            if self.engine is not None:
                try:
                    self.engine._send("ucinewgame")
                except EngineError:
                    self.engine = None
        if self.engine is None:
            print(f"stockfish: engine off at ply {self.ply}", file=sys.stderr, flush=True)

    def _engine_failed(self) -> None:
        global _ENGINE
        if self.strict:
            raise
        print(f"stockfish: engine off at ply {self.ply}", file=sys.stderr, flush=True)
        if self.engine is not None:
            self.engine.close()
        self.engine = None
        _ENGINE = None

    def _budget(self, remaining: float, threatened: bool, phase) -> float:
        """v7's budget T; Misty gets ``misty_share`` * T and Stockfish keeps the rest."""
        total = super()._budget(remaining, threatened, phase)
        if self.spend and self.engine is not None and remaining >= SPEND_RESERVE:
            # Spend the clock v7 leaves unused (arena sf_all finished with ~150 s): about
            # 0.9 * increment + (remaining - 30 s) / 30, capped at SPEND_CAP (1.5 s in the opening).
            # It settles near 36 s left; below 30 s v7's own budget takes over.
            cap = 1.5 if self.ply < 8 else (SPEND_CAP_REBUILT if self.cautious_now else SPEND_CAP)
            total = max(total, min(cap, 0.9 * self.increment + (remaining - SPEND_RESERVE) / 30.0))
        self._sf_start = time.perf_counter()
        self._sf_total = total
        self._sf_remaining = remaining
        if self.engine is None or remaining < SF_MIN_CLOCK:
            return total
        return total * self.misty_share

    def _select(self, remaining: float) -> chess.Move:
        self.sf_stats = {"sf_used": False}
        self._sf_total = 0.0
        if self._engine_thread is not None:
            self._engine_thread.join(timeout=ENGINE_WAIT)
            if not self._engine_thread.is_alive():
                self.engine = self._engine_ready
                self._engine_thread = None
        return super()._select(remaining)

    # ----- the Stockfish pick -----------------------------------------------------------------

    def _candidates(self, result, roots: list[chess.Move]) -> list[chess.Move]:
        if result is not None and result.root_scores and len(result.root_scores) == len(roots):
            scores, means = result.root_scores, result.root_means
            order = sorted(range(len(roots)), key=lambda i: (-scores[i], -means[i], i))
            ranked = [roots[i] for i in order]
        else:
            ranked = list(roots)
        return ranked if self.sf_top_k is None else ranked[: self.sf_top_k]

    def _sample_boards(self, misty_boards) -> list[tuple[chess.Board, float]]:
        """Up to ``sf_boards`` (board, weight) pairs, weights summing to 1; our side to move."""
        pool: list[tuple[chess.Board, float]] = []
        for particle in self._boards():
            if particle.board.turn == self.side and particle.weight > 0:
                pool.append((particle.board, particle.weight))
        if not pool:
            pool = [(board, 1.0) for board in misty_boards if board.turn == self.side]
        if not pool:
            return []
        keyed = []
        for index, (board, weight) in enumerate(pool):
            u = self.sf_rng.random()
            keyed.append((u ** (1.0 / weight), index))
        keyed.sort(reverse=True)
        chosen = [pool[i] for _, i in keyed[: self.sf_boards]]
        total = sum(w for _, w in chosen)
        return [(board, w / total) for board, w in chosen]

    def _value(self, board: chess.Board, move: chess.Move, cache: dict[str, float]) -> float:
        """Our expected score in [0, 1] after ``move`` on ``board`` (see module docstring)."""
        captured = board.piece_at(move.to_square)
        if captured is not None and captured.piece_type == chess.KING and captured.color != self.side:
            return 1.0
        after = board.copy(stack=False)
        after.push(move)
        king = after.king(self.side)
        if king is None or after.is_attacked_by(after.turn, king):
            return 0.0
        if after.king(after.turn) is None:
            return 1.0
        if (after.status() & ~IGNORED_STATUS) or not counts_ok(after):
            # Not a position Stockfish accepts (impossible piece counts, three checkers): material instead.
            self.sf_fallbacks += 1
            return win_probability(100.0 * material(after, self.side))
        fen = after.fen()
        if fen not in cache:
            assert self.engine is not None
            cache[fen] = win_probability(-self.engine.evaluate(fen, self.sf_nodes))
        return cache[fen]

    def _override_move(self, move: chess.Move, result, roots: list[chess.Move], boards) -> chess.Move:
        if self.engine is None or len(roots) < 2 or self._sf_total <= 0.0 or self._sf_remaining < SF_MIN_CLOCK:
            return move
        deadline = self._sf_start + self._sf_total
        started = time.perf_counter()
        candidates = self._candidates(result, roots)
        if move not in candidates:
            candidates = [move] + candidates[:-1] if self.sf_top_k is not None else [move] + candidates
        samples = self._sample_boards(boards)
        if not samples or len(candidates) < 2:
            return move
        cache: dict[str, float] = {}
        values: list[list[float]] = []   # per finished board: value per candidate
        weights: list[float] = []
        spent = 0.0
        try:
            for board, weight in samples:
                now = time.perf_counter()
                if now >= deadline or (values and now + spent / len(values) > deadline):
                    break
                row = [self._value(board, m, cache) for m in candidates]
                spent += time.perf_counter() - now
                values.append(row)
                weights.append(weight)
        except EngineError as error:
            # An engine crash is outside the bot's own logic, so it never raises, even in strict
            # mode: log the position, restart the engine (up to MAX_RESTARTS a game) and use the
            # boards finished so far.
            print(f"stockfish: {error} at ply {self.ply}", file=sys.stderr, flush=True)
            self._restart_engine()
        loop_seconds = time.perf_counter() - started
        if not values:
            return move
        total = sum(weights)
        view = self.tracker.current
        raw = []
        for j, candidate in enumerate(candidates):
            column = [row[j] for row in values]
            mean = sum(w * v for w, v in zip(weights, column)) / total
            w_mean = self.w_mean
            if self.w_mean_heavy is not None and view is not None and view[candidate.from_square].lower() in "qr":
                w_mean = self.w_mean_heavy  # heavy pieces: weigh the worst board more
            raw.append(w_mean * mean + (1.0 - w_mean) * min(column))
        order = sorted(range(len(candidates)), key=lambda j: (-raw[j], j))
        self._exposure_cache: dict[chess.Move, int | None] = {}
        self._penalty_cache: dict[chess.Move, float] = {}
        best = self._best(candidates, raw, order, None)
        self.sf_stats_override = False
        if self.check_override is not None and self._king_exposed_now(view):
            safe = self._best(candidates, raw, order, lambda m: self._exposure(m) == 0)
            if safe is not None and safe[2] != best[2] and best[0] - safe[0] <= self.check_override:
                best = safe
                self.sf_stats_override = True
        chosen = best[2]
        self.sf_stats = {"sf_used": True, "sf_boards": len(values), "sf_candidates": len(candidates),
                         "sf_evals": len(cache), "sf_seconds": round(time.perf_counter() - started, 4),
                         "sf_changed": chosen != move, "sf_best": round(best[0], 4),
                         "sf_restarts": self.sf_restarts, "sf_fallbacks": self.sf_fallbacks,
                         "sf_override": self.sf_stats_override, "sf_penalized": len(self._penalty_cache),
                         "sf_loop_seconds": round(loop_seconds, 4),
                         "sf_deadline_left": round(deadline - time.perf_counter(), 4)}
        return chosen

    def _best(self, candidates, raw, order, allowed):
        """(adjusted score, -index, move) of the best candidate passing ``allowed`` (None: all).

        Adjusted = raw - penalty, penalty >= 0, so candidates are visited by raw score and the
        scan stops once no remaining raw score can beat the best adjusted score: the result is
        exact while computing few penalties (they cost a particle sweep each).
        """
        best = None
        for j in order:
            if best is not None and raw[j] <= best[0]:
                break
            move = candidates[j]
            if allowed is not None and not allowed(move):
                continue
            entry = (raw[j] - self._penalty(move), -j, move)
            if best is None or entry > best:
                best = entry
        return best

    def _exposure(self, move: chess.Move) -> int | None:
        """Hidden squares that could hold a king attacker after ``move`` (possibility tracker); cached."""
        if move not in self._exposure_cache:
            view = self.tracker.current
            value = None
            if self.possibility is not None and view is not None:
                try:
                    value = len(king_safety(apply_move(view, move, self.side), self.side, self.possibility).exposed)
                except Exception:  # noqa: BLE001
                    if self.strict:
                        raise
            self._exposure_cache[move] = value
        return self._exposure_cache[move]

    def _king_exposed_now(self, view: str | None) -> bool:
        """Could a hidden piece be attacking our king right now (possibility tracker)?"""
        if self.possibility is None or view is None:
            return False
        try:
            return bool(king_safety(list(view), self.side, self.possibility).exposed)
        except Exception:  # noqa: BLE001
            if self.strict:
                raise
            return False

    def _penalty(self, move: chess.Move) -> float:
        """Hidden-checker penalty (0 when both weights are 0); cached.

        ``risk_loss`` x king-loss probability over *all* particles (not just the sampled
        boards), plus ``risk_exposed`` x the number of hidden squares from which the
        possibility tracker says an enemy piece could capture our king after the move.
        Both cover checkers the sampled boards miss. Never raises outside strict mode.
        """
        if move in self._penalty_cache:
            return self._penalty_cache[move]
        penalty = 0.0
        if self.risk_loss and self.particles is not None:
            try:
                penalty += self.risk_loss * (self.particles.loss_probability(move) or 0.0)
            except Exception:  # noqa: BLE001 - a penalty is advisory; keep the Stockfish score
                if self.strict:
                    raise
        if self.risk_exposed:
            penalty += self.risk_exposed * (self._exposure(move) or 0)
        self._penalty_cache[move] = penalty
        return penalty

    def _extra_record(self) -> dict:
        record = super()._extra_record()
        record.update(self.sf_stats)
        return record
