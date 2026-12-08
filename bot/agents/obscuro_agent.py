# SPDX-License-Identifier: GPL-3.0-or-later
"""Upstream Misty (an Obscuro reimplementation) driven by the course protocol.

Misty (https://github.com/brianhliou/misty, vendored under ``bot/vendor``)
keeps the exact set of observation-consistent positions in Rust, builds
knowledge-limited subgames over a sample of them, solves them with one-sided
GT-CFR (PCFR+), scores leaves with Stockfish and purifies the root strategy.

This module only translates the arena's 64-character observation strings
into Misty's ``Observation`` objects and our clock into its ``PerspectiveView``.
Invariants:
- The agent sees only observation strings and clocks (no harness imports).
- Every move returned is in ``self.tracker.legal_moves()``; if Misty fails or
  returns something else, a safe observation-only fallback move is played.
"""
from __future__ import annotations

import os
from pathlib import Path
import sys
import threading
import time
import traceback

import chess

from bot.agent import Agent, NoLegalMoves
from bot.safety import apply_move, king_safety, material_score

_ROOT = Path(__file__).resolve().parents[2]
_VENDOR = Path(__file__).resolve().parents[1] / "vendor"


def _stockfish_path() -> str | None:
    """The bundled Stockfish for this OS, made executable; None if missing."""
    env = os.environ.get("FOW_STOCKFISH")
    if env:
        return env
    name = "stockfish-windows.exe" if sys.platform == "win32" else "stockfish-linux"
    for base in (_ROOT / "engines", Path.cwd() / "engines"):
        path = base / name
        if path.is_file():
            if sys.platform != "win32" and not os.access(path, os.X_OK):
                try:
                    path.chmod(0o755)
                except OSError:
                    pass
            return str(path)
    return None


def _setup_misty_env(threads: int, hash_mb: int) -> None:
    """Point Misty at the vendored Rust core and bundled Stockfish (env only)."""
    if str(_VENDOR) not in sys.path:
        sys.path.insert(0, str(_VENDOR))
    sf = _stockfish_path()
    if sf:
        os.environ.setdefault("FOW_STOCKFISH", sf)




# Arena time settings (2 cores, 180 s + 2 s). Misty's post-search guards
# (_catastrophe_prune, _commit_material_check) are pure Python and scale with
# the number of worlds they sample, outside the search budget; bound them.
ARENA_ENV = {
    "FOW_V2_TIME_HARD_CAP_S": "2.5",
    "FOW_V2_TIME_MOVES_TO_GO": "45",
    "FOW_V2_TIME_RESERVE_S": "10",
    "FOW_HV_PRUNE_WORLDS": "96",
    "FOW_COMMIT_RISK_WORLDS": "96",
}
# Seconds to wait for engine start-up before answering `ready` (limit 15 s).
INIT_WAIT = 11.0
# Pick time (s) above which the diagnostic stack profile is printed.
SLOW_PICK = 5.0
# Below this clock (seconds) search and guards shrink to stay solvent.
PANIC_SECONDS = 25.0
# Known-position override: when the belief holds at most 8 boards and we lead by at
# least this much material (P=1, N=B=3, R=5, Q=9), play Stockfish's full-search
# move. Misty's depth-1 leaves are flat in won endings and shuffle into
# threefold repetition (upstream issue #9).
KNOWN_LEAD = 4
KNOWN_MAX_WORLDS = 8
_VALUES = {chess.PAWN: 1, chess.KNIGHT: 3, chess.BISHOP: 3, chess.ROOK: 5, chess.QUEEN: 9}


def _own_squares(view: str, side: chess.Color) -> set[int]:
    """Squares holding our pieces in an observation string."""
    return {sq for sq, c in enumerate(view) if c not in "?-" and c.isupper() == side}


