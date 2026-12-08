"""Speed patches for the vendored Misty engine, installed by the obscuro agent.

``install()`` replaces ``EngineV2._commit_material_check`` and
``EngineV2._catastrophe_prune`` with versions whose per-move risk scan runs in Rust
(``fow_rust.guard_risk_table``, our addition in ``rust/fow_rust/src/guards.rs``).
The decision logic around the scan is copied unchanged from upstream
``engine_v2.py`` (rev db06fc7); only the inner loops ``_risk`` / ``hv_risk`` became
table lookups. ``tests/test_obscuro_guards_rust.py`` checks the table against the
Python loops.

The Python originals stay available as ``EngineV2._py_commit_material_check`` and
``EngineV2._py_catastrophe_prune``. If ``fow_rust`` lacks ``guard_risk_table`` (an
old wheel), ``install()`` does nothing.
"""
from __future__ import annotations

import os
import random

import chess


def _move_tuple(m: chess.Move) -> tuple[int, int, int]:
    return (m.from_square, m.to_square, m.promotion or 0)


def risk_table(fens: list[str], moves: list[chess.Move], perspective: chess.Color,
               cp: float, net_floor: float) -> dict[str, tuple[int, int, int, float]]:
    """``{move.uci(): (used, king_hits, material_hits, loss_sum)}`` over ``fens``.

    See ``guards.rs::guard_risk_table`` for the exact definitions."""
    import fow_rust

    uniq: dict[str, chess.Move] = {}
    for m in moves:
        uniq.setdefault(m.uci(), m)
    keys = list(uniq)
    rows = fow_rust.guard_risk_table(list(fens), [_move_tuple(uniq[k]) for k in keys],
                                     bool(perspective), float(cp), float(net_floor))
    return dict(zip(keys, rows))


def _commit_material_check(self, move, action_values):
    """Rust-backed copy of upstream ``EngineV2._commit_material_check``."""
    from fow_chess.engine_v2 import _GUARD_SEED_MATERIAL

    try:
        kfrac = float(os.environ.get("FOW_COMMIT_KING_FRAC", "0.05"))
        mfrac = float(os.environ.get("FOW_COMMIT_MATERIAL_FRAC", "0.12"))
        cp = float(os.environ.get("FOW_COMMIT_MATERIAL_CP", "300"))
        king_only = os.environ.get("FOW_COMMIT_KING_ONLY") == "1"
        nmax = int(os.environ.get("FOW_COMMIT_RISK_WORLDS", "1000"))
        if not action_values:
            return move
        n = min(self.enumerator.size, nmax)
        if n == 0:
            return move
        fens = self.enumerator.sample_root_fens(n=n, rng=random.Random(_GUARD_SEED_MATERIAL))
        table = risk_table(fens, list(action_values) + [move], self.perspective, cp, 0.0)

        def _risk(m):
            used, kf, mf, _em = table[m.uci()]
            if used == 0:
                return (1.0, True)
            return (kf / used, (not king_only) and (mf / used) >= mfrac)

        best_v = max(action_values.values())
        gap = float(os.environ.get("FOW_COMMIT_VALUE_GAP", "99"))
        kgap = float(os.environ.get("FOW_COMMIT_KING_GAP", "99"))
        if kgap < 90.0:
            cand = [m for m, v in action_values.items() if best_v - v <= kgap]
            kr = {m: _risk(m)[0] for m in cand}
            if kr:
                min_kr = min(kr.values())
                if kr.get(move, 0.0) > min_kr + 1e-9:
                    move = max((m for m in cand if kr[m] <= min_kr + 1e-9),
                               key=lambda m: action_values[m])
        mk, m_unsafe = _risk(move)
        if not (m_unsafe or mk >= kfrac):
            return move
        safe = [(m, v) for m, v in action_values.items()
                if not (lambda r: r[1] or r[0] >= kfrac)(_risk(m))]
        if safe:
            best_m, best_v2 = max(safe, key=lambda mv: mv[1])
            flagged_v = action_values.get(move, best_v2)
            if (mk >= kfrac) or (flagged_v - best_v2 <= gap):
                move = best_m
    except Exception:
        pass  # the guard must never break a commit
    return move


