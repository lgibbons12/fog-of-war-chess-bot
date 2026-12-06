# Human reading: start here

Plain-language catch-up notes for the team. They summarize; the detailed records live in `docs/`. Read them in order:

1. [Where we are](01-where-we-are.md): what the bot does, how it did on the arena, and what we learned.
2. [Arena data](02-arena-data.md): our training data, what a replay contains, and how to download it.
3. [Plan and roles](03-plan-and-roles.md): the calendar to Dec 11/13, who does what, and how we decide to upload.

Last updated 2026-12-06 by Liam (with Claude Code).

> **Update, Dec 6: new plan and roles.** v2, the fitted opponent model, is built but didn't make the bot play better (ADR 0023). The new plan is in [Plan and roles](03-plan-and-roles.md):
> - **AJ:** reuse the fitted model to help choose *our* moves.
> - **JJ:** train the transformer on arena replays as a second version of the same idea.
> - **Liam (with Claude Code):** better guesses about hidden pieces, uploads, and the report skeleton.
>
> **First step for everyone:** get the replay zip from Liam and check it ([Arena data](02-arena-data.md) § Getting the data).

## Where the details live

| You want | Look in |
|---|---|
| Why we made a decision | `docs/adr/` (one file per decision; the index is `docs/adr/README.md`) |
| What happened, in order | `docs/log.md` |
| Experiment numbers and raw outputs | `docs/results/` |
| What we're building now | `docs/step-4-opponent-model.md` (the current spec) |
| Rules for working in the repo | `AGENTS.md` |
