---
name: sync-docs
description: Sync the linked Google documents in external/documents.json. Pulls changed story notes into inbox/ for diff ingest, reads status sheets (author edits on the sheet win), pushes pending status changes to sheets that auto-update, and takes status snapshots on request.
argument-hint: "[document ids | pull | push | snapshot ep-NNN start|end]"
---

Invocation arguments: `$ARGUMENTS`

Read and follow `.agents/skills/sync-docs/SKILL.md`. Treat that shared file as the canonical workflow, and `.agents/reference/external-documents.md` as the canonical reference.

Use the claude.ai Google Drive, Docs and Sheets connector tools for every Google call. Use `AskUserQuestion` for batched multiple-choice questions.
