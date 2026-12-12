"""Audit tactical swings against the actual boards in two completed replays."""
from collections import Counter
import json
from pathlib import Path
from time import perf_counter

import chess

from bot.deep_search import material, see_move
from bot.opponent_belief_tree import advance, initial_belief
from referee import FowBoard, fow_moves, observation, position_key


RESULTS = Path("docs/results/2026-12-09-v16-opening-budget")
REPLAYS = Path("replays/v16-opening-budget")


def analyze(side: str) -> None:
    game = json.loads((REPLAYS / f"variant-{side}.json").read_text())
    lines = (RESULTS / f"variant-{side}-turns.jsonl").read_text().splitlines()
    decisions = {row["ply"]: row for line in lines if "baseline" in (row := json.loads(line))}
    focus = {"white": {34, 36, 54, 56}, "black": {1, 7, 9, 15, 29, 53, 55}}[side]
    color = side == "white"
    board = FowBoard()
    worlds = initial_belief()
    width = 48
    history = []
    predicted = hit = override_predicted = override_hit = 0

    for ply, frame in enumerate(game["frames"][1:]):
        move = chess.Move.from_uci(frame["move"])
        ours = board.turn == color
        before = observation(board, color)
        after = board.copy(stack=False)
        after.push(move)
        next_frame = game["frames"][ply + 2] if ply + 2 < len(game["frames"]) else None
        reply = chess.Move.from_uci(next_frame["move"]) if next_frame else None
        row = decisions.get(ply)
        override = row is not None and row["baseline"] != row["move"]
        if row and row["replies"] and reply:
            predicted += 1
            hit += reply.uci() in row["replies"]
            if override:
                override_predicted += 1
                override_hit += reply.uci() in row["replies"]

        if ours and (ply in focus or override):
            key = position_key(board)
            baseline = chess.Move.from_uci(row["baseline"]) if row else None
            record = {
                "color": side, "ply_index": ply, "move_number": board.fullmove_number,
                "move": board.san(move), "baseline": board.san(baseline) if baseline else None,
                "material_before_cp": material(board, color),
                "actual_static_exchange_cp": see_move(board, move),
                "baseline_static_exchange_cp": see_move(board, baseline) if baseline else None,
                "actual_reply": after.san(reply) if reply else None,
                "reply_uci": reply.uci() if reply else None,
                "reply_piece_visible_before": before[reply.from_square] != "?" if reply else None,
                "reply_piece_visible_after": observation(after, color)[reply.from_square] != "?" if reply else None,
                "depth": row["depth"] if row else None,
                "tree_replies": row["replies"] if row else {},
                "tree_scores": ({m: v for m, v in row["scores"].items()
                                 if m in (row["move"], row["baseline"])} if row else {}),
                "offline_belief_worlds": len(worlds),
                "offline_truth_in_beam": any(position_key(world.board) == key for world in worlds),
                "offline_truth_in_search_six": any(position_key(world.board) == key for world in worlds[:6]),
            }
            if not next_frame:
                survivors = []
                for alternative in fow_moves(board):
                    child = board.copy(stack=False)
                    child.push(alternative)
                    king = child.king(color)
                    if king is not None and not child.is_attacked_by(not color, king):
                        survivors.append(alternative.uci())
                record["final_king_safe_alternatives"] = survivors
            print(json.dumps(record))

        board.push(move)
        view = (frame[side], move if ours else None)
        history.append(view)
        # Audit the same beam logic with ample time. Live deadline truncation can
        # produce a different belief, so the membership fields are offline evidence.
        worlds = advance(worlds, view, color, width, perf_counter() + 30, keep_history=True)
        if not worlds and width == 48:
            width = 144
            worlds = initial_belief()
            for entry in history:
                worlds = advance(worlds, entry, color, width, perf_counter() + 30, keep_history=True)
    print(json.dumps({"color": side, "depths": dict(Counter(row["depth"] for row in decisions.values())),
                      "reply_matches": hit, "turns_with_logged_reply": predicted,
                      "override_reply_matches": override_hit,
                      "overrides_with_logged_reply": override_predicted}))


if __name__ == "__main__":
    for replay_side in ("white", "black"):
        analyze(replay_side)
