---
name: publish-installment
description: Publish an installment, making it locked canon. Runs a pre-publish continuity check, sets status/date/url, writes the recap, updates threads/reveals/hooks, promotes its lore facts to published, and locks it with sync-state.
---

# Publish Installment

Use the installment ID and any publication date, URL, or schedule supplied with the invocation.
Publishing is irreversible without a user-approved retcon, so confirm with the user before step 5 unless they explicitly said to publish.

1. Run `./sync-state.sh --quiet`. The installment must exist with status `drafted`, `revised`, or `scheduled`.
2. Pre-publish check: run `continuity-pass` scoped to this installment against all published canon, plus `automation/quality-check.sh`.
   Critical findings block publishing. Report them and stop.
3. If the user wants it scheduled rather than published now: set `status: scheduled` and `scheduled_for: YYYY-MM-DD`, run `./sync-state.sh`, and stop.
4. If a sheet with `snapshots` is linked: run the `sync-docs` read and push for it, and refresh the end snapshot
   (`external_docs.py snapshot <id> <csv> ep-NNN end`). After publishing, the snapshots of this installment are locked.
5. Set the front matter to `status: published`, `published_at: YYYY-MM-DD`, and `url:` if known.
6. Write `manuscript/recaps/ep-NNN.md`: a 100–250-word plot recap, then bullets for "state at end" (where everyone is, what changed), "reader now knows", and "open questions for readers".
7. Update the ledgers for this installment: `ledgers/threads.md` (mark paid threads `paid` with `payoff: paid ep-NNN`, add new setups),
   `ledgers/reveals.md` (final reader-learns and character-knowledge entries; move secrets revealed here out of the secrets table, noting the installment),
   and `ledgers/hooks.md` (final opening and closing hooks; mark the previous closing hook as answered).
8. Promote lore facts: every `drafted:ep-NNN` fact becomes `published:ep-NNN`. Add any fact the prose establishes that the lore lacks (lookup first).
   Any `outlined`/`notes` fact the published prose contradicts gets `superseded_by` pointing to the new published fact. Log promotions in `ingest-log.md` under a "Publish ep-NNN" section.
   DotF wiki facts the prose uses that are not yet in lore follow `.agents/reference/dotf-wiki.md`: promote them if used wholesale, otherwise queue a question.
9. Run `./sync-state.sh` (this locks the installment and its published facts in `ledgers/canon-lock.json`), then `python3 automation/lore_tool.py check`.
10. Report: the published file, the recap, the ledger changes, facts promoted, and the next action.
