---
name: ingest
description: File raw material dropped in inbox/ (notes, brainstorms, pasted text, excerpts, draft prose) into the canonical lore store. Dedupes at the fact level, records provenance, auto-resolves minor conflicts, queues major ones, and logs every action. Re-ingesting the same file changes nothing; a new copy of a tracked document (such as the master story notes) is ingested from its diff only.
---

# Ingest

Use any file names or priorities supplied with the invocation. Default: every file directly in `inbox/`.

1. Run `./sync-state.sh --quiet` and `python3 automation/lore_tool.py check`. If check fails before you start, stop and report it; don't ingest on top of a broken store.
2. Read `.agents/roles/lore-keeper.md` and `.agents/reference/lore-format.md`.
   If `external/documents.json` lists docs with `ingest_as`, pull them first (`sync-docs` step 2, "Pull docs"):
   a changed Google Doc is staged into `inbox/` and ingested below like any tracked document.
3. List text files in `inbox/` (ignore dotfiles and `processed/`). Binary files (images and similar): record them in `lore/references.md` with their path, then move them.
4. For each file, run `python3 automation/lore_tool.py manifest has "inbox/<file>"`.
   - Already ingested: append `- SKIPPED inbox/<file> already ingested (sha256 …)` to `ingest-log.md`, move the file to `inbox/processed/`, and continue. Nothing else changes.
     (This also covers an *older* copy of a tracked document: never diff or re-apply it, and never save it as the baseline.)
5. Then run `python3 automation/lore_tool.py baseline diff "inbox/<file>"` and branch on its exit code:
   - **3, not tracked:** full ingest. Open a run section in `ingest-log.md`, then perform the lore-keeper procedure:
     segment, classify, look up, dedupe, file, and handle conflicts.
   - **0, unchanged since the baseline** (for example a re-export with new line endings): log
     `- SKIPPED inbox/<file> unchanged since baseline (sha256 …)`. No lore changes.
   - **1, changes:** diff ingest. Open a run section that names the baseline hash and the hunk count, then follow
     "Tracked documents (diff ingest)" in the lore-keeper role: process only the reported hunks, renamed sections
     and moved lines. Do not re-read or re-file unchanged text; read the surrounding lines of the new copy only
     when a hunk needs context.

   Large files or large diffs can be delegated section by section (or hunk by hunk) to the named `lore-keeper`
   subagent with an exact scope, but the main session owns `questions.md` numbering and the final summary.
6. Move the file to `inbox/processed/`. If a different file with that name is already there, append `-YYYYMMDD-HHMM` before the extension.
   Then run `python3 automation/lore_tool.py manifest add "inbox/processed/<file>"`.
   For a tracked document, or a document the user asks to track from now on, run
   `python3 automation/lore_tool.py baseline save "inbox/processed/<file>"` (it ignores the `-YYYYMMDD-HHMM`
   archive suffix, so the copy still updates the same tracked document; add `--aka "<former name>"` when it
   replaces a document that was ingested under another name). Save the baseline only after the run's lore is filed.
7. Run `./sync-state.sh` and `python3 automation/lore_tool.py check`. Fix every error.
8. Report: files processed or skipped (and which were diff-ingested, with their hunk counts), counts per action (ADDED / MERGED / UPDATED / AUTO-RESOLVED / SOURCE-REMOVED / ANCHOR-UPDATED / QUEUED / IDEA / THREAD / REFERENCE / SKIPPED), new entities, and queued question IDs.
9. **Ask the queued MAJOR questions** from this run: batches of at most 4 multiple-choice questions, each naming both versions and their sources, with "keep both / decide later" available as an option.
   Apply each answer, mark the question `status: answered` with the answer, log `RESOLVED-BY-USER`, remove `| conflict: Q-NNN` from the affected facts, and run `lore_tool.py check` again.
   Questions the user defers stay `open`.
