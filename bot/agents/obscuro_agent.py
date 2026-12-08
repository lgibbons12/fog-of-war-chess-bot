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
import random
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FuturesTimeout, wait as futures_wait
import sys
import time
import traceback

import chess

from bot.agent import Agent, NoLegalMoves
from bot.belief_repair import REPAIR_POOL, repair_boards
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
# (_catastrophe_prune, _commit_material_check) scale with the number of worlds
# they sample, outside the search budget. In pure Python they must stay small;
# the Rust scan (bot/misty_patches.py) affords Misty's own default of 1000.
# FOW_LEAF_PAR: Stockfish leaf searches run at once, one engine process each.
ARENA_ENV = {
    "FOW_V2_TIME_HARD_CAP_S": "3.5",
    "FOW_V2_TIME_MOVES_TO_GO": "45",
    "FOW_V2_TIME_RESERVE_S": "10",
    "FOW_HV_PRUNE_WORLDS": "96",
    "FOW_COMMIT_RISK_WORLDS": "96",
    "FOW_LEAF_PAR": "2",
    # Apply the |P| cap while the opponent-move update is built, so memory stays
    # near 2x the cap instead of the full consistent set (which reached 10.4M
    # boards, 25 s and an out-of-memory kill in an oracle game).
    "FOW_BOTTOMK_EXPANSION": "1",
}
# Hard deadline for one pick: this share of the clock, within [MIN_PICK_S, MAX_PICK_S].
PICK_SHARE = 1 / 8
MIN_PICK_S = 0.5
MAX_PICK_S = 15.0
# A belief update (or the search queued before it) taking longer than this many
# seconds switches the agent to observation-only fallback moves for the game.
OBSERVE_TIMEOUT = 20.0
# Consecutive failed searches before the agent stops using Misty for the game.
PICK_ERROR_LIMIT = 3
# Repetition guard (_avoid_repetition).
REPEAT_LIMIT = 2
REPEAT_MIN_VALUE = 0.15
REPEAT_VALUE_GAP = 0.25
# Belief cap (boards). Uncapped, |P| grew 3.6K -> 10.4M in five plies.
P_MAX_SIZE = 200_000
# Memory guard (arena limit 4 GiB for the whole process tree, Stockfish included):
# above MEM_SOFT bytes of our own RSS, halve the belief cap (not below MIN_P_CAP),
# downsample now and drop Stockfish leaf caches.
MEM_SOFT = 2_000_000_000
MIN_P_CAP = 20_000


def _rss_bytes() -> int:
    """Resident set size of this process (Linux /proc), or 0 where unavailable."""
    try:
        with open("/proc/self/status") as f:
            for line in f:
                if line.startswith("VmRSS:"):
                    return int(line.split()[1]) * 1024
    except OSError:
        pass
    return 0
RUST_GUARD_WORLDS = "1000"
# Seconds to wait for Misty import + engine start-up before answering `ready`
# (limit 15 s, which also covers interpreter start and our own imports).
INIT_WAIT = 5.0
# Pick time (s) above which the diagnostic stack profile is printed.
SLOW_PICK = 5.0
# Below this clock (seconds) search and guards shrink to stay solvent.
PANIC_SECONDS = 25.0
LOW_SECONDS = 80.0
# Known-position override: when the belief holds at most 8 boards and we lead by at
# least this much material (P=1, N=B=3, R=5, Q=9), play Stockfish's full-search
# move. Misty's depth-1 leaves are flat in won endings and shuffle into
# threefold repetition (upstream issue #9).
KNOWN_LEAD = 4
KNOWN_MAX_WORLDS = 8
_VALUES = {chess.PAWN: 1, chess.KNIGHT: 3, chess.BISHOP: 3, chess.ROOK: 5, chess.QUEEN: 9}


KNOWN_MULTIPV = 4


def _position_key(board: chess.Board) -> str:
    """Repetition identity of a position: placement, side to move, castling, en passant."""
    return f"{board.board_fen()} {int(board.turn)} {board.castling_xfen()} {board.ep_square}"


def _own_squares(view: str, side: chess.Color) -> set[int]:
    """Squares holding our pieces in an observation string."""
    return {sq for sq, c in enumerate(view) if c not in "?-" and c.isupper() == side}


