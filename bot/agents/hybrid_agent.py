# SPDX-License-Identifier: GPL-3.0-or-later
"""Experimental (Dec 8): "Obscuro proposes, msf verifies" (``hybrid_v1``).

Design: https://claude.ai/artifact/VYYVHP9FLaWY5XJ5Regz1r (Hybrid design). One Misty belief
(the exact Rust ``PEnumerator`` inside Obscuro's engine, capped at 200k boards with bottom-K
expansion and misty_sf's plain repair when it empties) feeds two deciders:

1. Fast exits: a visible enemy king is taken; when every sampled board is a clear win, msf's
   conversion mode plays (Stockfish full-search candidates, raw-score / mate-distance ranking,
   no third repetition, 50-move guard, the fog-of-war K+R rule, 512-board king check).
2. Obscuro pass (``obscuro_share`` of the move budget): GT-CFR as in ``obscuro``; its committed
   move plus the top moves of its root strategy give up to ``top_k`` proposals.
3. msf pass (msf_cd settings): every legal move scored on boards from the same belief; then the
   proposals and msf's own best are rescored deeper (``deep_nodes`` per eval).
4. Pick: the best deep score among Obscuro's proposals; msf's own move instead only if it beats
   that by ``margin``. Whatever wins must have the lowest king-capture count over 512 boards
   among the candidates (else the best-scoring candidate that does).

Budget: msf_cd's clock rule (remaining - 10) / 35 + 0.8 x increment, capped at ``max_move_s``;
below 25 s Obscuro is skipped. If Obscuro fails the agent continues as plain msf_cd.

Invariants: Misty's Rust objects live on Obscuro's single worker thread (all belief access goes
through ``self._call``); Stockfish for msf is a separate process; every move returned is in
``self.tracker.legal_moves()``.
"""
from __future__ import annotations

import dataclasses
import os
import random
import sys
import time
import traceback
from pathlib import Path

import chess

from bot.agent import NoLegalMoves
from bot.agents.misty_sf_agent import MistySfAgent
from bot.agents.obscuro_agent import ObscuroAgent

_ENGINE_BIN = Path(__file__).resolve().parents[1] / "engine_bin" / "stockfish-linux-x86-64-universal"
MSF_CD = dict(tiebreak=True, convert=True, sf_boards=96, sf_nodes=300, worst_frac=1 / 32,
              max_nodes=4000, wide_veto=True, fog_endings=True, book=False, diag=False)
SKIP_OBSCURO_BELOW = 25.0


