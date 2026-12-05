---
name: continuity-pass
description: Audit installments, outlines and lore (an installment range, an arc, or the latest work) for contradictions with published canon, timeline errors, knowledge leaks, rule violations, and broken threads or hooks.
argument-hint: "[ep range, arc, or priorities]"
---

Invocation arguments: `$ARGUMENTS`

Read and follow `.agents/skills/continuity-pass/SKILL.md`. Treat that shared file as the canonical workflow, and `.agents/reference/lore-format.md` as the canonical file format.

When the workflow calls for a named specialist, use Claude Code's `Agent` tool with the exact role name when delegation materially helps. Otherwise read the canonical role file and perform the work directly. Use `AskUserQuestion` for batched multiple-choice questions.
