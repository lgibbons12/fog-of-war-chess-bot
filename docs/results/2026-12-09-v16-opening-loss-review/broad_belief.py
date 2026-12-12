"""Check whether V16's broad belief contains the two decisive recaptures."""
import json
from pathlib import Path
from time import perf_counter

import chess
import fow_rust  # Load the local native module before the vendor path.

from bot.agents import REGISTRY
from bot.agents.misty_sf_agent import MistySfAgent
from bot.deep_search import see_move
from referee import FowBoard, position_key

REPLAYS = Path("replays/v16-opening-budget")
CASES = {
    "white": (36, "e2e6", "f7e6", "h2g3"),
    "black": (15, "e7g5", "f3g5", None),
}


def audit(side: str) -> None:
    """Rebuild the broader belief on the observations available at the root."""
    target, chosen, recapture, baseline = CASES[side]
    ours = side == "white"
    game = json.loads((REPLAYS / f"variant-{side}.json").read_text())
    agent = REGISTRY["msf_om2tg_hidden"](ours, 180, 2, 500, strict=True)
    truth = FowBoard()
    for frame in game["frames"][:target + 1]:
        if frame["move"]:
            move = chess.Move.from_uci(frame["move"])
            if truth.turn == ours:
                agent.record(move)
            truth.push(move)
        agent.observe(frame[side])

    boards = agent._boards(2048)
    chosen = chess.Move.from_uci(chosen)
    recapture = chess.Move.from_uci(recapture)
    matching = recaptures = severe = legal = 0
    key = position_key(truth)
    for board in boards:
        if position_key(board) == key:
            matching += 1
        if not board.is_pseudo_legal(chosen):
            continue
        legal += 1
        if see_move(board, chosen) <= -300:
            severe += 1
        board.push(chosen)
        try:
            recaptures += board.is_pseudo_legal(recapture)
        finally:
            board.pop()

    output = {"side": side, "ply": target, "belief_size": agent.enum.size,
              "sample_size": len(boards), "actual_board_in_sample": bool(matching),
              "chosen_move": chosen.uci(), "legal_boards": legal,
              "actual_reply_legal_boards": recaptures, "static_loss_at_least_300_cp": severe}
    if baseline:
        alternative = chess.Move.from_uci(baseline)
        output["baseline_move"] = baseline
        output["baseline_static_loss_at_least_300_cp"] = sum(
            board.is_pseudo_legal(alternative) and see_move(board, alternative) <= -300
            for board in boards)
    if side == "black":
        # Compare the strongest V16 alternatives without using the true board
        # to find them. Actual-board exchange is added afterward for diagnosis.
        agent._engine_thread.join(timeout=5)
        agent.engine = agent._engine_ready
        moves = agent.tracker.legal_moves()
        MistySfAgent._scored_move(agent, moves, perf_counter() + 5, agent.enum.size)
        alternatives = sorted(
            (move for move in agent.last_keys if move != chosen),
            key=agent.last_keys.__getitem__, reverse=True)[:4]
        output["v16_shortlist"] = []
        for candidate in (chosen, *alternatives):
            exchanges = [see_move(board, candidate) for board in boards
                         if board.is_pseudo_legal(candidate)]
            output["v16_shortlist"].append({
                "move": truth.san(candidate),
                "uci": candidate.uci(),
                "v16_score": agent.last_keys.get(candidate),
                "static_loss_at_least_300_cp": sum(value <= -300 for value in exchanges),
                "actual_static_exchange_cp": see_move(truth, candidate),
            })
    print(json.dumps(output), flush=True)


if __name__ == "__main__":
    for replay_side in CASES:
        audit(replay_side)
