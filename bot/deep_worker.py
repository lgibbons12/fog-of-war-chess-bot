"""Second-core helper for ``bot.deep_search`` (experimental, Dec 7 2026).

The arena gives each bot 2 cores. ``SearchHelper`` starts one helper process
(``python -m bot.deep_worker``) with pipes on stdin/stdout. It never writes to the
bot's own stdout: its stdout is a private pipe back to the parent, and anything it
prints for diagnostics goes to stderr.

Protocol (pickled tuples, length-prefixed):
- parent -> helper: ``("start", fens, root_ucis)`` (no reply), ``("eval", depth,
  pairs, seconds_left)`` (reply ``("ok", values, nodes)`` or ``("timeout", None, nodes)``),
  ``("stop",)``.

Invariants: every ``eval`` gets exactly one reply; the parent waits at most until
its deadline plus ``GRACE`` seconds and otherwise kills the helper and plays on
single-process. POSIX only (``select`` on pipes); elsewhere the helper is disabled.
"""
from __future__ import annotations

import os
import pickle
import select
import struct
import subprocess
import sys
import time
from pathlib import Path

import chess

GRACE = 0.25
STARTUP_SECONDS = 10.0


def _write(stream, obj) -> None:
    data = pickle.dumps(obj, protocol=pickle.HIGHEST_PROTOCOL)
    stream.write(struct.pack("<I", len(data)) + data)
    stream.flush()


def _read(stream):
    header = stream.read(4)
    if len(header) < 4:
        raise EOFError
    (size,) = struct.unpack("<I", header)
    data = stream.read(size)
    if len(data) < size:
        raise EOFError
    return pickle.loads(data)


class SearchHelper:
    """Parent-side handle of the helper process. ``alive`` is False once it failed."""

    def __init__(self) -> None:
        self.alive = False
        self.proc = None
        self.last_nodes = 0
        self.pending = False
        if os.name != "posix":
            return
        root = Path(__file__).resolve().parent.parent
        try:
            self.proc = subprocess.Popen([sys.executable, "-u", "-m", "bot.deep_worker"], cwd=str(root),
                                         stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=None,
                                         bufsize=0)
            ready, _, _ = select.select([self.proc.stdout], [], [], STARTUP_SECONDS)
            if ready and _read(self.proc.stdout) == ("ready",):
                self.alive = True
            else:
                self.close()
        except Exception as exc:  # never fatal: the search runs single-process
            print(f"deep_worker: startup failed: {exc!r}", file=sys.stderr, flush=True)
            self.close()

    def _fail(self, why: str) -> None:
        print(f"deep_worker: disabled ({why})", file=sys.stderr, flush=True)
        self.close()

    def start(self, fens: list[str], root_ucis: list[str]) -> None:
        if not self.alive:
            return
        if self.pending:  # an earlier search stopped before reading its reply
            self.result(time.perf_counter())
            if not self.alive:
                return
        try:
            _write(self.proc.stdin, ("start", fens, root_ucis))
        except Exception as exc:
            self._fail(repr(exc))

    def request(self, depth: int, pairs: list[tuple[int, int]], deadline: float) -> None:
        if not self.alive:
            return
        try:
            _write(self.proc.stdin, ("eval", depth, list(pairs), deadline - time.perf_counter()))
            self.pending = True
        except Exception as exc:
            self._fail(repr(exc))

    def result(self, deadline: float):
        """Values for the last request, or None (timeout or failure)."""
        if not self.alive or not self.pending:
            return None
        wait = max(0.0, deadline - time.perf_counter()) + GRACE
        try:
            ready, _, _ = select.select([self.proc.stdout], [], [], wait)
            if not ready:
                self._fail("no reply before the deadline")
                return None
            status, values, nodes = _read(self.proc.stdout)
            self.pending = False
            self.last_nodes = nodes
            return values if status == "ok" else None
        except Exception as exc:
            self._fail(repr(exc))
            return None

    def close(self) -> None:
        self.alive = False
        proc, self.proc = self.proc, None
        if proc is None:
            return
        try:
            if proc.poll() is None:
                try:
                    _write(proc.stdin, ("stop",))
                except Exception:
                    pass
                try:
                    proc.wait(timeout=0.2)
                except Exception:
                    proc.kill()
                    proc.wait(timeout=1.0)
        except Exception:
            pass
        finally:
            for stream in (getattr(proc, "stdin", None), getattr(proc, "stdout", None)):
                if stream is not None:
                    try:
                        stream.close()
                    except Exception:
                        pass

    def __del__(self) -> None:
        self.close()


def main() -> None:
    from bot import deep_search as ds

    stdin, stdout = sys.stdin.buffer, sys.stdout.buffer
    _write(stdout, ("ready",))
    fens: list[str] = []
    roots: list[chess.Move] = []
    searcher = None
    cache: list = []
    while True:
        try:
            message = _read(stdin)
        except EOFError:
            return
        kind = message[0]
        if kind == "stop":
            return
        if kind == "start":
            fens = message[1]
            roots = [chess.Move.from_uci(u) for u in message[2]]
            searcher = ds.BoardSearcher(0.0)
            cache = []
            continue
        if kind == "eval":
            _, depth, pairs, seconds = message
            searcher.deadline = time.perf_counter() + seconds
            before = searcher.nodes
            try:
                values = ds.evaluate_block(fens, roots, depth, pairs, searcher, cache)
                _write(stdout, ("ok", values, searcher.nodes - before))
            except ds.Timeout:
                _write(stdout, ("timeout", None, searcher.nodes - before))


if __name__ == "__main__":
    main()
