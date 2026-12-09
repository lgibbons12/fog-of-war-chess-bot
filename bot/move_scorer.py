"""Learned move scorer runtime (ADR 0071): LightGBM ranking trees evaluated in NumPy.

The trees are exported once from a LightGBM model (``export(model_txt, out_json)``, dev-only, needs
lightgbm) to flat arrays; the bot only needs NumPy. Features come from
``scripts/opp_model/train_moves.featurize`` (same code at train and run time).
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np

PATH = Path(__file__).resolve().parent / "data" / "move_scorer.json"


class TreeScorer:
    def __init__(self, data: dict):
        self.trees = []
        for t in data["trees"]:
            self.trees.append(tuple(np.asarray(t[k]) for k in ("feat", "thr", "left", "right", "dleft", "leaf")))
        self.n_feat = data["n_feat"]

    @classmethod
    def load(cls, path: str | Path | None = None) -> "TreeScorer | None":
        try:
            return cls(json.loads(Path(path or PATH).read_text()))
        except (OSError, KeyError, ValueError):
            return None

    def predict(self, X: np.ndarray) -> np.ndarray:
        X = np.asarray(X, np.float64)
        n = len(X)
        out = np.zeros(n)
        rows = np.arange(n)
        for feat, thr, left, right, dleft, leaf in self.trees:
            if len(feat) == 0:
                out += leaf[0]
                continue
            node = np.zeros(n, np.int64)          # >= 0 internal node, < 0 leaf (~index)
            active = np.ones(n, bool)
            while active.any():
                idx = rows[active]
                nd = node[idx]
                x = X[idx, feat[nd]]
                go_left = np.where(np.isnan(x), dleft[nd], x <= thr[nd])
                nxt = np.where(go_left, left[nd], right[nd])
                node[idx] = nxt
                active[idx] = nxt >= 0
            out += leaf[~node]
        return out


def export(model_txt: str, out_json: str) -> None:
    """LightGBM text model -> flat JSON arrays (numerical splits only, as trained here)."""
    import lightgbm as lgb
    bst = lgb.Booster(model_file=model_txt)
    dump = bst.dump_model(num_iteration=bst.best_iteration or None)
    trees = []
    for info in dump["tree_info"]:
        feat, thr, left, right, dleft, leaf = [], [], [], [], [], []

        def walk(nd):
            if "split_index" not in nd:
                leaf.append(nd["leaf_value"])
                return ~(len(leaf) - 1)
            i = len(feat)
            feat.append(nd["split_feature"]); thr.append(nd["threshold"])
            dleft.append(bool(nd.get("default_left", True)))
            left.append(0); right.append(0)
            left[i] = walk(nd["left_child"])
            right[i] = walk(nd["right_child"])
            return i

        root = walk(info["tree_structure"])
        if root < 0:   # single-leaf tree
            feat, thr, left, right, dleft = [], [], [], [], []
        trees.append(dict(feat=feat, thr=thr, left=left, right=right, dleft=dleft, leaf=leaf))
    Path(out_json).write_text(json.dumps(dict(version=1, n_feat=bst.num_feature(), trees=trees)))
