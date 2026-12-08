"""Per-stage timing of the obscuro agent over one game (dev only, not submitted).

Wraps Misty's stages with wall-clock timers and records GT-CFR iterations and the Rust
solver's component breakdown per move. Usage (inside a Linux container, PYTHONPATH=repo):

    python scripts/profile_obscuro_stages.py [opponent] [plies] [seed] [out.json]

Prints a per-move table and totals to stdout; writes raw rows to out.json if given.
"""
from __future__ import annotations

import json
import os
import sys
import time
from collections import defaultdict

import chess

from referee import FowBoard, observation
from bot.agents import REGISTRY
from bot.agents.obscuro_agent import _setup_misty_env

_setup_misty_env(1, 16)
import fow_chess.engine_v2 as ev2  # noqa: E402
import fow_chess.cfr.gt_cfr as gtc  # noqa: E402

TIMES: dict[str, float] = defaultdict(float)
MOVE: dict = {}


def _timed(name, fn):
    def wrapper(*args, **kwargs):
        t = time.perf_counter()
        try:
            return fn(*args, **kwargs)
        finally:
            dt = time.perf_counter() - t
            TIMES[name] += dt
            MOVE[name] = MOVE.get(name, 0.0) + dt
    return wrapper


def _patch() -> None:
    orig_solve = ev2.solve_multiroot_rust_tree

    def solve(*args, **kwargs):
        t = time.perf_counter()
        sol = orig_solve(*args, **kwargs)
        MOVE["solve"] = MOVE.get("solve", 0.0) + time.perf_counter() - t
        MOVE["iters"] = sol.iterations
        MOVE["nodes"] = sol.total_tree_nodes
        MOVE["roots"] = sol.n_roots
        MOVE["components_ms"] = dict(sol.component_ms or {})
        return sol

    ev2.solve_multiroot_rust_tree = solve
    E = ev2.EngineV2
    for name in ("choose_move", "_commit_material_check", "_catastrophe_prune",
                 "observe_own_move", "observe_opp_move", "_carryover_blueprint_values",
                 "_carryover_blueprint_reach"):
        setattr(E, name, _timed(name, getattr(E, name)))
    S = ev2.EngineV2Strategy
    S.pick_move = _timed("pick_move", S.pick_move)


def main(opp: str = "baseline", plies: int = 80, seed: int = 1, out: str | None = None) -> None:
    _patch()
    board = FowBoard()
    bots = [REGISTRY[os.environ.get("PROFILE_AGENT", "obscuro")](chess.WHITE, 180, 2, seed), REGISTRY[opp](chess.BLACK, 180, 2, seed)]
    clocks = [180.0, 180.0]
    rows = []
    for _ in range(plies):
        for side, bot in zip((chess.WHITE, chess.BLACK), bots):
            if side == chess.WHITE:
                MOVE.clear()
                t = time.perf_counter()
            bot.observe(observation(board, side))
            if side == chess.WHITE:
                obs_t = time.perf_counter() - t
        i = 0 if board.turn else 1
        if i == 0:
            MOVE.clear()
        t = time.perf_counter()
        mv = bots[i].choose_move(clocks[i])
        dt = time.perf_counter() - t
        clocks[i] += 2 - dt
        if i == 0:
            row = {"ply": len(board.move_stack), "total": dt, "observe": obs_t,
                   "P": getattr(bots[0], "_last_size", None), "par": list(gtc._par_stats), **MOVE}
            gtc._par_stats[:] = [0, 0, 0]
            rows.append(row)
            cm = row.get("components_ms", {})
            print(f"ply {row['ply']:3d} total={dt:5.2f} obs={obs_t:4.2f} pick={row.get('pick_move', 0):5.2f} "
                  f"solve={row.get('solve', 0):5.2f} commit={row.get('_commit_material_check', 0):5.2f} "
                  f"prune={row.get('_catastrophe_prune', 0):5.2f} iters={row.get('iters')} nodes={row.get('nodes')} "
                  f"roots={row.get('roots')} sf={cm.get('sf_eval', 0) + cm.get('sf_children', 0):.0f}ms "
                  f"eq={cm.get('eq_pass', 0):.0f}ms sel={cm.get('select_leaf', 0):.0f}ms "
                  f"kluss={cm.get('kluss', 0):.0f}ms exp={cm.get('expand_seed', 0):.0f}ms P={row['P']} par={row['par']}", flush=True)
        board.push(mv)
        if board.king(chess.WHITE) is None or board.king(chess.BLACK) is None:
            break
    n = len(rows)
    keys = ["total", "observe", "pick_move", "solve", "_commit_material_check", "_catastrophe_prune"]
    print("mean over", n, "moves:", {k: round(sum(r.get(k, 0) for r in rows) / max(n, 1), 3) for k in keys})
    comp = defaultdict(float)
    for r in rows:
        for k, v in r.get("components_ms", {}).items():
            comp[k] += v / max(n, 1)
    print("mean solver components (ms):", {k: round(v) for k, v in comp.items()})
    print("mean iters:", sum(r.get("iters") or 0 for r in rows) / max(n, 1))
    if out:
        with open(out, "w") as f:
            json.dump(rows, f, indent=1)


if __name__ == "__main__":
    a = sys.argv[1:]
    main(a[0] if a else "baseline", int(a[1]) if len(a) > 1 else 80, int(a[2]) if len(a) > 2 else 1,
         a[3] if len(a) > 3 else None)
