"""Score opportunity-conditioned middlegame tendencies by team, version and chronological half."""
from collections import defaultdict
from dataclasses import asdict
import gzip
import json
from pathlib import Path

from bot.misty_clock import game_phase
from harness.arena_data import iter_positions, parse_replay
from harness.misty_middlegame import OUT
from harness.scout_opponents import decisions
from referee import observation

VERSIONS = {"441A": 2, "Knight Vision": 37, "In Pawn Sight": 14, "Troup": 8, "smusebots": 12}
DIRECTORIES = ("middlegame-scout", "arena-field-dec06", "misty-scout", "misty-troup", "misty-smusebots")


def opportunities(d):
    """Each pair indicates whether a decision offered the opportunity and whether it was missed."""
    threatened = d.threat_at_start == "unrecognized"
    return {
        "hidden_threat_unanswered": (threatened and d.safe_alternative, d.unrecognized_loss or not d.visibly_safe_reply),
        "walk_into_hidden_attack": (d.threat_at_start == "none" and d.safe_alternative, d.unrecognized_loss),
        "visible_exposure": (d.has_choice, not d.visibly_safe_reply),
        "pass_free_piece": (d.free_capture, not d.took_free_capture),
    }


def main():
    """Deduplicate games and split each version by whole games with at least one middlegame turn."""
    paths = {p.stem: p for folder in DIRECTORIES for p in (Path("data") / folder).glob("*.json")
             if p.stem != "manifest"}
    rows = defaultdict(list)
    skipped = {}
    for path in paths.values():
        try:
            game = parse_replay(json.loads(path.read_text()))
        except (KeyError, ValueError) as exc:
            skipped[path.name] = str(exc)
            continue
        if not any(name in VERSIONS and VERSIONS[name] == version for name, version in
                   ((game.white, game.white_version), (game.black, game.black_version))):
            continue
        for ply, ((board, move, _), d) in enumerate(zip(iter_positions(game), decisions(game), strict=True)):
            if d.name not in VERSIONS or d.version != VERSIONS[d.name]:
                continue
            if game_phase(observation(board, board.turn), board.turn, ply) != "middlegame":
                continue
            rows[d.name].append((game.created_at, game.id, ply, move.uci(), d))
    OUT.mkdir(exist_ok=True, parents=True)
    summary = {}
    with gzip.open(OUT / "scout-turns.jsonl.gz", "wt") as f:
        for team, turns in sorted(rows.items()):
            turns.sort(key=lambda x: x[:3])
            ids = list(dict.fromkeys(x[1] for x in turns))
            earlier = set(ids[:len(ids)//2])
            buckets = defaultdict(list)
            for _, gid, ply, uci, d in turns:
                half = "early" if gid in earlier else "late"
                print(json.dumps(dict(**asdict(d), ply=ply, move=uci, half=half)), file=f)
                for metric, (eligible, event) in opportunities(d).items():
                    if eligible:
                        buckets[metric, half].append((gid, event))
            summary[team] = dict(version=VERSIONS[team], games=ids, moves=len(turns), metrics={
                metric: {half: dict(opportunities=len(buckets[metric, half]),
                                    events=sum(e for _, e in buckets[metric, half]),
                                    event_games=len({g for g, e in buckets[metric, half] if e}))
                         for half in ("early", "late")}
                for metric in opportunities(turns[0][-1])})
    (OUT / "scout-summary.json").write_text(json.dumps(dict(teams=summary, skipped=skipped), indent=2))


if __name__ == "__main__":
    main()
