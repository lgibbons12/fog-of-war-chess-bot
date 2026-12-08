# AGENTS.md — Fog of War Chess Bot (MIT 6.7980, Fall 2026)

Context for coding agents working in this repo. Read this file in full before changing anything.

## What this project is

- We are building a bot for the MIT 6.7980 Fog of War Chess Challenge, a course project. Our team is AJ Sachwitz, Liam Gibbons, and JJ Detweiler.
- Work proceeds in **numbered steps**. Each step has a spec in `docs/` (`docs/step-<n>-*.md`). Results and issues go in `docs/log.md`. Decisions go in `docs/adr/` as Architecture Decision Records (see below).
- **Implement only the current step's spec.** Don't add strategy, optimizations, or features from later steps.
- A human reviews every step before the next one starts.

## Planned architecture (for orientation only; do not build ahead)

0. Agent interface and in-process harness (`docs/step-0-spec.md`, done).
1. Safety agent: greedy captures plus possibility-based king safety (`docs/step-1-safety.md`, done).
2. Possibility tracker: per-enemy-piece, history-consistent reachable squares (`docs/step-2-possibility.md`, done).
3. Particle tracker: weighted full boards, filtered with the referee's `observation()` (`docs/step-3-particles.md`, done; gate passed, see ADR 0019).
4. Opponent model fit to arena replays (`docs/step-4-opponent-model.md`, approved; ADRs 0020–0022). v1 went 0–30 on the arena, so this replaces the planned Stockfish step.
5. Stockfish integration and decision experiments (deferred).

Since Dec 7 the arena line is the Misty hybrid (ADR 0036): Misty's search, our worst-case king check, a particle refill of Misty's board list, and the fixes listed in `docs/results/2026-12-07-consolidation/SUMMARY.md`. It is experimental and not covered by an approved step spec.

Design principle: **possibility (worst case) decides king safety; probability (particles) ranks moves among the safe ones.**

## Game rules that matter for code (verified from `referee.py` and the official Rules page)

- **Observation.** A 64-character string in a1, b1, …, h8 order. Uppercase is White, lowercase is Black, `-` is a visible empty square, `?` is hidden.
  - We see our own pieces plus every destination of our pseudo-legal moves.
  - The opponent's move is never announced.
- **Observations arrive before every ply, to both players.** That includes right after our own move. `observe()` must tolerate several calls between moves.
- **No check or checkmate.** A move that leaves the mover's king capturable loses immediately. Castling through or into attack is legal. Having no legal moves is a loss. There is no stalemate draw and no insufficient-material draw.
- **Draws.** Threefold repetition, the 50-move rule, and the 1,000-ply arena cap. The local referee's default cap is 10,000; our harness uses 1,000.
- **Castling rights and en passant are not in observations.** The bot tracks them itself. `uniform_random.ObservationTracker` already does this correctly.
- **Protocol.**
  - Input: `fow`, then `w|b <base> <inc>`.
  - Reply `ready` within 15 s.
  - Observation lines and clock lines arrive; reply to a clock line with `move <uci>`.
  - **Any other stdout line forfeits the game.** Diagnostics go to stderr only.
- **Resources.** 180 s + 2 s per move, on 2 cores and 4 GiB. The whole process tree is paused off-turn. Nothing persists between games.

## Hard invariants (violations are blocking bugs)

1. **No information leakage.**
   - Code under `bot/` receives only observation strings and clock floats.
   - It must never import `harness/` or read true boards.
   - `bot/` may import the referee's *rule functions* (`FowBoard`, `fow_moves`, `observation`), because later steps apply them to hypothetical boards.
2. **Reuse the referee; don't reimplement rules.**
   - Import `FowBoard`, `fow_moves`, `observation`, `outcome`, and `position_key` from `referee.py`.
   - If behavior seems to need a rule reimplementation, stop and ask.
