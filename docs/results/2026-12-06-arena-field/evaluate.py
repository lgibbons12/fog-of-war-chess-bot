"""Run from the repository root with PYTHONPATH=. and the fetch or evaluate argument."""
from collections import Counter
import json
from multiprocessing import Pool
from pathlib import Path
import subprocess
import sys
import time
from urllib.parse import urlencode

from bot.agents import REGISTRY
from harness.arena_data import NEUMAN_ID, iter_positions, parse_replay
from harness.arena_diagnose import loses
from referee import fow_moves, observation

OUT = Path(__file__).resolve().parent
CACHE = Path("data/arena-field-dec06")
TEAMS = ("Knight Vision", "In Pawn Sight", "441A")


def get(route):
    """Use the course public read API with sequential requests and retry backoff."""
    time.sleep(1.1)
    return json.loads(subprocess.check_output([
        "curl", "-fsSL", "--retry", "4", "--max-time", "30",
        "https://6s890.lids.mit.edu" + route]))


def save(path, data):
    path.write_text(json.dumps(data, indent=2) + "\n")


def fetch():
    """Freeze match rows up to the first page and sample recent same-version games by color."""
    CACHE.mkdir(parents=True, exist_ok=True)
    players = get("/api/leaderboard")["players"]
    versions = {p["name"]: p["activeVersion"] for p in players}
    save(OUT / "leaderboard.json", [{k: p[k] for k in ("name", "id", "rating", "activeVersion",
         "activeRecord")} for p in players])
    query = dict(player=NEUMAN_ID, colors="any", sort="played", order="desc", limit=100)
    games = {}
    while True:
        page = get("/api/games?" + urlencode(query))
        games.update((g["id"], g) for g in page["games"])
        if not page["nextCursor"]:
            break
        query["cursor"] = page["nextCursor"]
    save(OUT / "matches.json", list(games.values()))
    counts = Counter()
    selected = []
    for g in games.values():
        side = "white" if g["whitePlayerId"] == NEUMAN_ID else "black"
        other = "black" if side == "white" else "white"
        team = g[other]
        if (team not in TEAMS or counts[team, side] >= 3 or g["reason"] != "King capturable"
                or g[other+"Version"] != versions[team] or g[side+"Version"] != versions["NeuMan"]):
            continue
        path = CACHE / (g["id"] + ".json")
        if not path.exists():
            save(path, get("/api/games/" + g["id"]))
        selected.append(g["id"])
        counts[team, side] += 1
    save(OUT / "sample.json", selected)
    print(len(games), counts, flush=True)


def evaluate(game_id):
    """Give Misty historical observations and clocks and score its choices on the hidden board."""
    replay = json.loads((CACHE / (game_id + ".json")).read_text())
    g = parse_replay(replay)
    side = g.white_id == NEUMAN_ID
    agent = REGISTRY["misty_clock"](side, 180, 2, 31, strict=True)
    rows = []
    for ply, (board, played, _) in enumerate(iter_positions(g)):
        frame = replay["frames"][ply]
        view = observation(board, side)
        assert view == frame["white" if side else "black"]
        agent.observe(view)
        if board.turn != side:
            continue
        choice = agent._select(frame["clocks"][0 if side else 1])
        legal = fow_moves(board)
        assert choice in legal and played in legal
        rows.append(dict(game=g.id, team=g.black if side else g.white, ply=ply,
                         played=played.uci(), selected=choice.uci(),
                         historical_loss=loses(board, played), misty_loss=loses(board, choice),
                         safe_available=any(not loses(board, m) for m in legal),
                         phase=agent.last_decision["clock_phase"]))
        agent.record(played)
    return rows


if __name__ == "__main__":
    if sys.argv[1] == "fetch":
        fetch()
    elif sys.argv[1] == "evaluate":
        ids = json.loads((OUT / "sample.json").read_text())
        CACHE.mkdir(parents=True, exist_ok=True)
        for game_id in ids:
            path = CACHE / (game_id + ".json")
            if not path.exists():
                save(path, get("/api/games/" + game_id))
        with Pool(4) as pool:
            rows = pool.map(evaluate, ids)
        save(OUT / "decisions.json", [r for game in rows for r in game])
