# Linked Google documents

The project can read and update Google Docs and Sheets that the author lists in `external/documents.json`.
Claude reaches them only through the claude.ai Google connectors (Drive, Docs, Sheets). Scripts cannot call the
connectors; `automation/external_docs.py` does the deterministic work around each call, and the
`automation/google_guard.py` hook enforces the permissions on every connector call.

## The registry: `external/documents.json`

Authored by the user. Claude edits it only on the user's request, and the canon guard asks for confirmation first.

| Key | Meaning |
| --- | --- |
| `id` | short slug used everywhere else (`lyn-status`) |
| `title`, `url`, `file_id` | the Google file (the ID is the long string in the URL) |
| `kind` | `doc` or `sheet` |
| `access` | `none` (not even read), `read`, or `read-write` |
| `auto_update` | `true`: push the story's changes to it automatically (needs `read-write`) |
| `purpose` | what the document is for |
| `edit_mode` (doc) | `suggest` (default): every edit is a suggestion the author accepts or rejects; `edit`: direct edits |
| `ingest_as` (doc) | pull it as Markdown into `inbox/<name>` as a tracked document (diff-ingested) |
| `csv_tab` (sheet) | the first tab, the one a CSV export contains |
| `write_ranges` (sheet) | the only cells the project may write (A1 notation with the tab name) |
| `fields` (sheet) | named input cells: `{"cell": "Status!B6"}`, plus `"list": ", "` for comma-separated list cells |
| `snapshots` (sheet) | folder for installment snapshots (`manuscript/status`) |
| `limits` (sheet) | caps the sheet computes, checked before every push (see Limits) |
| `agent_note` | instructions every agent touching the document must follow |
| `character` (sheet) | the lore entity whose status the sheet tracks |
| `catalog` (sheet) | bonus tabs, settings cells and parity cells read by `status_calc.py` for other characters' status (`.agents/reference/character-status.md`) |

## What the guard enforces

- A document with `access: none` cannot be read. Other reads are allowed, including unregistered files the user links.
- Writes go only to registered documents with `access: read-write`.
- **Sheets:** only value writes (`update_values`) and clears (`batch_clear_values`) inside `write_ranges`. Formulas,
  appends, and structural changes (rows, columns, tabs, formatting, copies) are refused. Stats are never written:
  the sheet's formulas compute them from the entries in the field cells.
- **Docs:** with `edit_mode: suggest`, `update_doc` must set `writeControl.writeMode` to `"SUGGEST"`.
- **Drive:** rename, move, share and trash of registered documents are refused; creating or copying a file asks the user.
- The guard is a project hook: it is active only when Claude Code is opened in this repository's folder.

## Connector calls

| Purpose | Call | Notes |
| --- | --- | --- |
| Has a document changed? | Drive `get_file_metadata` (`excludeContentSnippets: true`) | compare `modifiedTime` with `external_docs.py changed <id> <modifiedTime>` |
| Pull a doc | Drive `download_file_content`, `exportMimeType: "text/markdown"` | the file is saved to disk and the result names its path; Google's Markdown export is identical to "Download as Markdown" |
| Read a sheet | Drive `download_file_content`, `exportMimeType: "text/csv"` | exports the first tab (`csv_tab`) with formulas resolved to values |
| Write sheet cells | Sheets `update_values` | exactly the writes `plan-push` prints |
| Suggest doc edits | Docs `read_doc` for indices, then `update_doc` with `writeControl: {"writeMode": "SUGGEST"}` | insert or replace text inside existing paragraphs so it inherits their style |

## Status changes: `ledgers/status-changes.md`

When the story changes a tracked character's System status (gains a title, class, level, Dao, cultivation manual,
Nexus Coins...), record it as one line per change:

```
- SC-007 | ep-003 s02 | lyn-status | Titles | add Adventurer | pending
```

- **where**: the installment and scene that causes it (`-` if unknown, e.g. an edit the author made on the sheet).
- **field**: a key of the sheet's `fields`. **op**: `add`, `remove`, or `replace Old -> New` for list fields; `set` for
  single-value fields; `increase N` for numeric fields such as point buy (negative N refunds points).