class ObscuroAgent(Agent):
    """Misty's EngineV2 at a named profile, behind our Agent interface."""

    def __init__(self, side: chess.Color, base: float, increment: float, seed: int | None,
                 strict: bool = False, *, profile: str = "v1.6", threads: int = 1,
                 hash_mb: int = 16, time_env: dict[str, str] | None = None,
                 profile_overrides: dict | None = None, p_max_size: int | None = P_MAX_SIZE,
                 diag: bool = True, rust_guards: bool = True):
        super().__init__(side, base, increment, seed, strict)
        _setup_misty_env(threads, hash_mb)
        env = dict(ARENA_ENV)
        if rust_guards:
            env["FOW_HV_PRUNE_WORLDS"] = env["FOW_COMMIT_RISK_WORLDS"] = RUST_GUARD_WORLDS
        for key, value in {**env, **(time_env or {})}.items():
            os.environ[key] = value
        self.rust_guards = rust_guards
        self.repairs = 0
        self.pick_errors = 0
        self.repetition_swaps = 0
        self.timeouts = 0
        self.mem_guards = 0
        self._repair_rng = random.Random(self.rng.getrandbits(64))
        self.diag = diag
        self.failed = False
        self._prev_view: str | None = None
        self._observe_seconds = 0.0  # belief time since our last move (diagnostics)
        self._known_engine = None
        self.known_overrides = 0
        self.last_decision: dict = {}
        self.strategy = None
        # Misty runs on one dedicated worker thread for its whole life: its Rust
        # objects are thread-bound (PyO3 "unsendable"), and Stockfish 19 takes
        # 3-17 s to load on a cold, busy machine, so start-up happens there while
        # we wait at most INIT_WAIT before answering `ready` (15 s limit).
        engine_seed = self.rng.getrandbits(32)
        self._init_error: BaseException | None = None
        self._misty = ThreadPoolExecutor(max_workers=1, thread_name_prefix="misty")
        self._init_future = self._misty.submit(self._init_engines, profile, profile_overrides,
                                               engine_seed, p_max_size)
        futures_wait([self._init_future], timeout=INIT_WAIT)

    def _call(self, fn, *args):
        """Run ``fn(*args)`` on the Misty worker thread and return its result."""
        return self._misty.submit(fn, *args).result()

    def _init_engines(self, profile: str, overrides: dict | None, engine_seed: int,
                      p_max_size: int | None) -> None:
        """Import Misty, build its strategy (spawns Stockfish) and our known-position engine."""
        try:
            import dataclasses
            from fow_chess.engine_profile import PROFILES
            from fow_chess.observation import Observation
            from fow_chess.selfplay import PerspectiveView
            self._Observation = Observation
            self._View = PerspectiveView
            if self.rust_guards:
                from bot import misty_patches
                if not misty_patches.install():
                    self.rust_guards = False
                    os.environ["FOW_HV_PRUNE_WORLDS"] = ARENA_ENV["FOW_HV_PRUNE_WORLDS"]
                    os.environ["FOW_COMMIT_RISK_WORLDS"] = ARENA_ENV["FOW_COMMIT_RISK_WORLDS"]
            prof = PROFILES[profile]
            if overrides:
                prof = dataclasses.replace(prof, **overrides)
            self.profile = prof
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
        if not self._init_future.done():
            futures_wait([self._init_future])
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
                future = self._misty.submit(self._misty_observe, ob, obs, after_own)
                try:
                    future.result(timeout=OBSERVE_TIMEOUT)
                except FuturesTimeout:
                    # The worker is stuck (or far behind): stop relying on Misty.
                    raise RuntimeError(f"belief update over {OBSERVE_TIMEOUT:.0f}s")
            except Exception:
                self._fail("observe")
            self._observe_seconds += time.perf_counter() - t0
        self._prev_view = obs

    def _misty_observe(self, ob, view: str, after_own: bool) -> None:
        """Update Misty's belief (worker thread); rebuild it if the update empties it.

        With a capped |P| the true board can be dropped, and a later update then
        finds no consistent board. We keep a small sample of the belief from before
        each update and, on that error, reseed P from it (``bot.belief_repair``).
        """
        eng = self.strategy._engine
        enum = eng.enumerator
        prev = enum.sample_root_fens(n=REPAIR_POOL, rng=self._repair_rng)
        try:
            if after_own:
                self.strategy.observe_own_move(self.last_move, ob)
            else:
                self.strategy.observe_opp_move(ob)
            self._memory_guard(eng)
            return
        except RuntimeError as error:
            if "empty" not in str(error) or not enum.uses_rust_state:
                raise
        import fow_rust
        fens = repair_boards(prev, view, self.side, self.last_move, after_own, self._repair_rng)
        enum._pstate = fow_rust.PEnumState(fens)
        if getattr(enum, "_bottomk", False) and enum.max_size is not None:
            enum._pstate.set_bottomk_cap(enum.max_size)
        eng._observed_plies = getattr(eng, "_observed_plies", 0) + 1
        if after_own:
            eng._prev_played_action_key = eng.rules.action_key(self.last_move)
        self.repairs += 1
        print(f"OBSCURO belief repaired at ply {self.ply} ({len(fens)} boards)", file=sys.stderr,
              flush=True)

    def _memory_guard(self, eng) -> None:
        """Shrink the belief cap and drop leaf caches when our RSS passes MEM_SOFT."""
        rss = _rss_bytes()
        enum = eng.enumerator
        if rss < MEM_SOFT or not enum.uses_rust_state:
            return
        cap = enum.max_size or P_MAX_SIZE
        enum.max_size = max(MIN_P_CAP, min(cap, enum.size) // 2)
        if getattr(enum, "_bottomk", False):
            enum._pstate.set_bottomk_cap(enum.max_size)
        enum._rust_downsample()
        sf = getattr(eng, "_stockfish", None)
        for cache in ("_children_cache", "_eval_cache"):
            if hasattr(sf, cache):
                getattr(sf, cache).clear()
        self.mem_guards += 1
        print(f"OBSCURO memory guard at ply {self.ply}: rss={rss / 1e9:.2f} GB, "
              f"|P| cap -> {enum.max_size}, |P|={enum.size}", file=sys.stderr, flush=True)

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
        board, Stockfish lists its top moves on each board (MultiPV). Among moves
        chess-legal on every board (king never left capturable), it plays the one
        whose worst score over the boards is best, where a shorter mate scores
        higher, and avoids any move that recreates a position this override has
        already seen (FoW has threefold-repetition draws, and Stockfish searches
        each board without history). A move missing from a board's list scores
        just below that board's last listed move. Returns None (search as usual)
        on any doubt or failure.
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
                # Stockfish hangs or exits on positions it calls invalid (enemy
                # king already capturable, impossible piece counts): leave those
                # to Misty, whose search takes the king.
                if not board.is_valid():
                    return None
            per_board = max(60, min(400, int(800 / len(fens)))) if remaining > 60 else 60
            boards = [chess.Board(fen) for fen in fens]
            tables: list[dict[chess.Move, int]] = []
            order: list[chess.Move] = []
            for fen in fens:
                lines = self._known_engine.analyse(fen, per_board, multipv=KNOWN_MULTIPV)
                if not lines:
                    return None
                table = {chess.Move.from_uci(u): s for u, s in lines}
                tables.append(table)
                order.extend(m for m in table if m not in order)
            seen = self.__dict__.setdefault("_known_seen", {})
            best, best_key = None, None
            for move in order:
                # Never leave our king capturable on any consistent board.
                if move not in moves or not all(b.is_legal(move) for b in boards):
                    continue
                worst = min(t.get(move, min(t.values()) - 1) for t in tables)
                repeats = 0
                for b in boards:
                    b.push(move)
                    repeats = max(repeats, seen.get(_position_key(b), 0))
                    b.pop()
                key = (repeats > 0, -worst, order.index(move))
                if best_key is None or key < best_key:
                    best, best_key = move, key
            if best is None:
                return None
            for b in boards:
                seen[_position_key(b)] = seen.get(_position_key(b), 0) + 1
                b.push(best)
                seen[_position_key(b)] = seen.get(_position_key(b), 0) + 1
                b.pop()
            self.known_overrides += 1
            return best
        except Exception:
            traceback.print_exc(file=sys.stderr)
        return None

    def _adapt_to_clock(self, remaining: float) -> None:
        """Shrink search time and guard samples as the clock runs low (never grows back).

        Tiers by remaining seconds: above LOW_SECONDS the ARENA_ENV settings;
        below it a 1.5 s search cap and 48 guard worlds; below PANIC_SECONDS a
        0.6 s cap and 24 worlds. Misty overshoots its cap (Stockfish round
        trips, guards), so these leave room for that.
        """
        import dataclasses
        if remaining < PANIC_SECONDS:
            cap, worlds = 0.6, "24"
        elif remaining < LOW_SECONDS:
            cap, worlds = 1.5, "48"
        else:
            return
        tm = getattr(self.strategy, "_time_manager", None)
        if tm is not None and tm.hard_cap_s > cap:
            self.strategy._time_manager = dataclasses.replace(tm, hard_cap_s=cap,
                                                              min_think_s=min(tm.min_think_s, 0.2),
                                                              reserve_s=3.0)
        if int(os.environ.get("FOW_HV_PRUNE_WORLDS", "1000")) > int(worlds):
            os.environ["FOW_HV_PRUNE_WORLDS"] = worlds
            os.environ["FOW_COMMIT_RISK_WORLDS"] = worlds

    def _misty_move(self, moves: list[chess.Move], view: str,
                    remaining: float) -> tuple[chess.Move | None, int]:
        """(move, |P|) from Misty; runs on the Misty worker thread."""
        eng = getattr(self.strategy, "_engine", None)
        enum = getattr(eng, "enumerator", None)
        size = enum.size if enum is not None else -1
        if remaining > PANIC_SECONDS:
            move = self._known_position_move(moves, remaining)
            if move is not None:
                return move, size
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
        if move in moves:
            move = self._avoid_repetition(move, moves, view, eng)
        return move, size

    def _placement(self, view: str, move: chess.Move) -> str:
        """Our pieces' placement after ``move`` (what we can tell about repetition)."""
        cells = apply_move(view, move, self.side)
        return "".join(c if c not in "?-" and c.isupper() == self.side else "." for c in cells)

    def _avoid_repetition(self, move: chess.Move, moves: list[chess.Move], view: str,
                          eng) -> chess.Move:
        """Swap a move that recreates our placement a third time while we think we win.

        Misty shuffles in won positions (upstream issue #9) and FoW scores threefold
        repetition as a draw. When the search's best action value is at least
        REPEAT_MIN_VALUE and ``move`` would give our pieces a placement already reached
        REPEAT_LIMIT times after our moves, play the highest-valued move within
        REPEAT_VALUE_GAP that does not, if the Rust guard scan finds it safe (king never
        capturable, material hang in under 12% of up to 1000 belief boards).
        """
        hist = self.__dict__.setdefault("_placements", {})
        key = self._placement(view, move)
        try:
            sol = getattr(eng, "last_solution", None)
            values = dict(sol.action_values_at_root) if sol is not None else {}
            best = max(values.values()) if values else -1.0
            if hist.get(key, 0) >= REPEAT_LIMIT and best >= REPEAT_MIN_VALUE and self.rust_guards:
                cands = [m for m in sorted(values, key=lambda m: -values[m])
                         if m != move and m in moves and values[m] >= best - REPEAT_VALUE_GAP
                         and hist.get(self._placement(view, m), 0) < REPEAT_LIMIT]
                if cands:
                    from bot import misty_patches
                    enum = eng.enumerator
                    fens = enum.sample_root_fens(n=min(enum.size, 1000), rng=random.Random(424245))
                    table = misty_patches.risk_table(fens, cands, self.side, 300.0, 0.0)
                    for m in cands:
                        used, kf, mf, _ = table[m.uci()]
                        if used and kf == 0 and mf / used < 0.12:
                            print(f"OBSCURO repetition: {move.uci()} -> {m.uci()} at ply {self.ply}",
                                  file=sys.stderr, flush=True)
                            self.repetition_swaps += 1
                            move, key = m, self._placement(view, m)
                            break
        except Exception:
            traceback.print_exc(file=sys.stderr)
        hist[key] = hist.get(key, 0) + 1
        return move

    def _select(self, remaining: float) -> chess.Move:
        started = time.perf_counter()
        moves = self.tracker.legal_moves()
        if not moves:
            raise NoLegalMoves()
        view = self.tracker.current
        # A visible enemy king we can take ends the game: never miss it.
        for move in moves:
            if view[move.to_square] == ("k" if self.side else "K"):
                return move
        move = None
        self._ensure_ready()
        if not self.failed:
            self._adapt_to_clock(remaining)
        size = -1
        if not self.failed:
            # Hard per-move deadline: if Misty overruns (an unbounded step we have not
            # found yet), play the observation-only fallback now and let the search
            # finish in the background; later calls queue behind it on the worker.
            deadline = max(MIN_PICK_S, min(MAX_PICK_S, remaining * PICK_SHARE))
            future = self._misty.submit(self._misty_move, moves, view, remaining)
            try:
                move, size = future.result(timeout=deadline)
                self.pick_errors = 0
            except FuturesTimeout:
                self.timeouts += 1
                print(f"OBSCURO pick over {deadline:.1f}s deadline at ply {self.ply}; fallback",
                      file=sys.stderr, flush=True)
                move = None
            except Exception:
                # One bad search (e.g. "empty strategy at root" on a repaired belief)
                # costs this move only; PICK_ERROR_LIMIT in a row switch Misty off.
                self.pick_errors += 1
                if self.strict or self.pick_errors >= PICK_ERROR_LIMIT:
                    self._fail("pick_move")
                else:
                    print(f"OBSCURO pick error {self.pick_errors} at ply {self.ply}; fallback move",
                          file=sys.stderr, flush=True)
                    traceback.print_exc(file=sys.stderr)
                move = None
        self._last_size = size
        if move not in moves:
            if move is not None:
                print(f"OBSCURO illegal pick {move}; fallback", file=sys.stderr, flush=True)
            move = self._fallback(moves)
        if self.diag:
            print(f"OBS ply={self.ply} t={time.perf_counter() - started:.2f} rem={remaining:.1f} "
                  f"obs={self._observe_seconds:.2f} P={size} move={move.uci()} known={self.known_overrides} rep={self.repairs} failed={int(self.failed)}", file=sys.stderr, flush=True)
            self._observe_seconds = 0.0
        return move
