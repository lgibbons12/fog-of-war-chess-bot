"""Replay quizzes: would agent X still play our arena losing moves?

``python -m harness.replay_quiz AGENT --games FILE [FILE ...] [--window 5] [--seed 0] [--workers 4] [--out DIR]``

For every lost game in the compact arena files (one game per line, the format of
``arena-loss-analysis/data/v3-games-part*.txt``: ``id|when|W/B|opp|oppv|result|reason|uci moves|think tenths``),
the quiz replays the real game for AGENT on our side:

- AGENT gets exactly the observation strings the arena sent us, ply by ply, and a
  clock rebuilt from the recorded think times (180 s + 2 s a move).
- On each of our plies it is asked for a move (``_select``), and then told that the
  move actually played in the arena was played (``record``). So the history it sees
  is always the real one, and its internal belief follows the real game.
- On the last ``window`` of our moves (the losing move and the ones just before it)
  its choice is compared with the real move. Where it differs, both moves are scored
  on the true board (harness only; the bot never sees it):
  ``king``: the opponent can take our king right away;
  ``hang``: the most material the opponent can win with one capture, counting a
  recapture by us (pawn 1, knight/bishop 3, rook 5, queen 9; ``hang >= 3`` means a
  piece or more left for nothing);
  ``queen``: our queen can be taken for profit;
  ``king2`` ("loses next turn"): the king isn't capturable right away, but the opponent
  has a reply after which every move of ours leaves the king capturable (a forced king
  capture). v7's first arena losses were decided by such moves, which ``king`` and
  ``hang`` both pass (``docs/results/2026-12-07-v7-first-losses/``).

Scores printed at the end:

- **Losing moves avoided**: the agent's move on the final ply does not leave the king
  capturable (on the true board).
- **Bad earlier moves fixed**: earlier moves in the window that left ``hang >= 3``,
  where the agent's move keeps the king safe and hangs less.
- **Earlier moves made worse**: the agent's different move leaves the king capturable
  or hangs at least 3 more than the real move did.
- **Losses with an escape**: losing move avoided, or a bad earlier move fixed.
- **Lost-next-turn moves fixed**: earlier moves in the window with ``king2``, where the
  agent's move has neither ``king`` nor ``king2``. **Made lost-next-turn**: the agent's
  different move has ``king2`` (or ``king``) where the real move had neither.
- **Losses with a real escape**: the final move avoided with no ``king2`` either, or a
  ``king2`` earlier move fixed.

Limits (read before trusting a number): after the agent diverges we still feed the
real game, because the opponent's reply to a different move is unknown. So "fixed"
means "this move was better on the spot," not "the game would have been saved."
Agents that search to a deadline (Misty and its hybrids) depend on machine speed and
the seed; run 2 or 3 seeds for a decision. The arena's own Misty is the control:
``misty`` should mostly repeat its own losing moves.

Per-loss rows go to ``DIR/<agent>_seed<S>.jsonl`` and the score block to
``DIR/<agent>_seed<S>.txt``.
"""
from __future__ import annotations

import argparse
import contextlib
import io
import json
import multiprocessing
import os
from pathlib import Path
import sys
import time
import traceback

import chess

from bot.agent import NoLegalMoves
from bot.agents import REGISTRY
from referee import FowBoard, fow_moves, observation

BASE_SECONDS = 180.0
INCREMENT_SECONDS = 2.0
VALUES = {chess.PAWN: 1, chess.KNIGHT: 3, chess.BISHOP: 3, chess.ROOK: 5, chess.QUEEN: 9, chess.KING: 0}


def load_games(paths: list[str], include_ids: set[str] | None = None) -> list[dict]:
    """Read compact arena game lines; keep only games we lost (optionally only ``include_ids``)."""
    games = []
    for path in paths:
        for line in Path(path).read_text().splitlines():
            line = line.strip()
            if not line:
                continue
            gid, when, color, opp, oppv, result, reason, moves, thinks = line.split("|")
            ours_white = color == "W"
            lost = (result == "0-1" and ours_white) or (result == "1-0" and not ours_white)
            if not lost or (include_ids and gid not in include_ids):
                continue
            games.append({"id": gid, "when": when, "white": ours_white, "opp": opp, "oppv": oppv,
                          "reason": reason, "moves": moves.split(),
                          "thinks": [int(x) / 10 for x in thinks.split(".")] if thinks else []})
    return games


def forced_king_capture(board: FowBoard, us: chess.Color) -> bool:
    """Opponent to move on ``board``: is there a reply after which every move of ours leaves our king capturable?

    A reply that leaves the opponent's own king capturable doesn't count (we would just
    take it). We having no move at all counts as forced. ``board`` is restored.
    """
    them = not us
    for reply in fow_moves(board):
        board.push(reply)
        try:
            own = board.king(them)
            if own is not None and board.is_attacked_by(us, own):
                continue
            escaped = False
            for ours in fow_moves(board):
                board.push(ours)
                king = board.king(us)
                escaped = king is not None and not board.is_attacked_by(them, king)
                board.pop()
                if escaped:
                    break
            if not escaped:
                return True
        finally:
            board.pop()
    return False