3. **Don't modify the starter files at the repo root:** `referee.py`, `baseline.py`, `uniform_random.py`, `test_uniform_random.py`, and everything in `starters/`. They are the reference implementation.
4. **Determinism.**
   - All randomness comes from `random.Random(seed)` instances that are passed in explicitly.
   - Never use the global `random` module, time-based seeds, or set/dict iteration order that affects choices.
   - Ports of the starter bots must make exactly the same RNG calls in the same order.
5. **The harness is faithful to the referee.**
   - The in-process harness must follow `referee.run_match`'s loop order exactly.
   - The equivalence test (harness vs subprocess referee, frame by frame) must always pass.
6. **Submission compatibility.**
   - Everything under `bot/`, plus `referee.py`, must run with only the standard library, `chess==1.11.2`, and the libraries the course runtime preinstalls: NumPy 2.3.5, PyTorch 2.10.0+cpu, JAX/jaxlib 0.11.2, ONNX Runtime 1.24.2, ONNX 1.20.1 (ADR 0021).
   - Existing agents and the v2 feature model stay standard-library-only.
   - Don't add any other runtime dependency without asking.
   - Dev-only tools such as pytest go in `requirements-dev.txt`.

## Repo layout

```
referee.py, baseline.py, uniform_random.py   # starter reference code (do not edit)
starters/                                    # starter kit (do not edit)
bot/          # submitted code (see "Submission zip layout" below)
harness/      # local experiments only, never submitted
tests/        # our tests
docs/specs/   # step specs (source of truth for what to build)
replays/      # generated output, gitignored
```

### Submission zip layout

Code under `bot/` imports itself as `bot.*`, so the zip keeps `bot/` as a folder:

```
run.sh        # top-level entry: cd "$(dirname "$0")" && exec python3 -u -m bot.protocol --agent <name>
referee.py    # copied from the repo root
bot/          # the bot/ package as-is (bot/run.sh is for running from inside the repo)
```