def _catastrophe_prune(self, move, action_values, frac, strategy):
    """Rust-backed copy of upstream ``EngineV2._catastrophe_prune``."""
    from fow_chess.engine_v2 import _GUARD_SEED_PRUNE

    try:
        nmax = int(os.environ.get("FOW_HV_PRUNE_WORLDS", "1000"))
        n = min(self.enumerator.size, nmax)
        if n == 0:
            return move
        fens = self.enumerator.sample_root_fens(n=n, rng=random.Random(_GUARD_SEED_PRUNE))
        cp = float(os.environ.get("FOW_HV_PRUNE_CP", "500"))
        king_gap = float(os.environ.get("FOW_HV_PRUNE_KING_GAP", "0.2"))
        net_floor = float(os.environ.get("FOW_HV_PRUNE_NET_FLOOR", "0"))
        table = risk_table(fens, list(action_values) + [move], self.perspective, cp, net_floor)

        def hv_risk(m):
            used, kf, mf, em = table[m.uci()]
            if used == 0:
                return (1.0, 1.0, 1.0e4)
            return (kf / used, mf / used, em / used)

        def _resample(cands):
            if len(strategy) > 1:
                wts = [max(strategy.get(m, 0.0), 0.0) for m in cands]
                tot = sum(wts)
                if tot > 0:
                    r = self.rng.random() * tot
                    cum = 0.0
                    for m, wt in zip(cands, wts, strict=False):
                        cum += wt
                        if r < cum:
                            return m
            return max(cands, key=lambda m: action_values.get(m, -2.0))

        _adaptive = (self._hv_prune_adaptive if self._hv_prune_adaptive is not None
                     else os.environ.get("FOW_HV_PRUNE_ADAPTIVE") == "1")
        if _adaptive:
            tau = (self._hv_prune_tau if self._hv_prune_tau is not None
                   else float(os.environ.get("FOW_HV_PRUNE_TAU", "20")))
            pref = (self._hv_prune_pref if self._hv_prune_pref is not None
                    else float(os.environ.get("FOW_HV_PRUNE_PREF", "100")))
            pmax = (self._hv_prune_pmax if self._hv_prune_pmax is not None
                    else float(os.environ.get("FOW_HV_PRUNE_PMAX", "8")))
            tau_eff = tau * min(max(self.enumerator.size / pref, 1.0), pmax)
            mat_safe = [m for m in action_values if hv_risk(m)[2] < tau_eff]
            if mat_safe and hv_risk(move)[2] >= tau_eff:
                move = _resample(mat_safe)
        else:
            mat_safe = [m for m in action_values if hv_risk(m)[1] < frac]
            if mat_safe and hv_risk(move)[1] >= frac:
                move = _resample(mat_safe)
        pool = mat_safe or list(action_values)
        king_floor = (self._hv_prune_king_floor if self._hv_prune_king_floor is not None
                      else float(os.environ.get("FOW_HV_PRUNE_KING_FLOOR", "0")))
        best_v = max(action_values.values())
        band = [m for m in pool if best_v - action_values.get(m, -2.0) <= king_gap]
        if band and hv_risk(move)[0] > king_floor:
            min_kr = min(hv_risk(m)[0] for m in band)
            if hv_risk(move)[0] > min_kr + 1e-9:
                move = _resample([m for m in band if hv_risk(m)[0] <= min_kr + 1e-9])
        return move
    except Exception:
        return move  # never break a commit


def install() -> bool:
    """Swap in the Rust-backed guards. Returns True if installed."""
    import fow_rust
    from fow_chess.engine_v2 import EngineV2

    if not hasattr(fow_rust, "guard_risk_table"):
        return False
    if not hasattr(EngineV2, "_py_commit_material_check"):
        EngineV2._py_commit_material_check = EngineV2._commit_material_check
        EngineV2._py_catastrophe_prune = EngineV2._catastrophe_prune
    EngineV2._commit_material_check = _commit_material_check
    EngineV2._catastrophe_prune = _catastrophe_prune
    return True
