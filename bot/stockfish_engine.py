"""Minimal UCI client for a bundled Stockfish binary (Dec 7 Stockfish experiment).

Standard library only. The engine runs as a child process with its stdout piped
to us and its stderr discarded, so nothing it prints can reach the referee.

Binary lookup, first hit wins:
1. ``FOW_STOCKFISH`` environment variable (a path);
2. ``bot/engine_bin/stockfish-linux-x86-64-universal`` on Linux, or
   ``bot/engine_bin/stockfish-windows-x86-64-universal.exe`` on Windows.

``bot/engine_bin/`` is gitignored (the binaries are ~100 MB); fetch them with
``scripts/fetch_stockfish.sh``. ``scripts/package.sh`` copies the Linux one into the zip.

Invariants: one engine process per ``Stockfish`` object; every request waits for its
own ``bestmove`` / ``readyok`` line, so replies never interleave; a dead or hung engine
raises ``EngineError`` and the caller is expected to stop using it.
"""
from __future__ import annotations

import atexit
import math
import os
from pathlib import Path
import queue
import subprocess
import sys
import threading
from time import perf_counter

BIN_DIR = Path(__file__).resolve().parent / "engine_bin"
BINARY_NAMES = {
    "linux": "stockfish-linux-x86-64-universal",
    "win32": "stockfish-windows-x86-64-universal.exe",
}
MATE_CP = 10000


class EngineError(Exception):
    """The engine died, hung, or answered something unexpected."""


class EngineDeadline(EngineError):
    """A time-bounded evaluation could not finish."""


def find_binary() -> Path | None:
    """Path of the Stockfish binary for this platform, or None if there is none."""
    override = os.environ.get("FOW_STOCKFISH")
    if override:
        return Path(override) if Path(override).is_file() else None
    name = BINARY_NAMES.get(sys.platform)
    if name is None:
        return None
    path = BIN_DIR / name
    return path if path.is_file() else None


def win_probability(cp: float) -> float:
    """Expected score in [0, 1] for the side whose centipawn score is ``cp`` (logistic, 400 cp scale)."""
    cp = max(-4000.0, min(4000.0, cp))
    return 1.0 / (1.0 + math.pow(10.0, -cp / 400.0))


class Stockfish:
    """One Stockfish process speaking UCI; ``evaluate`` returns side-to-move centipawns."""

    def __init__(self, path: Path, threads: int = 1, hash_mb: int = 64, timeout: float = 10.0):
        if sys.platform != "win32":
            try:
                os.chmod(path, os.stat(path).st_mode | 0o111)
            except OSError:
                pass
        self.timeout = timeout
        self.proc = subprocess.Popen([str(path)], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                     stderr=subprocess.DEVNULL, text=True, bufsize=1)
        self.lines: queue.Queue[str | None] = queue.Queue()
        self.reader = threading.Thread(target=self._read, daemon=True)
        self.reader.start()
        atexit.register(self.close)
        self._send("uci")
        self._wait_for("uciok")
        self._send(f"setoption name Threads value {threads}")
        self._send(f"setoption name Hash value {hash_mb}")
        self._send("isready")
        self._wait_for("readyok")
        self.evaluations = 0

    def _read(self) -> None:
        assert self.proc.stdout is not None
        for line in self.proc.stdout:
            self.lines.put(line.rstrip("\n"))
        self.lines.put(None)

    def _send(self, command: str) -> None:
        try:
            assert self.proc.stdin is not None
            self.proc.stdin.write(command + "\n")
            self.proc.stdin.flush()
        except (OSError, ValueError) as error:
            raise EngineError(f"write failed: {error}") from error

    def _next(self, deadline: float | None = None) -> str:
        try:
            if deadline is None:
                line = self.lines.get(timeout=self.timeout)
            else:
                remaining = deadline - perf_counter()
                if remaining <= 0:
                    raise EngineDeadline("evaluation deadline reached")
                line = self.lines.get(timeout=min(remaining, self.timeout))
        except queue.Empty as error:
            if deadline is not None and perf_counter() >= deadline:
                raise EngineDeadline("evaluation deadline reached") from error
            raise EngineError("engine timed out") from error
        if line is None:
            raise EngineError("engine exited")
        return line

    def _wait_for(self, prefix: str) -> str:
        while True:
            line = self._next()
            if line.startswith(prefix):
                return line

    def evaluate(self, fen: str, nodes: int, *, deadline: float | None = None) -> float:
        """Search ``fen`` for ``nodes`` nodes; return the side-to-move score in centipawns.

        Mate scores become +-(MATE_CP - plies). A position with no legal move returns
        ``score mate 0`` (checkmated, -MATE_CP) or ``score cp 0`` (stalemate) from Stockfish.
        """
        try:
            return self._evaluate(fen, nodes, deadline)
        except EngineDeadline:
            # An unfinished UCI response cannot be reused by the next caller.
            self.proc.kill()
            raise
        except EngineError as error:
            raise EngineError(f"{error} (fen {fen})") from error

    def _evaluate(self, fen: str, nodes: int, deadline: float | None = None) -> float:
        self._send(f"position fen {fen}")
        self._send(f"go nodes {nodes}")
        score: float | None = None
        while True:
            line = self._next(deadline)
            if line.startswith("bestmove"):
                break
            if line.startswith("info") and " score " in line:
                parts = line.split()
                i = parts.index("score")
                kind, value = parts[i + 1], int(parts[i + 2])
                if kind == "cp":
                    score = float(value)
                elif kind == "mate":
                    score = float(MATE_CP - abs(value)) if value > 0 else float(-MATE_CP + abs(value))
        self.evaluations += 1
        if score is None:
            raise EngineError(f"no score for {fen}")
        return score

    def best_move(self, fen: str, movetime_ms: int) -> str | None:
        """Timed full search of ``fen``; the best move in UCI, or None when there is none."""
        self._send(f"position fen {fen}")
        self._send(f"go movetime {int(movetime_ms)}")
        line = self._wait_for("bestmove")
        parts = line.split()
        return parts[1] if len(parts) > 1 and parts[1] != "(none)" else None

    def close(self) -> None:
        """Stop the engine (idempotent)."""
        if self.proc.poll() is None:
            try:
                self._send("quit")
                self.proc.wait(timeout=1.0)
            except Exception:
                self.proc.kill()
