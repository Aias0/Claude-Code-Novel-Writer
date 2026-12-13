---
name: ingest
description: File raw material dropped in inbox/ (notes, brainstorms, pasted text, excerpts, draft prose) into the canonical lore store. Dedupes at the fact level, records provenance, auto-resolves minor conflicts, queues major ones, and logs every action. Re-ingesting the same file changes nothing; a new copy of a tracked document (such as the master story notes) is ingested from its diff only. An EPUB book is not filed into lore: it becomes a new reference/books/Book-N/ folder with one Markdown file per chapter.
argument-hint: "[optional inbox file names]"
---

Invocation arguments: `$ARGUMENTS`

Read and follow `.agents/skills/ingest/SKILL.md`. Treat that shared file as the canonical workflow, and `.agents/reference/lore-format.md` as the canonical file format.

When the workflow calls for a named specialist, use Claude Code's `Agent` tool with the exact role name when delegation materially helps. Otherwise read the canonical role file and perform the work directly. Use `AskUserQuestion` for batched multiple-choice questions.
