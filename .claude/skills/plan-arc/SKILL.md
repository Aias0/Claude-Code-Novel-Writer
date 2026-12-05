---
name: plan-arc
description: Plan one arc/season: the arc file plus installment outlines (ep-NNN) with scenes, hooks, thread setups/payoffs and planned reveals. Use before drafting a new arc or to replan the unpublished part of an arc.
argument-hint: "[arc number and constraints]"
---

Invocation arguments: `$ARGUMENTS`

Read and follow `.agents/skills/plan-arc/SKILL.md`. Treat that shared file as the canonical workflow, and `.agents/reference/lore-format.md` as the canonical file format.

When the workflow calls for a named specialist, use Claude Code's `Agent` tool with the exact role name when delegation materially helps. Otherwise read the canonical role file and perform the work directly. Use `AskUserQuestion` for batched multiple-choice questions.
