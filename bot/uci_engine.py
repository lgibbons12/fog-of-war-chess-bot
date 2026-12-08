"""Minimal persistent UCI client for the bundled Stockfish (stdlib only).

Used by the obscuro agent when the position is known exactly. Invariants:
- One engine process per instance, started lazily, never shared.
- ``best_move`` returns None on any engine failure (callers fall back).
- Reads never block past their deadline (``select`` on the raw pipe, POSIX), so a
  hung engine costs at most the timeout, then it is killed and restarted on next use.
"""
from __future__ import annotations

import os
import select
import subprocess
import time


MATE = 100000


class UciEngine:
    """A Stockfish process spoken to over stdin/stdout."""

    def __init__(self, path: str, threads: int = 2, hash_mb: int = 32):
        self.path = path
        self.threads = threads
        self.hash_mb = hash_mb
        self.proc: subprocess.Popen | None = None
        self._buf = b""

    def start(self) -> None:
        """Launch the engine and wait for readyok (can take seconds: network load)."""
        self._start()

    def _start(self) -> None:
        self.proc = subprocess.Popen([self.path], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                     stderr=subprocess.DEVNULL, bufsize=0)
        self._buf = b""
        self._send("uci")
        self._wait("uciok", 60.0)
        self._send(f"setoption name Threads value {self.threads}")
        self._send(f"setoption name Hash value {self.hash_mb}")
        self._send("isready")
        self._wait("readyok", 60.0)

    def _send(self, line: str) -> None:
        assert self.proc is not None and self.proc.stdin is not None
        self.proc.stdin.write((line + "\n").encode())
        self.proc.stdin.flush()

    def _readline(self, end: float) -> str:
        """Next output line, waiting until ``end`` (perf_counter) at most."""
        assert self.proc is not None and self.proc.stdout is not None
        fd = self.proc.stdout.fileno()
        while b"\n" not in self._buf:
            left = end - time.perf_counter()
            if left <= 0:
                raise TimeoutError("engine silent")
            if os.name == "posix":
                ready, _, _ = select.select([fd], [], [], left)
                if not ready:
                    raise TimeoutError("engine silent")
            chunk = os.read(fd, 65536)
            if not chunk:
                raise RuntimeError("engine exited")
            self._buf += chunk
        line, self._buf = self._buf.split(b"\n", 1)
        return line.decode(errors="replace") + "\n"

    def _wait(self, token: str, timeout: float) -> str:
        assert self.proc is not None and self.proc.stdout is not None
        end = time.perf_counter() + timeout
        while True:
            line = self._readline(end)
            if line.startswith(token):
                return line

    def best_move(self, fen: str, movetime_ms: int) -> str | None:
        """Best move (UCI) for ``fen`` after ``movetime_ms`` of search, or None."""
        try:
            if self.proc is None or self.proc.poll() is not None:
                self._start()
            self._send(f"position fen {fen}")
            self._send(f"go movetime {movetime_ms}")
            line = self._wait("bestmove", movetime_ms / 1000.0 + 1.5)
            parts = line.split()
            return parts[1] if len(parts) > 1 and parts[1] != "(none)" else None
        except Exception:
            self.close()
            return None

    def analyse(self, fen: str, movetime_ms: int, multipv: int = 4) -> list[tuple[str, int]]:
        """Top ``multipv`` moves for ``fen`` as ``[(uci, score)]``, best first, after
        ``movetime_ms`` of search. Scores are centipawns for the side to move; a mate
        in N is ``MATE - N`` (being mated: ``-MATE + N``), so shorter mates rank higher.
        Empty list on any engine failure."""
        try:
            if self.proc is None or self.proc.poll() is not None:
                self._start()
            assert self.proc is not None and self.proc.stdout is not None
            self._send(f"setoption name MultiPV value {multipv}")
            self._send(f"position fen {fen}")
            self._send(f"go movetime {movetime_ms}")
            lines: dict[int, tuple[str, int]] = {}
            end = time.perf_counter() + movetime_ms / 1000.0 + 1.5
            while True:
                line = self._readline(end)
                if line.startswith("bestmove"):
                    break
                t = line.split()
                if not t or t[0] != "info" or "score" not in t or " pv " not in line:
                    continue
                si = t.index("score")
                kind, val = t[si + 1], int(t[si + 2])
                if "lowerbound" in t or "upperbound" in t:
                    continue
                score = val if kind == "cp" else (MATE - val if val > 0 else -MATE - val)
                k = int(t[t.index("multipv") + 1]) if "multipv" in t else 1
                lines[k] = (t[t.index("pv") + 1], score)
            self._send("setoption name MultiPV value 1")
            return [lines[k] for k in sorted(lines)]
        except Exception:
            self.close()
            return []

    def close(self) -> None:
        if self.proc is not None:
            try:
                self.proc.kill()
            except Exception:
                pass
            self.proc = None
