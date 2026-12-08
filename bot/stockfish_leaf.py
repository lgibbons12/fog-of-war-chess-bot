"""Stockfish leaf values for the GT-CFR search (Dec 7 experiment, ADR 0041).

``misty_search`` scores every new non-terminal node with a leaf value in
(-1, 1) from our side's point of view. Upstream it is material only,
``tanh(material / 500)``. This module replaces it with a short Stockfish search
on the full hypothetical board, on the same scale: ``tanh(cp / 500)``, clamped
to +-0.99 so leaf values never look like the search's exact terminal values
(+-1.0, which the sampled-loss penalty counts).

Fog-of-war rule differences, and how they are handled:

- King capture. The search calls ``referee.outcome`` before asking for a leaf
  value, so a position where the side to move can take the king is a terminal
  win and never reaches Stockfish. A non-terminal position therefore never has
  the side *not* to move in check, which is the main illegal-in-chess case.
- No legal chess move. Stockfish answers ``bestmove (none)``: checkmate scores
  ``mate 0`` and stalemate ``cp 0``. Under these rules both are lost for the
  side to move (every pseudo-legal move leaves the king capturable, and no
  moves at all is a loss), so both map to the losing bound.
- Positions Stockfish could choke on (pawns on the first or last rank, a
  missing king, more than two checkers), which sampled worlds could in
  principle contain: these get the material value instead and never reach the
  engine.

The engine is one module-level process (``shared()``), so harness worker
processes that play many games do not leak engines. Up to ``ENGINES`` processes
are used, with the positions of one batch split between them and pipelined.
Any engine failure raises ``EngineError``; callers switch to material values.

Invariants: values are deterministic given the engine's node-limited search
(``go nodes``/``go depth`` with one thread is deterministic); one batch's
requests are all answered before the next batch is sent; nothing is written to
stdout.
"""
from __future__ import annotations

import atexit
from collections import OrderedDict
import math
import os
from pathlib import Path
import queue
import subprocess
import sys
import threading
import time
from collections.abc import Sequence

import chess

from bot.stockfish_engine import MATE_CP, EngineError, find_binary

SCALE_CP = 500.0
BOUND = 0.99
CACHE_SIZE = 200_000
BACK_RANKS = chess.BB_RANK_1 | chess.BB_RANK_8
PIECE_VALUES = (100, 320, 330, 500, 900)


def material_cp(board: chess.Board, side: chess.Color) -> int:
    """Material balance for ``side`` in centipawns (P=100, N=320, B=330, R=500, Q=900)."""
    ours, theirs = board.occupied_co[side], board.occupied_co[not side]
    pieces = (board.pawns, board.knights, board.bishops, board.rooks, board.queens)
    return sum(value * ((piece & ours).bit_count() - (piece & theirs).bit_count())
               for piece, value in zip(pieces, PIECE_VALUES))


def squash(cp: float) -> float:
    """Map centipawns to the search's leaf scale, ``tanh(cp/500)`` clamped to +-0.99."""
    return min(BOUND, max(-BOUND, math.tanh(cp / SCALE_CP)))


def engine_safe(board: chess.Board) -> bool:
    """True when the position is one Stockfish is known to handle (see module docstring)."""
    if board.pawns & BACK_RANKS:
        return False
    if (board.kings & board.occupied_co[chess.WHITE]).bit_count() != 1:
        return False
    if (board.kings & board.occupied_co[chess.BLACK]).bit_count() != 1:
        return False
    for color in chess.COLORS:
        # Stockfish exits on piece counts no promotion sequence can reach (sampled worlds can
        # hold them): at most 8 pawns, 16 men, and extra pieces only out of missing pawns.
        own = board.occupied_co[color]
        pawns = (board.pawns & own).bit_count()
        extra = (max(0, (board.knights & own).bit_count() - 2) + max(0, (board.bishops & own).bit_count() - 2)
                 + max(0, (board.rooks & own).bit_count() - 2) + max(0, (board.queens & own).bit_count() - 1))
        if pawns > 8 or own.bit_count() > 16 or pawns + extra > 8:
            return False
    king = board.king(not board.turn)
    if king is None or board.is_attacked_by(board.turn, king):
        return False  # side not to move in check: a referee terminal, never sent
    return bin(board.checkers_mask()).count("1") <= 2


