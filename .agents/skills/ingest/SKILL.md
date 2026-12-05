---
name: ingest
description: File raw material dropped in inbox/ (notes, brainstorms, pasted text, excerpts, draft prose) into the canonical lore store. Dedupes at the fact level, records provenance, auto-resolves minor conflicts, queues major ones, and logs every action. Re-ingesting the same file changes nothing.
---

# Ingest

Use any file names or priorities supplied with the invocation. Default: every file directly in `inbox/`.

1. Run `./sync-state.sh --quiet` and `python3 automation/lore_tool.py check`. If check fails before you start, stop and report it; don't ingest on top of a broken store.
2. Read `.agents/roles/lore-keeper.md` and `.agents/reference/lore-format.md`.
3. List text files in `inbox/` (ignore dotfiles and `processed/`). Binary files (images and similar): record them in `lore/references.md` with their path, then move them.
4. For each file, run `python3 automation/lore_tool.py manifest has inbox/<file>`.
   - Already ingested: append `- SKIPPED inbox/<file> already ingested (sha256 …)` to `ingest-log.md`, move the file to `inbox/processed/`, and continue. Nothing else changes.
5. For a new file: open a run section in `ingest-log.md`, then perform the lore-keeper procedure:
   segment, classify, look up, dedupe, file, and handle conflicts. Large files can be delegated section by section to the
   named `lore-keeper` subagent with an exact section scope, but the main session owns `questions.md` numbering and the final summary.
6. Move the file to `inbox/processed/`. If a different file with that name is already there, append `-YYYYMMDD-HHMM` before the extension.
   Then run `python3 automation/lore_tool.py manifest add inbox/processed/<file>`.
7. Run `./sync-state.sh` and `python3 automation/lore_tool.py check`. Fix every error.
8. Report: files processed or skipped, counts per action (ADDED / MERGED / AUTO-RESOLVED / QUEUED / IDEA / THREAD / REFERENCE / SKIPPED), new entities, and queued question IDs.
9. **Ask the queued MAJOR questions** from this run: batches of at most 4 multiple-choice questions, each naming both versions and their sources, with "keep both / decide later" available as an option.
   Apply each answer, mark the question `status: answered` with the answer, log `RESOLVED-BY-USER`, remove `| conflict: Q-NNN` from the affected facts, and run `lore_tool.py check` again.
   Questions the user defers stay `open`.
