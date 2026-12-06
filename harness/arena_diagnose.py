"""Step 4 Part B: what did v1's particle tracker believe on our arena moves?

``python -m harness.arena_diagnose REPLAY_DIR --player ID --out OUTDIR [--seed S] [--agent NAME] [--workers N]``

For each arena replay in REPLAY_DIR where team ID played, a fresh particle
agent (``--agent``, default ``particle_ev100``) is fed our side's observations and the recorded
clocks. At each of our plies it scores every legal move exactly as v1 does
(``_select``), but the **recorded** move is what gets played (``record``), so
its beliefs follow the real game. The arena ran unseeded, so these are
v1-like beliefs, not v1's exact ones.

Truth (the replay's ``board``) is used only for scoring, never fed to the agent.
Per decision it records: the played move's ``p_loss``, the minimum ``p_loss``
over non-known-loss moves, whether the played move really left our king
capturable, how many legal moves were truly safe and the best ``p_loss``
among them, and, for losing moves, each true attacker's square and type and
the particle weight that had that piece type on that square.

Writes ``diagnosis.jsonl`` (one record per decision) and ``diagnosis.md``.
"""
from __future__ import annotations

import argparse
from collections import defaultdict
import json
from multiprocessing import Pool
from pathlib import Path

import chess

from bot.agents import REGISTRY
from bot.particles import NO_REPETITIONS
from referee import FowBoard, fow_moves, observation, outcome

BUCKETS = ((0.0, 0.0), (0.0, 0.01), (0.01, 0.05), (0.05, 0.2), (0.2, 1.0))
BUCKET_NAMES = ("0", "(0,.01]", "(.01,.05]", "(.05,.2]", ">.2")


def bucket(p: float) -> int:
    """Index into BUCKETS; bucket 0 is exactly zero, the rest are (lo, hi]."""
    if p == 0.0:
        return 0
    for i, (lo, hi) in enumerate(BUCKETS[1:], start=1):
        if lo < p <= hi:
            return i
    return len(BUCKETS) - 1


def loses(board: FowBoard, move: chess.Move) -> bool:
    """True iff ``move`` (by the side to move) leaves the mover's king capturable."""
    board.push(move)
    result = outcome(board, NO_REPETITIONS)
    board.pop()
    return result is not None and result[1] == "King capturable"


def attackers(board: FowBoard, move: chess.Move) -> list[tuple[int, str]]:
    """(square, piece symbol) of every enemy piece that can capture our king after ``move``."""
    mover = board.turn
    board.push(move)
    king = board.king(mover)
    found = sorted({(m.from_square, board.piece_at(m.from_square).symbol())
                    for m in fow_moves(board) if m.to_square == king})
    board.pop()
    return found


def diagnose_game(replay: dict, player: str, seed: int, agent_name: str = "particle_ev100") -> list[dict]:
    """Decision records for ``player``'s side of one replay (see module docstring)."""
    side = chess.WHITE if replay["whitePlayerId"] == player else chess.BLACK
    key = "white" if side == chess.WHITE else "black"
    tc = replay.get("timeControl") or {"baseSeconds": 180.0, "incrementSeconds": 2.0}
    agent = REGISTRY[agent_name](side, tc["baseSeconds"], tc["incrementSeconds"], seed)
    truth = FowBoard()
    frames = replay["frames"]
    records = []
    for p, frame in enumerate(frames):
        if p > 0:
            truth.push(chess.Move.from_uci(frame["move"]))
        assert observation(truth, side) == frame[key], f"{replay['id']} ply {p}: observation mismatch"
        agent.observe(frame[key])
        if p + 1 >= len(frames) or (p % 2 == 0) != (side == chess.WHITE):
            continue
        played = chess.Move.from_uci(frames[p + 1]["move"])
        agent._select(frame["clocks"][0 if side == chess.WHITE else 1])
        decision = agent.last_decision
        scores = {m: (r, pl) for m, r, pl in agent.last_scores}
        if played not in scores:
            raise AssertionError(f"{replay['id']} ply {p}: {played} not in our legal moves")
        truly_safe = [m for m in scores if not loses(truth, m)]
        record = {
            "game": replay["id"], "ply": p, "side": key, "move": played.uci(),
            "mode": decision["particle_mode"],
            "p_loss": scores[played][1],
            "known_loss": scores[played][0].known_loss,
            "min_safe_p_loss": decision["min_safe_p_loss"],
            "legal": len(scores), "non_losing": decision["non_losing_moves"],
            "truly_safe": len(truly_safe),
            "best_truly_safe_p_loss": min((scores[m][1] for m in truly_safe), default=None),
            "lost": loses(truth, played),
            "particles": None if agent.particles is None else len(agent.particles.particles()),
        }
        if record["lost"]:
            parts = [] if agent.particles is None else agent.particles.particles()
            record["attackers"] = [
                {"square": chess.square_name(sq), "piece": sym,
                 "particle_weight": sum(pt.weight for pt in parts
                                        if (pc := pt.board.piece_at(sq)) is not None and pc.symbol() == sym)}
                for sq, sym in attackers(truth, played)]
        records.append(record)
        agent.record(played)
    return records


