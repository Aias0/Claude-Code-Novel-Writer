---
name: sync-docs
description: Sync the linked Google documents in external/documents.json. Pulls changed story notes into inbox/ for diff ingest, reads status sheets (author edits on the sheet win), pushes pending status changes to sheets that auto-update, and takes status snapshots on request.
---

# Sync linked documents

Use any document IDs, or `pull`, `push`, or `snapshot ep-NNN start|end`, supplied with the invocation. Default: pull and read everything, then push.

1. Read `.agents/reference/external-documents.md`. Run `python3 automation/external_docs.py check` and `list`.
   If check fails, stop and report it. If the Google connectors are unavailable in this session, say so and stop;
   never edit a Google file any other way.
2. **Pull docs.** For each doc with `ingest_as`, follow "Pull and read" step 1. If a copy was STAGED, run the
   `ingest` workflow on it now (unless the invocation said pull only), so the notes are diff-ingested.
3. **Read sheets.** For each sheet, follow "Pull and read" step 2. For each AUTHOR EDIT:
   - update the lore to match (lookup first; a new title, class or skill that the lore lacks becomes a `notes` fact
     citing `"<sheet title>" > <tab> > <field>`), and log `UPDATED-FROM-SHEET` lines in `ingest-log.md`;
   - if it contradicts a published installment, queue a question instead (published text needs a retcon).
   **Catalogue.** For each sheet with a `catalog` key: Drive `download_file_content` with `exportMimeType`
   `application/vnd.openxmlformats-officedocument.spreadsheetml.sheet`, then
   `python3 automation/status_calc.py catalog <id> "<saved path>"` and `status_calc.py render`. On its result:
   - **`FORMULAS CHANGED` (exit 4):** the sheet's calculation changed (a formula, or a bonus tab's columns), not just
     its entries. Rebuild `automation/status_calc.py` now, following "Rebuilding the script" in
     `.agents/reference/character-status.md` with the same export: change the script to match, add tests, reach
     `PARITY OK`, run `accept-formulas`, re-render. If it can't be reproduced, ask the author and leave it unaccepted.
   - **`PARITY MISMATCH` (exit 1) with formulas unchanged:** report it to the author instead of trusting the NPC
     status.
4. **Push.** For each sheet with `auto_update: true` and pending changes (`external_docs.py pending`), follow the
   Push procedure, including the document's `agent_note` and its limits (Free Points never below 0, Limited Titles
   within the slots). If a limit would be broken, ask the author instead of adjusting the entries yourself. Never write stat cells or formulas; the guard refuses them, so do not try another route.
5. **Snapshot** only when asked (the installment skills take their own snapshots).
6. Run `./sync-state.sh` and `python3 automation/lore_tool.py check`. Report what was pulled, ingested, recorded
   as author edits, pushed (with SC IDs), whether the sheet's formulas changed and the script was rebuilt, and
   anything not applied.
