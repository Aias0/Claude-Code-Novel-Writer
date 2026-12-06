---
name: write-installment
description: Draft the next (or a specified) serial installment from its outline while honouring published canon, ledgers, character knowledge and house style. Never touches published installments.
---

# Write Installment

Use any installment ID (`ep-NNN` or a number) or constraints supplied with the invocation.

1. Run `./sync-state.sh --quiet`. Resolve the target: the invocation, else `next_action` in `planning/series-status.json`.
2. Refuse if the target is `published`. If `manuscript/installments/ep-NNN.md` already has substantial prose, stop unless the user asked for a rewrite (that is `revise-installment`).
3. If there is no outline, write a short one first (`plan-arc` procedure, this installment only) and confirm it with the user if it makes major choices.
4. **Start snapshot** (if `external/documents.json` lists a sheet with `snapshots`): run the `sync-docs` read and
   push for that sheet, so author edits and earlier pending changes are in, then take
   `external_docs.py snapshot <id> <csv> ep-NNN start` (keep an existing start snapshot when redrafting).
   If the Google connectors are unavailable, say so and continue; take the snapshot in a later session.
5. Read `.agents/roles/installment-writer.md`. Delegate the complete draft to the `installment-writer` subagent with exact file scope and context, or perform the role directly.
6. The draft goes to `manuscript/installments/ep-NNN.md` with `status: drafted`.
7. After drafting:
   - Record new story facts the prose establishes in the lore as `drafted:ep-NNN` (lore format; lookup first; conflicts with existing facts go to `questions.md`).
   - DotF wiki facts the prose used (the writer's handoff lists them): promote the ones used wholesale
     automatically, and queue a question for ones used in part or in conflict with the project
     (`.agents/reference/dotf-wiki.md` > Promoting wiki facts into lore).
   - Update `ledgers/threads.md` (advanced, paid, opened), `ledgers/reveals.md` (this installment's section), and `ledgers/hooks.md`.
   - Record every change to a tracked character's System status (titles, class, level, Dao, ...) in
     `ledgers/status-changes.md` as `pending` lines citing `ep-NNN sNN` (`.agents/reference/external-documents.md`);
     spending free points is `increase N` on a Point Buy field, and must fit the sheet's limits.
     Then push them (`sync-docs` push) and take the end snapshot (`... ep-NNN end`).
   - Other characters with a `## Status inputs` table: record their status changes the same way with the document
     `char:<slug>`, then run `python3 automation/status_calc.py apply` (`.agents/reference/character-status.md`).
     A character who gains a status that matters for the first time gets an inputs table (character-developer rules).
8. Run `automation/quality-check.sh manuscript/installments/ep-NNN.md` and `./sync-state.sh` (the SubagentStop hook may already have done this; verify).
9. Report the file, word count, scenes, story-state changes, status changes pushed (SC IDs), ledger updates, outline deviations, and suggested continuity checks.
