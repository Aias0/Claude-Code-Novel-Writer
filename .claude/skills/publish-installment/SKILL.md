---
name: publish-installment
description: Publish an installment, making it locked canon. Runs a pre-publish continuity check, sets status/date/url, writes the recap, updates threads/reveals/hooks, promotes its lore facts to published, and locks it with sync-state.
argument-hint: "[ep-NNN, date, url, or 'schedule YYYY-MM-DD']"
---

Invocation arguments: `$ARGUMENTS`

Read and follow `.agents/skills/publish-installment/SKILL.md`. Treat that shared file as the canonical workflow, and `.agents/reference/lore-format.md` as the canonical file format.

When the workflow calls for a named specialist, use Claude Code's `Agent` tool with the exact role name when delegation materially helps. Otherwise read the canonical role file and perform the work directly. Use `AskUserQuestion` for batched multiple-choice questions.
