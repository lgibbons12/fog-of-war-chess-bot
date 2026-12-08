# Handoff (Dec 8, ~19:45 UTC)

For a new Claude session taking over on AJ's laptop. Read `AGENTS.md` first. The Dec 7 handoff that this file replaced is kept as `HANDOFF-dec7.md`. The upload history is in `docs/uploads.md`.

## Arena

- **Live: v12 = `msf_cd_bc`**, uploaded about 19:30 UTC Dec 8 (ADR 0060).
  - Zip: `C:\Users\AJSac\Desktop\fog-of-war-chess-bot\.claude\worktrees\overnight-wave1\dist\msf_cd_bc.zip`
  - sha256 `44543a9d25019a6305ea3367586435877668becc8cf95edf9dce50a4c6f0ba6a`, 82,184,837 bytes
  - Built from commit `be29bb7` via `git -c core.autocrlf=false archive` with LF endings, then `scripts/package.sh msf_cd_bc`. Copy `bot/engine_bin/` in from a worktree that has the Stockfish 19 Linux binary, e.g. `.claude/worktrees/modest-goldberg-3961b4`.
- v11 `msf_cd` ended at 30-0-12 (public API), Elo 1282 (leaderboard, ~19:20 UTC).
- Public record: `https://6s890.lids.mit.edu/api/games?white=NeuMan&colors=any`. No token is needed; see `docs/results/2026-12-08-arena-by-version/fetch.py`.
- **Never read `.arena_token` without AJ's OK.**

## Running on Azure: opponent-model data generation (ADRs 0058, 0059)

- **Code:** branch `claude/project-thread-03xwzp` (worktree `.claude/worktrees/modest-hodgkin-43e606`) and `opp-model-dec8` (worktree `.claude/worktrees/opp-model`). Scripts are in `scripts/opp_model/`: `make_list_all.py`, `azure_gen.py`, `gen.py`, `gen_boot.py`, `train_linear.py`.
- **Resource groups** (as of ~19:40 UTC): `fow-gen-20261208-124446-vr9s8q8u` (pass 1, old) and `fow-gen-20261208-141507-r8n1i6ed` (pass 2), with containers `genNNN-k`.
- **Pass 2 driver:** PID 6188, log `replays/opp-model/azure-1700b.log`, started with:
  ```
  python -I -u scripts/opp_model/azure_gen.py replays/opp-model/rest1700.jsonl replays/opp-model/games-dec5 --shards 32 --memory 16 --out replays/opp-model/azure-1700b --timeout-min 600
  ```
  It collects the results itself and deletes its own group when it finishes.
- **Pass 1 collector:** log `replays/opp-model/collect-old.log`. Results go to `replays/opp-model/azure-1700`. The collector deletes the old group when it is done (ADR 0059 § Decision 1).
- **Monitoring:** check the groups and containers with the Azure CLI:
  ```
  C:\Users\AJSac\AppData\Roaming\uv\tools\azure-cli\Scripts\python.exe -m azure.cli group list -o table
  C:\Users\AJSac\AppData\Roaming\uv\tools\azure-cli\Scripts\python.exe -m azure.cli container list -o table
  ```
- **Leftover groups:** if a driver dies, its group keeps holding the quota. Delete the group with `... group delete -n <group> --yes`, or use `azure_match.py --cleanup`.
- The student subscription is at its quota in all 5 allowed regions.

## Opponent-model training stages (ADR 0058, coordinator schedule)

1. Trial linear fit on the first 744 game-sides. Output: `replays/opp-model/linear-1700-partial`.
2. Refit at about 3,500 game-sides, then about 6,500, then all of them (about 9,600 game-sides from the Dec 5 dump). Each refit is checked against the previous model.
3. Port the gen.py hit-flag fix to `opp-model-dec8` if that branch stays the main line (ADR 0059).
4. Wire the model into `msf_cd_bc` as a board weighting: the `msf_om1` / prior idea, ADR 0058.
5. Then: quiz on the 111 lost positions, an Azure match vs `msf_cd_bc`, and an upload decision **by Dec 11**.

## Branches

- **`claude/project-thread-dxybhe`** (= `claude/project-thread-ghqpmi`): v12 code (`be29bb7`) plus ADRs 0056, 0057, 0060, `docs/uploads.md`, the wave 2 results and this file.
- **`claude/project-thread-03xwzp`:** opponent model (ADRs 0058, 0059). Built on `be29bb7`.
- **`adr-dec8`:** ADRs 0037–0053, `docs/bots/README.md`, `HANDOFF-dec8.md`. Not merged to `main`.
- **`claude/project-thread-j2lbq5` (`msf_om1`):** **not on this laptop and not on origin.** Its bundle (`om1.bundle`) was never saved here, so it has to be recreated or fetched from the session that made it.

## Next steps

1. Watch v12 for forfeits and sub-second games, which would mean Stockfish is missing.
2. Finish opponent-model data and training (above).
3. Run the quiz, then an Azure match vs `msf_cd_bc`.
4. Decide on an upload by Dec 11, and add a section to `docs/uploads.md` plus an upload ADR.