class HybridAgent(ObscuroAgent):
    """Obscuro proposes its top moves; msf_cd scores them on the shared belief and decides."""

    def __init__(self, side: chess.Color, base: float, increment: float, seed: int | None,
                 strict: bool = False, *, top_k: int = 3, margin: float = 0.25,
                 obscuro_share: float = 0.45, msf_share: float = 0.35, deep_nodes: int = 1500,
                 deep_boards: int = 32, max_move_s: float = 5.0, p_max_size: int = 200_000,
                 diag: bool = True, **obscuro_kwargs):
        if _ENGINE_BIN.is_file():
            os.environ.setdefault("FOW_STOCKFISH", str(_ENGINE_BIN))
        os.environ["FOW_BOTTOMK_EXPANSION"] = "1"
        super().__init__(side, base, increment, seed, strict, p_max_size=p_max_size, diag=diag,
                         **obscuro_kwargs)
        self.top_k, self.margin = top_k, margin
        self.obscuro_share, self.msf_share = obscuro_share, msf_share
        self.deep_nodes, self.deep_boards, self.max_move_s = deep_nodes, deep_boards, max_move_s
        self.msf = MistySfAgent(side, base, increment, self.rng.getrandbits(32), strict, **MSF_CD)
        self.msf._boards = self._boards
        self.sample_rng = random.Random(self.rng.getrandbits(64))
        self.repair_target = 0
        self.repairs = 0
        self.obscuro_off = False
        self.counts = {"king": 0, "convert": 0, "obscuro": 0, "msf": 0, "fallback": 0}

    # -- shared belief --------------------------------------------------------
    def _enum(self):
        eng = getattr(self.strategy, "_engine", None)
        return getattr(eng, "enumerator", None)

    def _size(self) -> int:
        enum = self._enum()
        return self._call(lambda: enum.size) if enum is not None else -1

    def _boards(self, n: int) -> list[chess.Board]:
        enum = self._enum()
        if enum is None:
            return []
        fens = self._call(lambda: enum.sample_root_fens(n=n, rng=self.sample_rng))
        return [b for b in (chess.Board(f) for f in fens) if b.turn == self.side]

    def observe(self, obs: str) -> None:
        """Obscuro's observe plus repair when P empties, and msf's repetition history."""
        from bot.agent import Agent
        Agent.observe(self, obs)
        if self.ply > 0 and self._ensure_ready():
            after_own = ((self.ply - 1) % 2 == 0) == self.side
            t0 = time.perf_counter()
            if after_own:
                own = "".join(f"{sq}{c}" for sq, c in enumerate(obs)
                              if c not in "?-" and c.isupper() == self.side)
                self.msf.history[own] = self.msf.history.get(own, 0) + 1
            try:
                ob = self._observation(obs, after_own)
                enum = self._enum()
                prev = self._call(lambda: enum.sample_root_fens(n=512, rng=self.sample_rng))
                try:
                    if after_own:
                        self._call(self.strategy.observe_own_move, self.last_move, ob)
                    else:
                        self._call(self.strategy.observe_opp_move, ob)
                except Exception as error:
                    if "empty" not in str(error):
                        raise
                    self.enum = enum
                    self._call(MistySfAgent._repair, self, prev, obs, after_own)
            except Exception:
                self._fail("observe")
            self._observe_seconds += time.perf_counter() - t0
        self._prev_view = obs

    # -- move choice ----------------------------------------------------------
    def _obscuro_top(self, moves, view, remaining, cap) -> list[chess.Move]:
        """Obscuro's committed move then its root strategy's most played moves (top_k)."""
        tm = getattr(self.strategy, "_time_manager", None)
        if tm is not None:
            self.strategy._time_manager = dataclasses.replace(tm, hard_cap_s=max(0.3, cap),
                                                              min_think_s=min(tm.min_think_s, 0.2))
        move, _ = self._misty_move(moves, view, remaining)
        top = [move] if move in moves else []
        sol = getattr(getattr(self.strategy, "_engine", None), "last_solution", None)
        if sol is not None and sol.strategy_at_root:
            for m, _p in sorted(sol.strategy_at_root.items(), key=lambda kv: -kv[1]):
                if len(top) >= self.top_k:
                    break
                if m in moves and m not in top:
                    top.append(m)
        return top

    def _deep(self, cands: list[chess.Move], deadline: float) -> dict[chess.Move, tuple]:
        """(score, raw mean) per candidate from ``deep_boards`` boards at ``deep_nodes``."""
        boards = self._boards(self.deep_boards)
        msf = self.msf
        cache: dict = {}
        cols = {m: [] for m in cands}
        raws = {m: [] for m in cands}
        for board in boards:
            if cols[cands[0]] and time.perf_counter() > deadline:
                break
            for m in cands:
                v = msf._value(board, m, self.deep_nodes, cache)
                if v is not None:
                    cols[m].append(v)
                    raws[m].append(msf._raw)
        out = {}
        for m in cands:
            c = cols[m]
            if not c:
                continue
            k = max(1, round(len(c) / 32))
            worst = sum(sorted(c)[:k]) / k
            out[m] = (msf.w_mean * sum(c) / len(c) + (1 - msf.w_mean) * worst,
                      sum(raws[m]) / len(raws[m]))
        return out

    def _decide(self, moves, view, remaining, started) -> tuple[chess.Move | None, str]:
        msf = self.msf
        msf.engine = msf.engine or msf._engine_ready
        budget = max(0.2, min(self.max_move_s, (remaining - 10.0) / 35.0 + 0.8 * self.increment))
        if remaining < 15.0:
            budget = max(0.05, remaining / 60.0)
        end = started + budget
        if msf.engine is not None and remaining > 15.0:
            move = msf._convert_move(moves, end)
            if move is not None:
                return move, "convert"
        top: list[chess.Move] = []
        if remaining > SKIP_OBSCURO_BELOW and not self.obscuro_off:
            try:
                top = self._call(self._obscuro_top, moves, view, remaining,
                                 budget * self.obscuro_share)
            except Exception:
                if self.strict:
                    raise
                print("HYB Obscuro search failed; msf only from now on", file=sys.stderr, flush=True)
                traceback.print_exc(file=sys.stderr)
                self.obscuro_off = True
        size = self._size()
        msf_best = msf._scored_move(moves, time.perf_counter() + budget * self.msf_share, size)
        if not top:
            return msf_best, "msf"
        cands = list(top) + ([msf_best] if msf_best is not None and msf_best not in top else [])
        deep = self._deep(cands, end) if msf.engine is not None else {}
        key = lambda m: (round(deep[m][0], 3), deep[m][1]) if m in deep else (-1.0, 0.0)
        best_obs = max(top, key=key)
        pick, how = best_obs, "obscuro"
        if msf_best in deep and best_obs in deep and deep[msf_best][0] >= deep[best_obs][0] + self.margin:
            pick, how = msf_best, "msf"
        # Final 512-board king check among the candidates.
        wide = self._boards(512)
        risk = {m: msf._risk(wide, m)[0] for m in cands}
        low = min(risk.values())
        if risk[pick] > low:
            pick = max((m for m in cands if risk[m] == low), key=key)
            how += "+veto"
        self.last_decision = {"top": [m.uci() for m in top], "msf": msf_best.uci() if msf_best else None,
                              "deep": {m.uci(): round(v[0], 3) for m, v in deep.items()}}
        return pick, how

    def _select(self, remaining: float) -> chess.Move:
        started = time.perf_counter()
        moves = self.tracker.legal_moves()
        if not moves:
            raise NoLegalMoves()
        view = self.tracker.current
        move, how = None, "fallback"
        for m in moves:
            if view[m.to_square] == ("k" if self.side else "K"):
                move, how = m, "king"
                break
        self._ensure_ready()
        if move is None and not self.failed:
            self._adapt_to_clock(remaining)
            try:
                move, how = self._decide(moves, view, remaining, started)
            except Exception:
                if self.strict:
                    raise
                traceback.print_exc(file=sys.stderr)
                move = None
        if move not in moves:
            move, how = self._fallback(moves), "fallback"
        self.counts[how.split("+")[0]] = self.counts.get(how.split("+")[0], 0) + 1
        if self.diag:
            print(f"HYB ply={self.ply} t={time.perf_counter() - started:.2f} rem={remaining:.1f} "
                  f"obs={self._observe_seconds:.2f} how={how} move={move.uci()} {self.last_decision}",
                  file=sys.stderr, flush=True)
            self._observe_seconds = 0.0
        self.last_decision = {}
        return move
