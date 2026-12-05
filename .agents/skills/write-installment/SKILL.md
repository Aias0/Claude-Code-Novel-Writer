---
name: write-installment
description: Draft the next (or a specified) serial installment from its outline while honouring published canon, ledgers, character knowledge and house style. Never touches published installments.
---

# Write Installment

Use any installment ID (`ep-NNN` or a number) or constraints supplied with the invocation.

1. Run `./sync-state.sh --quiet`. Resolve the target: the invocation, else `next_action` in `planning/series-status.json`.
2. Refuse if the target is `published`. If `manuscript/installments/ep-NNN.md` already has substantial prose, stop unless the user asked for a rewrite (that is `revise-installment`).
3. If there is no outline, write a short one first (`plan-arc` procedure, this installment only) and confirm it with the user if it makes major choices.
4. Read `.agents/roles/installment-writer.md`. Delegate the complete draft to the `installment-writer` subagent with exact file scope and context, or perform the role directly.
5. The draft goes to `manuscript/installments/ep-NNN.md` with `status: drafted`.
6. After drafting:
   - Record new story facts the prose establishes in the lore as `drafted:ep-NNN` (lore format; lookup first; conflicts with existing facts go to `questions.md`).
   - Update `ledgers/threads.md` (advanced, paid, opened), `ledgers/reveals.md` (this installment's section), and `ledgers/hooks.md`.
7. Run `automation/quality-check.sh manuscript/installments/ep-NNN.md` and `./sync-state.sh` (the SubagentStop hook may already have done this; verify).
8. Report the file, word count, scenes, story-state changes, ledger updates, outline deviations, and suggested continuity checks.
