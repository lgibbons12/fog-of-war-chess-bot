"""Step 4 Part A: load arena replays, split them by time, and iterate over their moves.

Replays are the JSON returned by ``GET /api/games/<id>`` (one file per game, as
written by ``transformer_bot.download_replays``). Truth from replays is only
ever used by the harness: nothing here may be imported by ``bot/``.

Invariants:
- ``load_replays`` returns games sorted by (createdAt, id), each verified by
  rebuilding every frame's ``board`` from the move list with ``FowBoard``.
- ``split_by_time`` is deterministic, puts every game involving a team in
  ``always_held_out`` in the held-out set, and otherwise holds out the newest
  ``held_out_fraction`` of games, so every other held-out game is at least as
  new as every fitting game.
"""
from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path
from typing import Iterator

import chess

from referee import FowBoard

NEUMAN_ID = "2495f56711c3fd61a6b981c4fea890b4"
NORMAL_REASONS = {"King capturable", "Threefold repetition", "50-move rule",
                  "No legal moves", "Move limit reached"}


@dataclass(frozen=True)
class Game:
    """One verified arena game: ids, teams, and the UCI move list (ply order)."""
    id: str
    created_at: str
    white: str
    black: str
    white_id: str | None
    black_id: str | None
    moves: tuple[str, ...]
    result: str
    reason: str
    white_version: int | None = None
    black_version: int | None = None


def board_string(board: FowBoard) -> str:
    """The replay's 64-char ``board`` encoding of ``board`` (a1..h8, '-' empty)."""
    return "".join(board.piece_at(sq).symbol() if board.piece_at(sq) else "-" for sq in chess.SQUARES)


def parse_replay(replay: dict) -> Game:
    """Verify ``replay`` frame by frame and return it as a ``Game``.

    Raises ``ValueError`` if it ended abnormally, has fewer than 2 frames, or a
    rebuilt board differs from the recorded one.
    """
    if replay.get("reason") not in NORMAL_REASONS or "failedSide" in replay:
        raise ValueError(f"abnormal end: {replay.get('reason')!r}")
    frames = replay.get("frames") or []
    if len(frames) < 2:
        raise ValueError("fewer than 2 frames")
    board = FowBoard()
    if board_string(board) != frames[0]["board"]:
        raise ValueError("frame 0 is not the start position")
    moves = []
    for p, frame in enumerate(frames[1:], start=1):
        move = chess.Move.from_uci(frame["move"])
        board.push(move)
        if board_string(board) != frame["board"]:
            raise ValueError(f"board mismatch at ply {p}")
        moves.append(frame["move"])
    return Game(replay["id"], replay["createdAt"], replay["white"], replay["black"],
                replay.get("whitePlayerId"), replay.get("blackPlayerId"), tuple(moves),
                replay.get("result", ""), replay["reason"], replay.get("whiteVersion"),
                replay.get("blackVersion"))


def load_replays(directory: Path) -> tuple[list[Game], dict[str, str]]:
    """All valid games in ``directory/*.json`` sorted by (createdAt, id), plus {file: skip reason}."""
    games, skipped = [], {}
    for path in sorted(Path(directory).glob("*.json")):
        try:
            games.append(parse_replay(json.loads(path.read_text())))
        except (ValueError, KeyError, json.JSONDecodeError) as error:
            skipped[path.name] = str(error)
    games.sort(key=lambda g: (g.created_at, g.id))
    return games, skipped


def split_by_time(games: list[Game], held_out_fraction: float = 0.2,
                  always_held_out: frozenset[str] = frozenset({NEUMAN_ID})) -> tuple[list[Game], list[Game]]:
    """(fit, held_out): the newest ``held_out_fraction`` of games are held out (ADR 0022).

    Games involving a team in ``always_held_out`` are held out whatever their
    date and don't count toward the fraction. Input order doesn't matter.
    """
    if not 0.0 < held_out_fraction < 1.0:
        raise ValueError("held_out_fraction must be in (0, 1)")
    ordered = sorted(games, key=lambda g: (g.created_at, g.id))
    pinned = [g for g in ordered if g.white_id in always_held_out or g.black_id in always_held_out]
    rest = [g for g in ordered if not (g.white_id in always_held_out or g.black_id in always_held_out)]
    cut = len(rest) - round(len(rest) * held_out_fraction)
    return rest[:cut], rest[cut:] + pinned


def iter_positions(game: Game) -> Iterator[tuple[FowBoard, chess.Move, str | None]]:
    """Yield (board before the move, move, mover's team id) for every ply of ``game``.

    The same board object is yielded each time and advanced afterwards, so
    callers must not keep or mutate it (copy it if needed).
    """
    board = FowBoard()
    for ply, uci in enumerate(game.moves):
        move = chess.Move.from_uci(uci)
        mover = game.white_id if ply % 2 == 0 else game.black_id
        yield board, move, mover
        board.push(move)
