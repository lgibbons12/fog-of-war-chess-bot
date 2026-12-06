# Human reading: start here

Plain-language catch-up notes for the team. They summarize; the detailed records live in `docs/`. Read them in order:

1. [Where we are](01-where-we-are.md): what the bot does, how it did on the arena, and what we learned.
2. [Arena data](02-arena-data.md): our training data, what a replay contains, and how to download it.
3. [Plan and roles](03-plan-and-roles.md): the calendar to Dec 11/13, who does what, and how we decide to upload.

Last updated 2026-12-05 by Liam (with Claude Code).

> **Update, Dec 5.** The v2 opponent model and all the Step 4 tools are built and on `main`: replays in `data/arena/` (download with `transformer_bot.download_replays`; see note 02), the scoring tool, the fitting script, and the `hunter` test opponent. The model predicts arena moves much better than uniform, **but it didn't make the bot play better**, locally or when rerun on our 712 arena games (ADR 0023). The plan for Dec 6–10 is being revised, so **check with Liam before starting on your part.** Results: `docs/results/2026-12-05-*`.

## Where the details live

| You want | Look in |
|---|---|
| Why we made a decision | `docs/adr/` (one file per decision; the index is `docs/adr/README.md`) |
| What happened, in order | `docs/log.md` |
| Experiment numbers and raw outputs | `docs/results/` |
| What we're building now | `docs/step-4-opponent-model.md` (the current spec) |
| Rules for working in the repo | `AGENTS.md` |
