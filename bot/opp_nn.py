"""Stage-1b neural reranker (ADR 0063), NumPy only: reorders the linear model's top pool of Misty's belief.

The net is trained by scripts/opp_model/train_nn.py: score(board) = a * linear + MLP(x), where x is the
sparse bot/opp_model.py feature vector of the board (through an embedding-bag first layer) plus six dense
context inputs (linear score relative to the pool's best, pool rank, log |P|, pool consensus of the
board's hidden pieces, hidden piece count). Reads only our observation, our square memory and boards from
our own belief.
"""
from __future__ import annotations

import json
import math
from pathlib import Path

import chess
import numpy as np

from bot import opp_model as om

PATH = Path(__file__).resolve().parent / "data" / "opp_nn.json"


def hidden_codes(board: chess.Board, view: str, enemy: chess.Color) -> np.ndarray:
    out = np.zeros(64, np.int8)
    for sq in chess.SquareSet(board.occupied_co[enemy]):
        if view[sq] == "?":
            out[sq] = board.piece_type_at(sq)
    return out


def consensus(pool: np.ndarray, boards: np.ndarray) -> np.ndarray:
    k = len(pool)
    freq = np.zeros((64, 7), np.float32)
    for t in range(1, 7):
        freq[:, t] = (pool == t).sum(0)
    lf = np.log((freq + 0.5) / (k + 1.0))
    vals = lf[np.arange(64)[None, :], boards]
    occ = boards > 0
    cnt = np.maximum(occ.sum(1), 1)
    mean = (vals * occ).sum(1) / cnt
    mn = np.where(occ, vals, 0.0).min(1)
    return np.stack([mean, mn], 1).astype(np.float32)


class OppNN:
    def __init__(self, state: dict):
        g = lambda k: np.asarray(state[k], np.float32)  # noqa: E731
        self.emb = g("emb.weight")
        self.dw, self.db = g("dense.weight"), g("dense.bias")
        self.w2, self.b2 = g("l2.weight"), g("l2.bias")
        self.wo, self.bo = g("out.weight"), g("out.bias")
        self.a = float(g("a")[0])

    @classmethod
    def load(cls, path: str | Path | None = None) -> "OppNN | None":
        try:
            data = json.loads(Path(path or PATH).read_text())
        except OSError:
            return None
        return cls(data["state"])

    def scores(self, boards: list[chess.Board], lin: np.ndarray, view: str, memory: om.SquareMemory,
               side: chess.Color, ply: int, size: int) -> np.ndarray:
        """Net scores of ``boards`` (the linear pool, best first; ``lin`` their linear scores)."""
        enemy = not side
        n = len(boards)
        codes = np.stack([hidden_codes(b, view, enemy) for b in boards])
        h = np.empty((n, self.emb.shape[1]), np.float32)
        for j, b in enumerate(boards):
            f = om.features(b, view, memory, side, ply)
            if f:
                idx = np.fromiter((i for i, _ in f), np.int64, len(f))
                val = np.fromiter((v for _, v in f), np.float32, len(f))
                h[j] = val @ self.emb[idx]
            else:
                h[j] = 0.0
        lin = np.asarray(lin, np.float32)
        dense = np.concatenate([
            np.clip(lin - lin[0], -20, 0)[:, None] / 5.0,
            (np.arange(n, dtype=np.float32) / max(n, 1))[:, None],
            np.full((n, 1), math.log10(max(size, 1)) / 6.0, np.float32),
            consensus(codes, codes) / 5.0,
            (codes > 0).sum(1, keepdims=True).astype(np.float32) / 16.0,
        ], 1)
        h = np.maximum(h + dense @ self.dw.T + self.db, 0.0)
        h = np.maximum(h @ self.w2.T + self.b2, 0.0)
        return self.a * lin + (h @ self.wo.T).ravel() + self.bo[0]