**Arena agent: `hybrid_all_diag`** (registry name; arena v7 since Dec 7, ADR 0036; previously `hybrid_rerank_refill_diag`, `particle_ev100_prior10`, `misty`, `particle_ev100`). Build the zip with `scripts/package.sh hybrid_all_diag` (the script's default is `misty`). Before uploading, run `scripts/check_package.sh`, which needs Linux/macOS or WSL. It unzips the build and plays one referee game in each color against `baseline.py`.

**Every arena upload adds a section to [`docs/uploads.md`](docs/uploads.md)** (version, registry agent, what changed vs the previous upload, why, the evidence beforehand with ADR links, and the arena result), plus an upload ADR. The current arena agent is `msf_cd_bc` (v12, ADR 0060).

## Commands

`referee.run_match` is POSIX-only: it uses `select` on pipes, `os.killpg`, and process groups. Tests that start the subprocess referee skip on Windows: `tests/test_equivalence.py`, the referee half of `tests/test_protocol.py`, and two starter tests in `test_uniform_random.py`. A step is done only when the full suite passes on Linux or macOS.

### Linux / macOS

```sh
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt -r requirements-dev.txt
.venv/bin/python -m pytest tests test_uniform_random.py     # full suite: ours + starter tests
.venv/bin/python -m harness.cli random baseline --pairs 200 --seed 0
```

Running the official referee locally:

```sh
.venv/bin/python referee.py --trusted-local --white '<cmd>' --black '<cmd>' --max-plies 1000 --output replays/x.json
```

### Windows (WSL for the full suite)

The repo's `.venv` on Windows is a uv-managed Windows venv (`.venv/Scripts/`). It is fine for the harness and non-referee tests:

```sh
uv pip install -r requirements.txt -r requirements-dev.txt --python .venv/Scripts/python.exe
.venv/Scripts/python.exe -m pytest tests          # referee-based tests skip here
.venv/Scripts/python.exe -m harness.cli random baseline --pairs 200 --seed 0
```

Run the full suite inside WSL (Ubuntu), using a separate Linux venv kept outside the repo so it doesn't clash with the Windows `.venv`:

```sh
# one-time setup, inside WSL
python3 -m venv ~/.venvs/fow
~/.venvs/fow/bin/pip install -r requirements.txt -r requirements-dev.txt

# from the repo checkout under /mnt/c/...
~/.venvs/fow/bin/python -m pytest tests test_uniform_random.py
```

From a Windows shell, the same suite runs as a one-liner:

```sh
wsl.exe -d Ubuntu -- bash -lc 'cd "<repo path under /mnt/c>" && ~/.venvs/fow/bin/python -m pytest tests test_uniform_random.py -p no:cacheprovider'
```

Packaging from Windows: `bash ./scripts/package.sh` works from `cmd` or PowerShell, where `bash` is WSL's bash calling the Windows `.venv`. The package check must run inside WSL, with the Linux venv passed explicitly:

```sh
wsl.exe -d Ubuntu -- bash -lc 'cd "<repo path under /mnt/c>" && PYTHON=~/.venvs/fow/bin/python bash scripts/check_package.sh'
```

`bot/run.sh` and the zip's `run.sh` call `python3` from `PATH`, which has no `chess` unless a venv is active. Tests therefore launch the bot with `sys.executable` (see `tests/test_protocol.py`) rather than via `run.sh`.

## Conventions

- **Python ≥ 3.10**, type hints on public functions, `from __future__ import annotations`.
- Prefer explicit, boring code over clever abstractions. Small pure functions, no metaprogramming.
- Tests use `unittest.TestCase`-compatible style so both pytest and unittest can run them.
- Every non-trivial function gets a docstring stating its invariants.
- Don't commit replays, virtualenvs, or large generated files.

## How to work

- **The spec is the source of truth.** If it is ambiguous, contradicts the code, or seems wrong, **stop and ask**. Don't guess. List the ambiguity and your proposed resolution.
- Don't present untested code as working. Run the tests and include the output.
- When reporting results, distinguish:
  - **verified**: you ran it;
  - **assumed**: you inferred it from reading code;
  - **unverified**: a hypothesis.
- At the end of a step, report:
  1. Files changed.
  2. Test output.
  3. The "Report back" items listed in the spec.
  4. Any deviations from the spec, and why.
  5. Open questions.
- Ask before any destructive change: deleting files, rewriting history, or editing starter files.

## Decision records (ADRs)

We will write a paper from this project, so every significant decision is recorded in `docs/adr/`. `docs/adr/README.md` defines when to write one; use `docs/adr/template.md`.

- **When you make or propose a decision, write the ADR in the same change.** That includes resolving a spec ambiguity or conflict, deviating from a spec, choosing between agent variants, changing measurement or seeding, or adopting or rejecting an approach based on experiments.
- **Record negative results** (gates that fail, rejected variants) with status `Rejected` or `Accepted` as appropriate. They belong in the paper.
- **Be honest about who decided.** Use `Decided by: Claude Code` and `Status: Proposed` for calls you made yourself; a human moves it to `Accepted` after review.
- **Cite evidence** with the verified/assumed/unverified labels, seeds, pair counts, and CIs, and link the `docs/log.md` section.
- **Never rewrite an accepted ADR's decision.** Write a new ADR that supersedes it.
- Add each new ADR to the index in `docs/adr/README.md`, and list new ADRs in the end-of-step report.

## Experiment results

**Save the outputs of every experiment run you'd cite** (batches, matrices, timing runs, ablations) under `docs/results/YYYY-MM-DD-<short-name>/`, following `docs/results/README.md`.

- Include the raw outputs so the tables can be regenerated, plus a `README.md` with the exact command, the machine, the findings with verified/assumed/unverified labels, and links to the ADRs and log sections that use them.
- Add the folder to the index in `docs/results/README.md`.
- `docs/log.md` and ADRs cite these folders rather than copying every number.