class ObscuroAgent(Agent):
    """Misty's EngineV2 at a named profile, behind our Agent interface."""

    def __init__(self, side: chess.Color, base: float, increment: float, seed: int | None,
                 strict: bool = False, *, profile: str = "v1.6", threads: int = 1,
                 hash_mb: int = 16, time_env: dict[str, str] | None = None,
                 profile_overrides: dict | None = None, p_max_size: int | None = None,
                 diag: bool = True):
        super().__init__(side, base, increment, seed, strict)
        _setup_misty_env(threads, hash_mb)
        for key, value in {**ARENA_ENV, **(time_env or {})}.items():
            os.environ[key] = value
        import dataclasses
        from fow_chess.engine_profile import PROFILES
        from fow_chess.observation import Observation
        from fow_chess.selfplay import PerspectiveView
        self._Observation = Observation
        self._View = PerspectiveView
        prof = PROFILES[profile]
        if profile_overrides:
            prof = dataclasses.replace(prof, **profile_overrides)
        self.profile = prof
        self.diag = diag
        self.failed = False
        self._prev_view: str | None = None
        self._observe_seconds = 0.0  # belief time since our last move (diagnostics)
        self._known_engine = None
        self.known_overrides = 0
        self.last_decision: dict = {}
        self.strategy = None
        # Stockfish 19 takes 3-17 s to load its network on a cold, busy machine, so
        # the engines start in a background thread. We wait up to INIT_WAIT before
        # answering `ready` (15 s limit) and join the thread on first use.
        engine_seed = self.rng.getrandbits(32)
        self._init_error: BaseException | None = None
        self._init_thread = threading.Thread(target=self._init_engines,
                                             args=(prof, engine_seed, p_max_size), daemon=True)
        self._init_thread.start()
        self._init_thread.join(INIT_WAIT)

    def _init_engines(self, prof, engine_seed: int, p_max_size: int | None) -> None:
        """Build Misty's strategy (spawns its Stockfish) and our known-position engine."""
        try:
            strategy = prof.build_strategy(seed=engine_seed, time_budget_seconds=1.5,
                                           p_max_size=p_max_size)
            strategy.reset(self.side)
            self.strategy = strategy
            path = _stockfish_path()
            if path is not None:
                from bot.uci_engine import UciEngine
                engine = UciEngine(path)
                engine.start()
                self._known_engine = engine
        except BaseException as error:  # reported on first use
            self._init_error = error

    def _ensure_ready(self) -> bool:
        """Join engine start-up; False (and fallback mode) if it failed."""
        if self._init_thread.is_alive():
            self._init_thread.join()
        if self.strategy is None and not self.failed:
            print(f"OBSCURO init failed: {self._init_error!r}; using fallback", file=sys.stderr,
                  flush=True)
            if self.strict and self._init_error is not None:
                raise self._init_error
            self.failed = True
        return not self.failed

    # -- observations ---------------------------------------------------------
    def _observation(self, view: str, after_own_move: bool):
        """Misty Observation for ``view``, which follows one ply.

        own_capture_square mirrors Misty's transition code exactly: the lowest
        square that held our piece before and not after (after our own move
        that is the moved piece's origin, as in Misty). opp_capture_landing_square
        (opponent plies only): the captured square, unless en passant could
        explain the loss (then only when an enemy piece is visibly there).
        """
        mask = chess.SquareSet([sq for sq, c in enumerate(view) if c != "?"])
        pieces = {sq: chess.Piece.from_symbol(c) for sq, c in enumerate(view) if c not in "?-"}
        captured = landing = None
        if self._prev_view is not None:
            lost = _own_squares(self._prev_view, self.side) - _own_squares(view, self.side)
            if lost:
                captured = min(lost)
            if lost and not after_own_move:
                symbol = view[captured]
                enemy_there = symbol not in "?-" and symbol.isupper() != self.side
                ep_possible = (self.last_move is not None and self._prev_view[captured] in "Pp"
                               and self.last_move.to_square == captured
                               and abs(self.last_move.to_square - self.last_move.from_square) == 16)
                if enemy_there or (symbol == "?" and not ep_possible):
                    landing = captured
        return self._Observation(visibility_mask=mask, visible_pieces=pieces,
                                 own_capture_square=captured, opp_capture_landing_square=landing)

    def observe(self, obs: str) -> None:
        """Forward each post-ply view to Misty's belief (own or opponent ply)."""
        super().observe(obs)
        if self.ply > 0 and self._ensure_ready():
            after_own = ((self.ply - 1) % 2 == 0) == self.side
            t0 = time.perf_counter()
            try:
                ob = self._observation(obs, after_own)
                if after_own:
                    self.strategy.observe_own_move(self.last_move, ob)
                else:
                    self.strategy.observe_opp_move(ob)
            except Exception:
                self._fail("observe")
            self._observe_seconds += time.perf_counter() - t0
        self._prev_view = obs

    def _fail(self, where: str) -> None:
        print(f"OBSCURO component failed in {where}; using fallback", file=sys.stderr, flush=True)
        traceback.print_exc(file=sys.stderr)
        if self.strict:
            raise
        self.failed = True

    # -- move choice ----------------------------------------------------------
    def _fallback(self, moves: list[chess.Move]) -> chess.Move:
        """Observation-only choice: avoid known king loss, then grab material."""
        view = self.tracker.current
        ranked = []
        for move in moves:
            cells = apply_move(view, move, self.side)
            safety = king_safety(cells, self.side)
            material = material_score(view, cells, move, self.side)
            ranked.append((safety.known_loss, -material, len(safety.exposed), self.rng.random(), move))
        ranked.sort(key=lambda r: r[:4])
        return ranked[0][-1]

    def _known_position_move(self, moves: list[chess.Move], remaining: float) -> chess.Move | None:
        """Stockfish's move when few boards remain and we lead clearly in all of them.

        With |P| <= KNOWN_MAX_WORLDS and a lead of at least KNOWN_LEAD on every
        board, Stockfish searches each board and the move chosen on most boards
        is played if it is chess-legal (king not left capturable) on every board
        (ties: the board order from the deterministic sample). Returns
        None (search as usual) on any doubt or failure.
        """
        try:
            eng = getattr(self.strategy, "_engine", None)
            enum = getattr(eng, "enumerator", None)
            if enum is None or self._known_engine is None or not 1 <= enum.size <= KNOWN_MAX_WORLDS:
                return None
            fens = enum.sample_root_fens(n=enum.size, rng=self.rng)
            for fen in fens:
                board = chess.Board(fen)
                lead = sum(v * (len(board.pieces(t, self.side)) - len(board.pieces(t, not self.side)))
                           for t, v in _VALUES.items())
                if lead < KNOWN_LEAD or board.turn != self.side:
                    return None
            per_board = max(60, min(400, int(800 / len(fens)))) if remaining > 60 else 60
            votes: dict[chess.Move, int] = {}
            order: list[chess.Move] = []
            for fen in fens:
                uci = self._known_engine.best_move(fen, per_board)
                move = chess.Move.from_uci(uci) if uci else None
                if move not in moves:
                    return None
                if move not in votes:
                    order.append(move)
                votes[move] = votes.get(move, 0) + 1
            boards = [chess.Board(fen) for fen in fens]
            for best in sorted(order, key=lambda m: -votes[m]):
                # Never leave our king capturable on any consistent board.
                if all(board.is_legal(best) for board in boards):
                    self.known_overrides += 1
                    return best
            return None
        except Exception:
            traceback.print_exc(file=sys.stderr)
        return None

    def _panic(self) -> None:
        """Shrink search time and guard samples once the clock runs low."""
        import dataclasses
        tm = getattr(self.strategy, "_time_manager", None)
        if tm is not None and tm.hard_cap_s > 0.6:
            self.strategy._time_manager = dataclasses.replace(tm, hard_cap_s=0.6, min_think_s=0.2,
                                                              reserve_s=3.0)
        os.environ["FOW_HV_PRUNE_WORLDS"] = "24"
        os.environ["FOW_COMMIT_RISK_WORLDS"] = "24"

    def _select(self, remaining: float) -> chess.Move:
        started = time.perf_counter()
        moves = self.tracker.legal_moves()
        if not moves:
            raise NoLegalMoves()
        view = self.tracker.current
        # A visible enemy king we can take ends the game: never miss it.
        for move in moves:
            if view[move.to_square] == ("k" if self.side else "K"):
                self._observe_seconds = 0.0
                return move
        move = None
        self._ensure_ready()
        if remaining < PANIC_SECONDS and not self.failed:
            self._panic()
        if not self.failed and remaining > PANIC_SECONDS:
            move = self._known_position_move(moves, remaining)
        if move is None and not self.failed:
            try:
                pv = self._View(
                    perspective=self.side, own_legal_moves=list(moves),
                    visible_squares=chess.SquareSet([sq for sq, c in enumerate(view) if c != "?"]),
                    visible_piece_map={sq: chess.Piece.from_symbol(c) for sq, c in enumerate(view)
                                       if c not in "?-"},
                    clock_remaining_ms=int(remaining * 1000), increment_ms=int(self.increment * 1000))
                sampler = None
                if self.diag:
                    from bot.stack_sampler import StackSampler
                    sampler = StackSampler()
                    sampler.start()
                t_pick = time.perf_counter()
                try:
                    move = self.strategy.pick_move(pv)
                finally:
                    if sampler is not None:
                        sampler.stop()
                        if time.perf_counter() - t_pick > SLOW_PICK:
                            print(f"OBSCURO slow pick {time.perf_counter() - t_pick:.1f}s "
                                  + sampler.report(), file=sys.stderr, flush=True)
            except Exception:
                self._fail("pick_move")
                move = None
        if move not in moves:
            if move is not None:
                print(f"OBSCURO illegal pick {move}; fallback", file=sys.stderr, flush=True)
            move = self._fallback(moves)
        if self.diag:
            eng = getattr(self.strategy, "_engine", None)
            size = getattr(getattr(eng, "enumerator", None), "size", -1) if eng else -1
            print(f"OBS ply={self.ply} t={time.perf_counter() - started:.2f} rem={remaining:.1f} "
                  f"obs={self._observe_seconds:.2f} P={size} move={move.uci()} known={self.known_overrides} failed={int(self.failed)}", file=sys.stderr, flush=True)
            self._observe_seconds = 0.0
        return move
