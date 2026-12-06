# Arena data: our training data and how to get it

## What data we have

| Source | What it is | Size | Where |
|---|---|---|---|
| **Arena public replays** (the main dataset) | Every completed arena game between any teams, with the **true board** at every ply | 311,304 games as of Nov 30, and growing | Download it; see below |
| **Our download** (Dec 5) | 10,105 recent public replays, every one checked frame by frame | 245 MB unzipped | `data/arena/` (local only); **get the zip from Liam**, see below |
| Our own arena games | All of NeuMan's games, plus our bot's stderr logs for the first 30 | 712 as of Dec 5 | `data/arena-neuman/` (in the same zip); logs in `docs/results/2026-11-29-arena-first-30/` |
| Local harness games | Our bots against each other and against `baseline`/`random` About 24,500 saved replays from Steps 1–3 | `replays/` (local only); regenerate with `harness.cli --save-replays` |
| JJ's self-play | Transformer self-play games | See `transformer_bot/TRAINING.md` | `data/` (local only) |

The staff allow using the public replays. We'll say so in the paper.

**Why the public replays matter.** They show how strong teams actually move, which is exactly what our bot gets wrong. Local games only show how *our* bots and the baseline move.

## What a replay contains

`GET https://6s890.lids.mit.edu/api/games/<id>` returns JSON with these fields:

- `white`, `black`: team names. `whitePlayerId`, `blackPlayerId`: stable team IDs. `whiteVersion`, `blackVersion`: which upload played.
- `result`: `"1-0"`, `"0-1"` or `"1/2-1/2"`. `reason`: for example `"King capturable"`.
- `frames`: one entry per position, starting with the initial position. Frame `p` has:
  - `board`: the true board, 64 characters in a1, b1, …, h8 order. Uppercase is White, lowercase is Black, `-` is empty.
  - `white`, `black`: what each side saw **before ply `p`**. Same encoding, plus `?` for hidden squares.
  - `move`: the UCI move that produced this frame (ply `p−1`); `null` in frame 0.
  - `clocks`: `[white_seconds, black_seconds]`.

Every frame can be rebuilt exactly by replaying the moves with `referee.py`. We checked all 1,687 frames of our 30 games: the board and both observations match.

```python
import json, chess
from referee import FowBoard, observation
replay = json.load(open("replays/arena-2026-11-29/3dp3p2zn.json"))
board = FowBoard()
for frame in replay["frames"][1:]:
    board.push(chess.Move.from_uci(frame["move"]))
    assert observation(board, chess.WHITE) == frame["white"]
```

**For training an opponent model,** each (board before the move, move played, mover's team) is one example. A model trained on true boards can only be *used* inside the particle tracker, because that's the one place the bot has full (guessed) boards. A model of "what would this player do given what they see" can use the `white`/`black` observation strings instead.

## Getting the data (start here)

**The replays are not in git** (`data/` is gitignored; 245 MB is too big). Liam shares a zip, `arena-replays.zip`, with the exact files Step 4 used: `data/arena/` (10,105 games plus `manifest.json`) and `data/arena-neuman/` (our 712 games).

1. Download the zip from the link Liam sends.
2. Unzip it **at the repo root**, so you get `data/arena/*.json` and `data/arena-neuman/*.json`. If it unzips into an extra folder, move the two folders into `data/`.
3. Check it:

   ```sh
   .venv/bin/python -m harness.opponent_score --model features --workers 8
   ```

   It should print a held-out nll of about **2.851**, the same as `docs/results/2026-12-05-opponent-fit/` § Full-data refit. If it does, you have the same data, the same split, and the same weights as the rest of us.

Don't commit the zip or the folders.

## How to download (only if you need newer games)

Official docs: <https://www.mit.edu/~6.7980/fow/api.html>. Every read endpoint is **public**; no login is needed.

**Be polite to the server.** The docs ask for at most **one request per second**, sequential requests, and caching of completed games. Downloading 10,000 replays therefore takes about 3 hours.

**The easy way** is JJ's downloader. It paces requests, retries, and caches, so you can rerun it to resume:

```sh
.venv/bin/python -m transformer_bot.download_replays --count 10000 --pages 100 --output data/arena
```

(Windows: `.venv/Scripts/python.exe`.) `data/` is gitignored, so downloads never get committed.

**Useful endpoints:**

| Endpoint | What it gives |
|---|---|
| `/api/games?sort=played&order=desc&limit=100&colors=fixed` | One page of games, newest first. Pass `nextCursor` back as `cursor` for the next page. |
| `/api/games?player=<team id>&colors=any` | One team's games, either color. NeuMan's ID is `2495f56711c3fd61a6b981c4fea890b4`. |
| `/api/games/<id>` | The full replay |
| `/api/leaderboard` | Every team's name, ID, rating and record |

**Our own bot's stderr logs** are the one thing that needs a credential: `GET /api/games/<id>/logs` with the header `Authorization: Bearer <team token>`. They only work for games our team played. Ask Liam for the token, then put it in a `.env` file at the repo root as `TEAM_TOKEN=...`. `.env` is gitignored. Never paste the token into code, commits or the zip.

## Caveats

- **Team strength varies a lot,** from a rating of 834 to 2262. Fitting to everyone averages strong and weak play. Filtering or weighting by rating is a legitimate choice, but write down which one you made.
- **Teams change their bots between versions.** A team's style in old games may not match its current bot.
- **Test on games the model wasn't fit on.** Otherwise the score looks better than the model really is. Step 4 fits on the oldest 80% of games and tests on the newest 20%, which is closest to "how will next week's arena play". Games involving our own team are always held out (ADR 0022).
- **Some games end abnormally** (crashes, protocol failures). JJ's downloader skips anything that didn't end for a normal reason.