def judge(board: FowBoard, move: chess.Move, us: chess.Color) -> dict:
    """Score ``move`` on the true ``board`` (our turn): king capturable, lost next turn, material hung, queen hung.

    ``hang`` is the best single capture for the opponent after the move: victim value,
    minus the capturer's value when we can recapture on that square; never below 0.
    Pure: ``board`` is not changed.
    """
    if move not in fow_moves(board):
        return {"legal": False, "king": True, "king2": True, "hang": 99, "queen": False}
    after = board.copy(stack=False)
    after.push(move)
    king = after.king(us)
    king_capturable = king is None or after.is_attacked_by(not us, king)
    best, queen = 0, False
    for reply in fow_moves(after):
        victim = after.piece_at(reply.to_square)
        if victim is None or victim.color != us or victim.piece_type == chess.KING:
            continue
        attacker = after.piece_at(reply.from_square)
        nxt = after.copy(stack=False)
        nxt.push(reply)
        gain = VALUES[victim.piece_type]
        if nxt.is_attacked_by(us, reply.to_square):
            gain -= VALUES[attacker.piece_type]
        gain = max(gain, 0)
        best = max(best, gain)
        if victim.piece_type == chess.QUEEN and gain > 0:
            queen = True
    king2 = king_capturable or forced_king_capture(after, us)
    return {"legal": True, "king": king_capturable, "king2": king2, "hang": best, "queen": queen}


def quiz_game(task: tuple) -> dict:
    """Replay one lost game for ``agent_name`` and quiz it on the last ``window`` of our moves.

    Invariant: the agent only ever sees ``observation(board, our side)`` strings and a clock;
    the true board is used only by ``judge``. Agent stderr is swallowed.
    """
    agent_name, game, window, seed = task
    us = chess.WHITE if game["white"] else chess.BLACK
    moves = [chess.Move.from_uci(u) for u in game["moves"]]
    our_plies = [k for k in range(len(moves)) if (k % 2 == 0) == game["white"]]
    quiz_plies = set(our_plies[-window:])
    final_ply = our_plies[-1] if our_plies else -1
    row = {"id": game["id"], "opp": game["opp"], "color": "W" if game["white"] else "B",
           "plies": len(moves), "final_ply": final_ply, "quiz": [], "error": None}
    started = time.perf_counter()
    sink = io.StringIO()
    try:
        with contextlib.redirect_stderr(sink):
            agent = REGISTRY[agent_name](us, BASE_SECONDS, INCREMENT_SECONDS, seed, strict=False)
            board = FowBoard()
            clock = BASE_SECONDS
            for ply, real in enumerate(moves):
                agent.observe(observation(board, us))
                if board.turn == us:
                    t0 = time.perf_counter()
                    try:
                        chosen = agent._select(clock)
                    except NoLegalMoves:
                        chosen = None
                    think = time.perf_counter() - t0
                    if ply in quiz_plies:
                        entry = {"ply": ply, "real": real.uci(), "agent": chosen.uci() if chosen else None,
                                 "think": round(think, 3), "same": chosen == real,
                                 "real_judge": judge(board, real, us)}
                        if chosen is not None and chosen != real:
                            entry["agent_judge"] = judge(board, chosen, us)
                        row["quiz"].append(entry)
                    agent.record(real)
                    spent = game["thinks"][ply] if ply < len(game["thinks"]) else 0.0
                    clock = max(clock - spent, 0.5) + INCREMENT_SECONDS
                else:
                    # Both players observe every ply; nothing else to do on the opponent's ply.
                    pass
                board.push(real)
    except Exception:
        row["error"] = traceback.format_exc(limit=5)
    row["seconds"] = round(time.perf_counter() - started, 1)
    return row