class _Engine:
    """One Stockfish child process; stdout read by a daemon thread, stderr discarded."""

    def __init__(self, path: Path, limit: str, timeout: float, startup_timeout: float = 8.0):
        if sys.platform != "win32":
            try:
                os.chmod(path, os.stat(path).st_mode | 0o111)
            except OSError:
                pass
        self.limit = limit
        self.proc = subprocess.Popen([str(path)], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                     stderr=subprocess.DEVNULL, text=True, bufsize=1)
        self.lines: queue.Queue[str | None] = queue.Queue()
        threading.Thread(target=self._read, daemon=True).start()
        # Loading the ~100 MB binary from a cold or network disk can take seconds; the protocol's
        # 15 s "ready" window bounds startup, so it gets its own, longer timeout.
        self.timeout = startup_timeout
        self.write("uci\n")
        self._wait("uciok")
        self.write("setoption name Threads value 1\nsetoption name Hash value 16\nisready\n")
        self._wait("readyok")
        self.timeout = timeout

    def _read(self) -> None:
        assert self.proc.stdout is not None
        for line in self.proc.stdout:
            self.lines.put(line.rstrip("\n"))
        self.lines.put(None)

    def write(self, text: str) -> None:
        try:
            assert self.proc.stdin is not None
            self.proc.stdin.write(text)
            self.proc.stdin.flush()
        except (OSError, ValueError) as error:
            raise EngineError(f"write failed: {error}") from error

    def _next(self) -> str:
        try:
            line = self.lines.get(timeout=self.timeout)
        except queue.Empty as error:
            raise EngineError("engine timed out") from error
        if line is None:
            raise EngineError("engine exited")
        return line

    def _wait(self, prefix: str) -> None:
        while not self._next().startswith(prefix):
            pass

    def send(self, fens: Sequence[str]) -> None:
        """Queue one search per FEN; read the answers with ``receive`` in the same order."""
        self.write("".join(f"position fen {fen}\ngo {self.limit}\n" for fen in fens))

    def receive(self) -> float:
        """Side-to-move centipawns of the next queued search (no legal move: -MATE_CP)."""
        score: float | None = None
        while True:
            line = self._next()
            if line.startswith("bestmove"):
                if line.split()[1] == "(none)":
                    return -float(MATE_CP)  # mate 0 or stalemate: lost under these rules
                break
            if line.startswith("info") and " score " in line:
                parts = line.split()
                i = parts.index("score")
                kind, value = parts[i + 1], int(parts[i + 2])
                if kind == "cp":
                    score = float(value)
                elif kind == "mate":
                    score = float(MATE_CP - abs(value)) if value > 0 else float(-MATE_CP + abs(value))
        if score is None:
            raise EngineError("search ended without a score")
        return score

    def close(self) -> None:
        if self.proc.poll() is None:
            try:
                self.write("quit\n")
                self.proc.wait(timeout=1.0)
            except Exception:
                self.proc.kill()


class StockfishLeaf:
    """Batch leaf evaluator: ``values(boards, side)`` -> leaf values in [-0.99, 0.99]."""

    def __init__(self, path: Path, limit: str = "depth 1", engines: int = 1, timeout: float = 5.0):
        self.limit = limit
        self.engines = [_Engine(path, limit, timeout) for _ in range(max(1, engines))]
        self.cache: OrderedDict[str, float] = OrderedDict()  # FEN -> side-to-move cp
        self.calls = 0
        self.seconds = 0.0

    def values(self, boards: Sequence[chess.Board], side: chess.Color) -> list[float]:
        """Leaf values for ``side``; engine work for one batch is split over the engines."""
        started = time.perf_counter()
        results: list[float | None] = [None] * len(boards)
        pending: list[tuple[int, str]] = []
        wanted: dict[str, list[int]] = {}
        for index, board in enumerate(boards):
            if not engine_safe(board):
                results[index] = squash(material_cp(board, side))
                continue
            fen = board.fen()
            cp = self.cache.get(fen)
            if cp is not None:
                self.cache.move_to_end(fen)
                results[index] = squash(cp if board.turn == side else -cp)
            elif fen in wanted:
                wanted[fen].append(index)
            else:
                wanted[fen] = [index]
                pending.append((index, fen))
        if pending:
            shares = [pending[k::len(self.engines)] for k in range(len(self.engines))]
            for engine, share in zip(self.engines, shares):
                if share:
                    engine.send([fen for _, fen in share])
            for engine, share in zip(self.engines, shares):
                for index, fen in share:
                    cp = engine.receive()
                    self.cache[fen] = cp
                    value = squash(cp if boards[index].turn == side else -cp)
                    for same in wanted[fen]:
                        results[same] = value
            self.calls += len(pending)
            while len(self.cache) > CACHE_SIZE:
                self.cache.popitem(last=False)
        self.seconds += time.perf_counter() - started
        return results  # type: ignore[return-value]

    def close(self) -> None:
        for engine in self.engines:
            engine.close()


_SHARED: dict[tuple[str, int], StockfishLeaf | None] = {}


def shared(limit: str = "depth 1", engines: int = 1) -> StockfishLeaf | None:
    """The process-wide evaluator for these settings, or None if there is no binary or it failed to start."""
    key = (limit, engines)
    if key not in _SHARED:
        path = find_binary()
        leaf = None
        if path is not None:
            try:
                leaf = StockfishLeaf(path, limit, engines)
                atexit.register(leaf.close)
            except (EngineError, OSError) as error:
                print(f"stockfish_leaf: engine failed to start: {error}", file=sys.stderr, flush=True)
        _SHARED[key] = leaf
    return _SHARED[key]


def drop_shared(leaf: StockfishLeaf, forget: bool = False) -> None:
    """Stop a failed shared evaluator. ``forget`` lets the next ``shared()`` call start a fresh
    engine; otherwise these settings stay off for the rest of the process."""
    for key, value in list(_SHARED.items()):
        if value is leaf:
            if forget:
                del _SHARED[key]
            else:
                _SHARED[key] = None
    try:
        leaf.close()
    except Exception:
        pass
