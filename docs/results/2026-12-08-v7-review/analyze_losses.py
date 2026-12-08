"""Classify v7's arena games from public replays + our private stderr.

python -I docs/results/2026-12-08-v7-review/analyze_losses.py --replays data/arena-v7 --logs arena-logs \
    --out docs/results/2026-12-08-v7-review

Writes games.tsv (one row per game), losses.jsonl (details of each loss) and
v7-games.txt (compact quiz format: id|when|W/B|opp|oppv|result|reason|moves|think tenths).
Harness-only analysis: uses true boards.
"""
from __future__ import annotations
import argparse, json, pathlib, sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3]))
import chess
from referee import FowBoard, fow_moves, observation

TEAM = "NeuMan"
VAL = {chess.PAWN: 1, chess.KNIGHT: 3, chess.BISHOP: 3, chess.ROOK: 5, chess.QUEEN: 9, chess.KING: 0}


def material(board, color):
    return sum(VAL[p.piece_type] for p in board.piece_map().values() if p.color == color)


def diag(log_path):
    rows = {}
    if not log_path.exists():
        return rows
    for line in log_path.read_text(encoding="utf-8", errors="replace").splitlines():
        parts = line.split()
        if parts and parts[0] == "HDIAG":
            kv = dict(p.split("=", 1) for p in parts[1:] if "=" in p)
            rows[int(kv["p"])] = kv
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--replays", default="data/arena-v7")
    ap.add_argument("--logs", default="arena-logs")
    ap.add_argument("--out", default="docs/results/2026-12-08-v7-review")
    a = ap.parse_args()
    lb = json.load(open(pathlib.Path(a.replays) / "leaderboard.json"))["players"]
    rating = {p["name"]: round(p["rating"]) for p in lb if p.get("rating") is not None}
    out = pathlib.Path(a.out)
    tsv, losses, compact = [], [], []
    for path in sorted(pathlib.Path(a.replays).glob("*.json")):
        if path.name == "leaderboard.json":
            continue
        g = json.loads(path.read_text())
        white = g["white"] == TEAM
        us = chess.WHITE if white else chess.BLACK
        side = "white" if white else "black"
        opp = g["black"] if white else g["white"]
        oppv = g["blackVersion"] if white else g["whiteVersion"]
        res = g["result"]
        outcome = "D" if res == "1/2-1/2" else ("W" if (res == "1-0") == white else "L")
        frames = g["frames"]
        moves = [f["move"] for f in frames[1:]]
        # think time per ply from clock deltas (+2 s increment)
        thinks = []
        for k in range(1, len(frames)):
            mover = 0 if (k - 1) % 2 == 0 else 1
            before, after = frames[k - 1]["clocks"][mover], frames[k]["clocks"][mover]
            thinks.append(max(0, round((before - after + 2.0) * 10)))
        compact.append("|".join([g["id"], g["createdAt"][:16], "W" if white else "B", opp, str(oppv), res,
                                 g["reason"], " ".join(moves), ".".join(map(str, thinks))]))
        logs = list(pathlib.Path(a.logs).glob(f"{g['id']}_{side}_v*.txt"))
        hd = diag(logs[0]) if logs else {}
        board = FowBoard()
        mat_hist, our_think = [], []
        boards = [board.copy(stack=False)]
        for k, u in enumerate(moves):
            if board.turn == us:
                our_think.append(thinks[k] / 10)
            board.push(chess.Move.from_uci(u))
            boards.append(board.copy(stack=False))
            mat_hist.append(material(board, us) - material(board, not us))
        last_mover_us = (len(moves) - 1) % 2 == (0 if white else 1)
        row = {"id": g["id"], "when": g["createdAt"][:16], "color": "W" if white else "B", "opp": opp,
               "opp_rating": rating.get(opp), "outcome": outcome, "reason": g["reason"], "plies": len(moves),
               "final_clock": frames[-1]["clocks"][0 if white else 1],
               "max_think": max(our_think, default=0), "mat_end": mat_hist[-2] if len(mat_hist) > 1 else 0,
               "mat_min": min(mat_hist, default=0)}
        tsv.append(row)
        if outcome != "L":
            continue
        # Loss details: position before our final move.
        k = len(moves) - 1
        info = {**row, "ended_on_our_move": last_mover_us}
        if last_mover_us:
            pre = boards[k]
            final = chess.Move.from_uci(moves[k])
            obs = observation(pre, us)
            king_sq = pre.king(us)
            info["in_hidden_check"] = pre.is_attacked_by(not us, king_sq)
            safe = []
            for mv in fow_moves(pre):
                b2 = pre.copy(stack=False); b2.push(mv)
                ks = b2.king(us)
                if ks is not None and not b2.is_attacked_by(not us, ks):
                    safe.append(mv.uci())
            info["n_legal"] = len(list(fow_moves(pre)))
            info["n_safe"] = len(safe)
            post = boards[k + 1]
            ks = post.king(us)
            attackers = list(post.attackers(not us, ks)) if ks is not None else []
            info["attackers"] = [f"{post.piece_at(s).symbol()}{chess.square_name(s)}" for s in attackers]
            info["attacker_visible_before"] = [obs[s] != "?" for s in attackers]
            info["final_move"] = moves[k]
            info["final_is_king_move"] = pre.piece_at(final.from_square).piece_type == chess.KING
            info["final_is_capture"] = pre.piece_at(final.to_square) is not None
            # was the attacker's line already there (pre-existing) or did our move open it?
            info["pre_attacked_target"] = pre.is_attacked_by(not us, final.to_square) if info["final_is_king_move"] else None
            # opponent's previous move
            info["opp_last_move"] = moves[k - 1] if k >= 1 else None
            d = hd.get(k, {})
            info["p_loss_logged"] = float(d["pl"]) if "pl" in d else None
            info["worlds"] = int(d["w"]) if "w" in d else None
            info["particles"] = int(d["n"]) if "n" in d else None
            info["refilled"] = int(d["rf"]) if "rf" in d else None
            # material 10 of our moves before the end
            info["mat_10_before"] = mat_hist[max(0, k - 20)]
        losses.append(info)
    cols = list(tsv[0].keys())
    (out / "games.tsv").write_text("\t".join(cols) + "\n" + "\n".join("\t".join(str(r[c]) for c in cols) for r in tsv) + "\n")
    (out / "losses.jsonl").write_text("".join(json.dumps(l) + "\n" for l in losses))
    (out / "v7-games.txt").write_text("\n".join(compact) + "\n")
    print(f"{len(tsv)} games, {len(losses)} losses")


if __name__ == "__main__":
    main()