def _diagnose_path(job: tuple[str, str, int, str]) -> list[dict]:
    path, player, seed, agent_name = job
    return diagnose_game(json.loads(Path(path).read_text()), player, seed, agent_name)


def _fmt(value: float | None) -> str:
    """Three decimals, or a dash for None (e.g. no non-losing move existed)."""
    return "—" if value is None else f"{value:.3f}"


def summarize(records: list[dict]) -> str:
    """Markdown tables: calibration by bucket, and one row per losing move."""
    games = sorted({r["game"] for r in records})
    lines = [f"# Arena diagnosis ({len(games)} games, {len(records)} decisions)", "",
             "## Calibration of the played move's p_loss (particles mode only)", "",
             "| bucket | moves | predicted losses (sum p) | actual losses |", "|---|---|---|---|"]
    rows = defaultdict(lambda: [0, 0.0, 0])
    for r in records:
        if r["mode"] != "particles":
            continue
        row = rows[bucket(r["p_loss"])]
        row[0] += 1
        row[1] += r["p_loss"]
        row[2] += r["lost"]
    for i, name in enumerate(BUCKET_NAMES):
        n, s, a = rows[i]
        lines.append(f"| {name} | {n} | {s:.2f} | {a} |")
    modes = defaultdict(int)
    for r in records:
        modes[r["mode"]] += 1
    lines += ["", f"Decision modes: {dict(modes)}", "",
              "## Losing moves", "",
              "| game | ply | move | p_loss | min safe p_loss | non-losing / legal | truly safe | best truly-safe p_loss | attackers (particle weight on that piece) |",
              "|---|---|---|---|---|---|---|---|---|"]
    for r in records:
        if not r["lost"]:
            continue
        att = ", ".join(f"{a['piece']}{a['square']} ({a['particle_weight']:.2f})" for a in r.get("attackers", []))
        best = "—" if r["best_truly_safe_p_loss"] is None else f"{r['best_truly_safe_p_loss']:.3f}"
        lines.append(f"| {r['game']} | {r['ply']} | {r['move']} | {_fmt(r['p_loss'])} | "
                     f"{_fmt(r['min_safe_p_loss'])} | {r['non_losing']}/{r['legal']} | {r['truly_safe']} | {best} | {att} |")
    lost = [r for r in records if r["lost"]]
    unseen = sum(all(a["particle_weight"] == 0 for a in r.get("attackers", [])) for r in lost)
    no_safe = sum(r["truly_safe"] == 0 for r in lost)
    lines += ["", f"Losing moves: {len(lost)}. With every true attacker absent from all particles: {unseen}. "
              f"With no truly safe move available: {no_safe}. "
              f"Where p_loss was 0: {sum(r['p_loss'] == 0 for r in lost)}."]
    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("replays", type=Path)
    parser.add_argument("--player", required=True, help="team ID from /api/leaderboard")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--agent", default="particle_ev100")
    parser.add_argument("--workers", type=int, default=1)
    args = parser.parse_args()
    paths = []
    for path in sorted(args.replays.glob("*.json")):
        replay = json.loads(path.read_text())
        if args.player in (replay.get("whitePlayerId"), replay.get("blackPlayerId")):
            paths.append(str(path))
    jobs = [(p, args.player, args.seed, args.agent) for p in paths]
    if args.workers > 1:
        with Pool(args.workers) as pool:
            parts = pool.map(_diagnose_path, jobs)
    else:
        parts = [_diagnose_path(job) for job in jobs]
    records = [r for part in parts for r in part]
    args.out.mkdir(parents=True, exist_ok=True)
    with open(args.out / "diagnosis.jsonl", "w") as f:
        for r in records:
            f.write(json.dumps(r) + "\n")
    (args.out / "diagnosis.md").write_text(summarize(records))
    print(summarize(records))


if __name__ == "__main__":
    main()
