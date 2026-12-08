---
name: revise-installment
description: Revise an unpublished installment (drafted/revised/scheduled) for structure, prose, character, pacing, or continuity while preserving its story function, voice, and published canon. Published installments cannot be revised.
---

# Revise Installment

Use the installment ID and revision goal supplied with the invocation.

1. Run `./sync-state.sh --quiet`. If the installment is `published`, stop: it is locked canon. Offer the alternatives:
   a correction in a later installment, an author's-note erratum, or a user-approved retcon (an entry in `ledgers/retcons.md`, added only after the user explicitly approves it).
2. Read the installment, its outline, the previous installment, later installments that depend on it, its ledger entries, and the relevant lore.
3. Classify the requested change: structural, prose, character, pacing, continuity, or a combination.
4. For continuity-heavy work, read `.agents/roles/continuity-editor.md` and audit first, checking against published canon before anything else.
5. Read `.agents/roles/installment-writer.md`. Delegate the bounded revision to `installment-writer`, or perform it directly.
   Preserve good existing material, and do not rewrite the whole installment merely to normalise style.
   For prose revisions, bring the passages you touch in line with `series/style-guide.md` and `series/series.md`.
   Do a full style pass over the whole installment only when the user asks for one.
6. Set `status: revised` (keep `scheduled` if it was scheduled and the user wants to keep the date).
7. Update `drafted:ep-NNN` lore facts and ledger entries that the revision changed (a superseded fact gets `superseded_by`; nothing is deleted).
   DotF wiki facts newly used, or now used differently, follow `.agents/reference/dotf-wiki.md` (promote if used wholesale, otherwise ask).
   For System status changes: mark a removed gain `cancelled` if still `pending`; if it was already applied, add a
   new `remove`/`set` line instead (applied lines are history). Push (`sync-docs` push) and refresh the end snapshot
   (`external_docs.py snapshot <id> <csv> ep-NNN end`). For `char:<slug>` lines, run `status_calc.py apply` instead of a push.
8. Run `automation/quality-check.sh <path>` and `./sync-state.sh`. Recheck affected continuity.
9. Report the story effects of the revision and any downstream unpublished installments or outlines that need adjustment.
