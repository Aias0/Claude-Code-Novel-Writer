---
name: write-installment
description: Draft the next (or a specified) serial installment from its outline while honouring published canon, ledgers, character knowledge and house style. Never touches published installments.
argument-hint: "[ep-NNN or constraints]"
---

Invocation arguments: `$ARGUMENTS`

Read and follow `.agents/skills/write-installment/SKILL.md`. Treat that shared file as the canonical workflow, and `.agents/reference/lore-format.md` as the canonical file format.

When the workflow calls for a named specialist, use Claude Code's `Agent` tool with the exact role name when delegation materially helps. Otherwise read the canonical role file and perform the work directly. Use `AskUserQuestion` for batched multiple-choice questions.
