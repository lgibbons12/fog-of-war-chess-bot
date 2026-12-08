"""Minimal persistent UCI client for the bundled Stockfish (stdlib only).

Used by the obscuro agent when the position is known exactly. Invariants:
- One engine process per instance, started lazily, never shared.
- ``best_move`` returns None on any engine failure (callers fall back).
"""
from __future__ import annotations

import subprocess
import time


class UciEngine:
    """A Stockfish process spoken to over stdin/stdout."""

    def __init__(self, path: str, threads: int = 2, hash_mb: int = 32):
        self.path = path
        self.threads = threads
        self.hash_mb = hash_mb
        self.proc: subprocess.Popen | None = None

    def start(self) -> None:
        """Launch the engine and wait for readyok (can take seconds: network load)."""
        self._start()

    def _start(self) -> None:
        self.proc = subprocess.Popen([self.path], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                     stderr=subprocess.DEVNULL, text=True, bufsize=1)
        self._send("uci")
        self._wait("uciok", 60.0)
        self._send(f"setoption name Threads value {self.threads}")
        self._send(f"setoption name Hash value {self.hash_mb}")
        self._send("isready")
        self._wait("readyok", 60.0)

    def _send(self, line: str) -> None:
        assert self.proc is not None and self.proc.stdin is not None
        self.proc.stdin.write(line + "\n")
        self.proc.stdin.flush()

    def _wait(self, token: str, timeout: float) -> str:
        assert self.proc is not None and self.proc.stdout is not None
        end = time.perf_counter() + timeout
        while time.perf_counter() < end:
            line = self.proc.stdout.readline()
            if not line:
                raise RuntimeError("engine exited")
            if line.startswith(token):
                return line
        raise TimeoutError(token)

    def best_move(self, fen: str, movetime_ms: int) -> str | None:
        """Best move (UCI) for ``fen`` after ``movetime_ms`` of search, or None."""
        try:
            if self.proc is None or self.proc.poll() is not None:
                self._start()
            self._send(f"position fen {fen}")
            self._send(f"go movetime {movetime_ms}")
            line = self._wait("bestmove", movetime_ms / 1000.0 + 5.0)
            parts = line.split()
            return parts[1] if len(parts) > 1 and parts[1] != "(none)" else None
        except Exception:
            self.close()
            return None

    def close(self) -> None:
        if self.proc is not None:
            try:
                self.proc.kill()
            except Exception:
                pass
            self.proc = None
