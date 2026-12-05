---
name: revise-installment
description: Revise an unpublished installment (drafted/revised/scheduled) for structure, prose, character, pacing, or continuity while preserving its story function, voice, and published canon. Published installments cannot be revised.
argument-hint: "[ep-NNN and revision goal]"
---

Invocation arguments: `$ARGUMENTS`

Read and follow `.agents/skills/revise-installment/SKILL.md`. Treat that shared file as the canonical workflow, and `.agents/reference/lore-format.md` as the canonical file format.

When the workflow calls for a named specialist, use Claude Code's `Agent` tool with the exact role name when delegation materially helps. Otherwise read the canonical role file and perform the work directly. Use `AskUserQuestion` for batched multiple-choice questions.
