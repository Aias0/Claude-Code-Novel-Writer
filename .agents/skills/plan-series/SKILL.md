---
name: plan-series
description: Create or revise the series bible and arc roadmap in series/ (premise, POV, tone, style, themes, cadence, arc list). Use when starting a serial or making a major structural replan. Never changes published material.
---

# Plan Series

Use any premise, constraints, or priorities supplied with the invocation.

1. Run `./sync-state.sh` and read `planning/series-status.json`, `series/series.md`, existing arcs, `questions.md`, and the lore overview (`lore/` listings plus key entities via `lore_tool.py lookup`).
2. If `inbox/` has unprocessed files, recommend running `ingest` first.
3. Read `.agents/roles/plot-architect.md`. Delegate to the `plot-architect` subagent for a bounded task, or perform the role directly.
4. Use `character-developer` and `worldbuilder` only for foundations that materially affect the plan.
5. Update `series/series.md`: premise, genre and audience, POV and tense, tone, story-specific style rules, themes, release cadence, and the arc roadmap table.
   Do not change `series/style-guide.md` or `series/style-samples/`. They are author-owned: propose any change and make it only after the author approves it.
6. Create or update `series/arcs/arc-NN-<slug>.md` stubs (from `templates/arc-template.md`) for each planned arc. Arcs with published installments keep those installments unchanged.
7. Record unresolved creative choices as `kind: decision` entries in `questions.md`.
8. Run `./sync-state.sh`, then summarise the premise, arcs, open decisions, and the recommended next step (usually `plan-arc`).