def classify(row: dict) -> dict:
    """Per-loss verdicts from the quiz entries (see module docstring for definitions)."""
    out = {"final_avoided": False, "final_avoided2": False, "final_same": None, "bad_earlier": 0,
           "fixed_earlier": 0, "worse_earlier": 0, "diverged_earlier": 0,
           "king2_earlier": 0, "king2_fixed": 0, "king2_made": 0}
    for entry in row["quiz"]:
        real, alt = entry["real_judge"], entry.get("agent_judge")
        if entry["ply"] == row["final_ply"]:
            out["final_same"] = entry["same"]
            out["final_avoided"] = alt is not None and alt["legal"] and not alt["king"]
            out["final_avoided2"] = out["final_avoided"] and not alt.get("king2", True)
            continue
        lost2 = real.get("king2", False) and not real["king"]
        out["king2_earlier"] += lost2
        if alt is not None:
            if lost2 and not alt["king"] and not alt.get("king2", True):
                out["king2_fixed"] += 1
            if not real.get("king2", False) and not real["king"] and (alt["king"] or alt.get("king2", False)):
                out["king2_made"] += 1
        bad = real["hang"] >= 3
        out["bad_earlier"] += bad
        if alt is None:
            continue
        out["diverged_earlier"] += 1
        if bad and not alt["king"] and alt["hang"] < real["hang"]:
            out["fixed_earlier"] += 1
        if alt["king"] or alt["hang"] >= real["hang"] + 3:
            out["worse_earlier"] += 1
    out["escape"] = out["final_avoided"] or out["fixed_earlier"] > 0
    out["escape2"] = out["final_avoided2"] or out["king2_fixed"] > 0
    return out


def score_block(agent: str, seed: int, window: int, rows: list[dict]) -> str:
    """Short plain-text score for one agent and seed."""
    verdicts = [classify(r) for r in rows if not r["error"]]
    n = len(verdicts)
    errors = sum(1 for r in rows if r["error"])
    final = sum(v["final_avoided"] for v in verdicts)
    same = sum(1 for v in verdicts if v["final_same"])
    bad = sum(v["bad_earlier"] for v in verdicts)
    fixed = sum(v["fixed_earlier"] for v in verdicts)
    diverged = sum(v["diverged_earlier"] for v in verdicts)
    worse = sum(v["worse_earlier"] for v in verdicts)
    earlier = sum(len(r["quiz"]) - 1 for r in rows if not r["error"] and r["quiz"])
    escape = sum(v["escape"] for v in verdicts)
    final2 = sum(v["final_avoided2"] for v in verdicts)
    k2 = sum(v["king2_earlier"] for v in verdicts)
    k2_fixed = sum(v["king2_fixed"] for v in verdicts)
    k2_made = sum(v["king2_made"] for v in verdicts)
    k2_games = sum(1 for v in verdicts if v["king2_earlier"])
    escape2 = sum(v["escape2"] for v in verdicts)
    thinks = [e["think"] for r in rows for e in r["quiz"]]
    lines = [
        f"Replay quiz: {agent} (seed {seed}, last {window} of our moves, {n} losses, {errors} errors)",
        f"  Losing moves avoided:   {final}/{n}  (same move as the arena: {same}/{n})",
        f"  Bad earlier moves fixed: {fixed}/{bad}  (earlier moves that hung 3+ points)",
        f"  Earlier moves changed:  {diverged}/{earlier}, made worse: {worse}",
        f"  Losses with an escape:  {escape}/{n}",
        f"  Losing moves avoided, not lost next turn either: {final2}/{n}",
        f"  Lost-next-turn moves fixed: {k2_fixed}/{k2}  (in {k2_games} losses); made lost-next-turn: {k2_made}",
        f"  Losses with a real escape: {escape2}/{n}",
        f"  Think in quiz plies:    mean {sum(thinks) / max(len(thinks), 1):.2f} s, max {max(thinks, default=0):.2f} s",
    ]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("agent", choices=sorted(REGISTRY))
    parser.add_argument("--games", nargs="+", required=True, help="compact arena game files")
    parser.add_argument("--ids", nargs="*", default=None, help="only these game ids")
    parser.add_argument("--window", type=int, default=5, help="our last N moves to quiz (default 5)")
    parser.add_argument("--seed", type=int, nargs="+", default=[0])
    parser.add_argument("--workers", type=int, default=os.cpu_count())
    parser.add_argument("--out", default="replays/quiz")
    args = parser.parse_args(argv)

    games = load_games(args.games, set(args.ids) if args.ids else None)
    Path(args.out).mkdir(parents=True, exist_ok=True)
    for seed in args.seed:
        tasks = [(args.agent, g, args.window, seed) for g in games]
        started = time.perf_counter()
        if args.workers <= 1:
            rows = [quiz_game(t) for t in tasks]
        else:
            with multiprocessing.Pool(args.workers) as pool:
                rows = list(pool.imap(quiz_game, tasks, chunksize=1))
        for r in rows:
            r["verdict"] = classify(r)
        stem = Path(args.out) / f"{args.agent}_seed{seed}"
        stem.with_suffix(".jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
        block = score_block(args.agent, seed, args.window, rows)
        block += f"\n  Wall time: {time.perf_counter() - started:.0f} s ({args.workers} workers)"
        stem.with_suffix(".txt").write_text(block + "\n")
        print(block, flush=True)
        for r in rows:
            if r["error"]:
                print(f"  ERROR {r['id']}: {r['error'].strip().splitlines()[-1]}", file=sys.stderr)


if __name__ == "__main__":
    main()