- **state**: `pending` → `applied YYYY-MM-DD` / `already-present YYYY-MM-DD` after a push; `from-sheet YYYY-MM-DD`
  for an author edit found on the sheet; `cancelled` when a revision removes a pending change.
- Applied lines are history: never edit them. To undo an applied change, add a new line (`remove`, or `set` back).

## Limits

Some entries are capped by values the sheet computes. `limits` names them, and `plan-push` refuses (exit 3, nothing
planned) any plan that breaks one:

- **budget**: `read_from` holds what is available (Lyn: Free Points, `Status!B22`); the plan's total increase of the
  listed `fields` (the Point Buy cells `Status!C14:C19`) must leave at least `min` (0).
- **capacity**: the number of entries in a list `field` (Limited Titles) must not exceed the count read from
  `read_from` (Lyn: the `[used/slots]` in the `Status!A7` label, which the sheet computes from the authoritative
  `'Bonus Breakdown'!I16`).

Limited fields wait their turn: when a plan also changes other fields (level, titles, class), which can change the
budget or the slot count, `plan-push` defers the limited entries (`"deferred"` in its output). Push, re-read, and run
`plan-push` again. When a limit is hit, do not trim the change yourself: tell the author which entries exceed which
limit and ask how to resolve it (spend fewer points, drop a limited title, or a change in the story).

## The sheet wins

The author edits the sheet directly too. Every read (`sheet-read --save`) compares the sheet with the last read.
A change the project did not push is an **author edit**: it is recorded as a `from-sheet` line, and the lore is
updated to match (log `UPDATED-FROM-SHEET` in `ingest-log.md`). An author edit that contradicts a published
installment is still put to the author as a question, because published text cannot change without a retcon.
`plan-push` refuses to plan against a sheet that changed since the last read.

## Snapshots

At the start and end of every installment, `external_docs.py snapshot` saves the sheet's first tab as a plain
Markdown table: `manuscript/status/ep-NNN-start.md` and `ep-NNN-end.md`. They are script-owned. The end snapshot is
refreshed after revisions and is locked once the installment is published.

## Procedures

### Pull and read (`/sync-docs`, also the first step of `/ingest`)

1. For each doc with `ingest_as` and access other than `none`: `get_file_metadata`; if `external_docs.py changed`
   says CHANGED, `download_file_content` as Markdown, then `external_docs.py stage <id> "<saved path>" --modified <modifiedTime>`.
   STAGED means the copy is in `inbox/` for the ingest workflow; UNCHANGED means nothing to do.
2. For each sheet with access other than `none`: `download_file_content` as CSV, then
   `external_docs.py sheet-read <id> "<saved path>" --save`. Reconcile every AUTHOR EDIT with the lore (the sheet wins).
   Fill in the `where` of new `from-sheet` lines if the author says which installment they belong to.
3. For each sheet with a `catalog` key: export it as `.xlsx` (Drive `download_file_content`, `exportMimeType`
   `application/vnd.openxmlformats-officedocument.spreadsheetml.sheet`) and run `status_calc.py catalog <id> "<path>"`.
   `FORMULAS CHANGED` (exit 4) means the sheet's calculation changed: rebuild `status_calc.py`
   (`.agents/reference/character-status.md` > Rebuilding the script).

### Push (sheets with `auto_update: true`)

1. Pull and read the sheet first (step 2 above).
2. Read the document's `agent_note`. `external_docs.py plan-push <id> "<csv path>"` prints the exact writes and
   records the plan. Exit 3 means a limit would be broken: report it to the author and stop.
3. Send each write with Sheets `update_values` (`spreadsheetId`, `range`, `values` exactly as printed).
4. Export the CSV again and run `sheet-read <id> "<new csv>" --save`: planned changes are marked `applied`; a
   `NOT APPLIED` line means the write did not land. Report it and do not retry blindly.
5. If the plan listed `deferred` entries, repeat from step 2 with the new CSV.

### Snapshot

Export the CSV and run `external_docs.py snapshot <id> "<csv path>" ep-NNN start|end`.
