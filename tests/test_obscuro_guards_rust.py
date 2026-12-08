"""The Rust guard scan (fow_rust.guard_risk_table) matches Misty's Python loops.

Reference: the per-world body of upstream ``EngineV2._catastrophe_prune.hv_risk``
(which with ``net_floor=0`` is also ``_commit_material_check._risk``), using
Misty's own ``_max_opponent_material_gain``, ``_SEE_VAL`` and
``king_capture_imminent``. Skips where the Rust core can't load (Windows).
"""
from __future__ import annotations

import random
import unittest

import chess

from bot.agents.obscuro_agent import _setup_misty_env

try:
    _setup_misty_env(1, 16)
    import fow_rust
    from fow_chess.cfr.gt_cfr import _max_opponent_material_gain as _mmg, _SEE_VAL
    from fow_chess.cfr.leaf_eval import king_capture_imminent
    from bot import misty_patches
    HAVE = hasattr(fow_rust, "guard_risk_table")
except Exception:  # pragma: no cover - platform dependent
    HAVE = False


def _reference(fens, moves, persp, cp, net_floor):
    out = {}
    worlds = [chess.Board(f) for f in fens]
    for m in moves:
        kf = mf = used = 0
        em = 0.0
        for w in worlds:
            if m not in w.pseudo_legal_moves and m not in w.legal_moves:
                continue
            used += 1
            victim = w.piece_at(m.to_square)
            cap_val = _SEE_VAL[victim.piece_type] if victim else 0
            w2 = w.copy()
            w2.push(m)
            if king_capture_imminent(w2, persp) is not None:
                kf += 1
            else:
                gross = _mmg(w2, persp, cp)
                loss = gross - cap_val
                if loss >= cp or (net_floor > 0 and gross >= cp and loss >= net_floor):
                    mf += 1
                    em += loss
        out[m.uci()] = (used, kf, mf, em)
    return out


def _random_worlds(rng, n_games=30, max_plies=80):
    """Positions from random FoW play (kings may be left en prise), each with the
    side to move as perspective."""
    out = []
    for _ in range(n_games):
        b = chess.Board()
        for _ in range(rng.randrange(4, max_plies)):
            moves = list(b.pseudo_legal_moves)
            if not moves or b.king(chess.WHITE) is None or b.king(chess.BLACK) is None:
                break
            b.push(rng.choice(moves))
        if b.king(chess.WHITE) is None or b.king(chess.BLACK) is None:
            continue
        out.append(b.fen())
    return out


@unittest.skipUnless(HAVE, "fow_rust with guard_risk_table not available")
class TestGuardRiskTable(unittest.TestCase):
    def test_matches_python_on_random_positions(self):
        rng = random.Random(7)
        fens = _random_worlds(rng, n_games=60)
        checked = 0
        for i in range(0, len(fens) - 4, 4):
            group = fens[i:i + 4]
            # Use one world's side to move as the perspective; keep worlds with that turn.
            persp = chess.Board(group[0]).turn
            group = [f for f in group if chess.Board(f).turn == persp]
            moves = sorted({m for f in group for m in chess.Board(f).pseudo_legal_moves},
                           key=lambda m: m.uci())
            for cp, floor in ((300.0, 0.0), (500.0, 0.0), (500.0, 300.0)):
                ref = _reference(group, moves, persp, cp, floor)
                got = misty_patches.risk_table(group, moves, persp, cp, floor)
                for k, r in ref.items():
                    g = got[k]
                    self.assertEqual(g[:3], r[:3], (k, group, cp, floor))
                    self.assertAlmostEqual(g[3], r[3], places=6)
                    checked += 1
        self.assertGreater(checked, 1000)

    def test_illegal_move_is_unused(self):
        got = misty_patches.risk_table([chess.STARTING_FEN], [chess.Move.from_uci("e2e5")],
                                       chess.WHITE, 300, 0)
        self.assertEqual(got["e2e5"][0], 0)


if __name__ == "__main__":
    unittest.main()
