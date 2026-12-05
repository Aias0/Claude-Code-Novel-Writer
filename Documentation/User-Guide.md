# User Guide

## 1. Initialise

```bash
./launch-novel.sh
```

This prepares the directories, synchronises derived state, and runs `./verify-system.sh`. Then open the folder in Claude Code.

## 2. Feed it your notes: `/ingest`

Drop any raw material into `inbox/`: notes, brainstorms, pasted chat logs, excerpts, or old drafts. Then run:

```text
/ingest
```

The lore-keeper:

- splits each file into discrete facts and files each one in exactly one place under `lore/` (or `series/`, `ledgers/`, outlines)
- resolves names through aliases, so "Kat", "Katherine" and "the captain" are one entity, and merges duplicates instead of adding them
- tags every fact with its status (`published:ep-NNN`, `drafted:ep-NNN`, `outlined:ep-NNN`, `notes`) and source
- sends speculation ("maybe…", "what if…") to `lore/ideas.md`, never into canon
- auto-resolves minor conflicts (spelling variants, vague → specific, newer notes on unpublished material) and logs them
- queues major conflicts (published canon, fate, relationships, abilities, motivation, timeline, ambiguous readings) in `questions.md`
  and asks you about them at the end in batched multiple-choice questions
- logs every action in `ingest-log.md`, so you can audit and undo
- moves processed files to `inbox/processed/`. Re-ingesting the same content changes nothing.

### Documents you keep updating (your story notes)

Export your notes under the **same file name** every time and drop the new copy into `inbox/`. The file is a
*tracked document*: the last ingested copy is kept in `inbox/baselines/`, and `/ingest` only reads what changed
since then. Additions are filed as new facts, edits update the facts they came from (or become questions if they
touch fate, relationships, abilities, motivation or the timeline), and renamed sections just re-point the sources.
Deleted lines never delete lore silently: you get one question listing the facts that lost their only source
(delete / move to ideas / keep).

To see what changed before ingesting: `python3 automation/lore_tool.py baseline diff "inbox/<file>"`.
To list tracked documents: `python3 automation/lore_tool.py baseline list`.
To start tracking another recurring document, ask for it when you ingest it the first time.

### Linked Google documents: `/sync-docs`

List your Google Docs and Sheets in `external/documents.json`, each with its permission (`none`, `read`,
`read-write`) and whether the project should update it automatically. A guard checks every Google call against
that list. Details: `.agents/reference/external-documents.md`.

- **Story notes (Google Doc, read):** `/ingest` and `/sync-docs` check whether the doc changed, pull it as Markdown
  and ingest only what changed. No more manual exports.
- **Lyn's status sheet (read-write, auto-update):** when an installment gives her a title, class, level and so on,
  it is recorded in `ledgers/status-changes.md` and added to the right cell; the sheet's formulas update her stats.
  Stats and formulas are never written. If you edit the sheet yourself, your edit wins and the lore follows it.
- **Other characters' status:** opt-in per character. A `## Status inputs` table in their lore file (level, race,
  class, titles, Dao, base stats, a build for spending free points, who has read their status) produces a compact
  `## Status` section, calculated with the same formulas as your sheet. The bonus tables are read from your sheet,
  so add new titles, classes or Dao there. `.agents/reference/character-status.md` has the details.
- **Snapshots:** plain copies of the Status tab at the start and end of every installment, in `manuscript/status/`.
- Doc edits, if you ever allow them, arrive as suggestions you accept or reject.

## 3. Plan: `/plan-series`, `/plan-arc`

```text
/plan-series
/plan-arc 1
```

`plan-series` maintains `series/series.md` (premise, POV, tone, style, cadence, arc roadmap). `plan-arc` writes the arc
file and one outline per installment in `manuscript/outlines/ep-NNN.md`, with scenes, hooks, threads, and planned reveals.

## 4. Draft: `/write-installment`

```text
/write-installment          # the next one
/write-installment ep-007
```

It reads the outline, the previous installment, the recaps, the ledgers, and the relevant lore, then writes
`manuscript/installments/ep-NNN.md` with `status: drafted`. New facts from the prose go into the lore as `drafted:ep-NNN`.

## 5. Revise and check: `/revise-installment`, `/continuity-pass`

```text
/revise-installment ep-007 tighten the confrontation
/continuity-pass arc-02
```

Only unpublished installments can be revised. Continuity passes check everything against published canon first.

## 6. Publish: `/publish-installment`

```text
/publish-installment ep-007 2027-01-10 https://example.com/thread/post-123
/publish-installment ep-008 schedule 2027-01-17
```

This runs a pre-publish continuity check, then sets the status and date, writes the recap, updates threads, reveals and hooks,
promotes the installment's facts to `published`, and locks it. From then on the installment and its facts are locked canon.

## 7. Changing published canon

Claude will refuse, because the canon guard blocks edits to published material. If you really want a retcon, tell
Claude explicitly. It records the approved change in `ledgers/retcons.md`, and only then can that installment or fact
be edited. You can also edit files by hand; `lore_tool.py check` will report drift from the lock until a retcon entry exists.

## 8. Status and diagnostics

```bash
python3 automation/dashboard.py           # arcs, installments, statuses, threads, questions, inbox
./sync-state.sh                           # regenerate planning/ (derived; safe to delete)
./verify-system.sh                        # full validation, including unit tests
python3 automation/lore_tool.py lookup "Lyn"
python3 automation/lore_tool.py check
```

## 9. Adding a workflow or role

1. Add the canonical file: `.agents/skills/<name>/SKILL.md` or `.agents/roles/<name>.md`.
2. Add the Claude adapter: `.claude/skills/<name>/SKILL.md` or `.claude/agents/<name>.md`.
3. Add the name to `automation/manifest_lists.py` so the health and verify checks enforce it.
4. Update `AGENTS.md`.

## 10. Adding another harness

The harness-neutral core is `AGENTS.md`, `.agents/roles/`, `.agents/skills/`, `.agents/reference/`, and the Python tooling.
A new harness needs only thin adapters. Note that the canon lock is enforced at edit time only by the Claude Code `PreToolUse`
hook. Elsewhere, rely on `lore_tool.py check` and `./verify-system.sh`.
