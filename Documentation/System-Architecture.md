# System Architecture

## Design goal

v5 is a file-backed workspace for serialized fiction in Claude Code. It separates:

- canonical creative instructions (`AGENTS.md`, `.agents/`)
- harness adapters (`CLAUDE.md`, `.claude/`)
- authored story state (source files)
- derived tracking state (`planning/`, regenerated)
- deterministic tooling that enforces formats and the canon lock (`automation/*.py`)

## Story hierarchy

```
series/series.md                      series bible + arc roadmap
series/arcs/arc-NN-<slug>.md          arc / season plan
manuscript/outlines/ep-NNN.md         installment outline, scenes s01..sNN
manuscript/installments/ep-NNN.md     installment prose; front matter carries status
manuscript/recaps/ep-NNN.md           recap written at publish time
```

Installment numbers are global, so an installment keeps its number when arcs are re-planned. Statuses:
`idea | outlined` (outline files) and `drafted | revised | scheduled | published` (prose files).

## Source, script-owned, and derived

| Path | Kind | Written by |
| --- | --- | --- |
| `series/`, `manuscript/`, `lore/`, `ledgers/*.md`, `questions.md`, `ingest-log.md`, `inbox/` | source | agents, user |
| `ledgers/canon-lock.json` | script-owned, append-only | `series_state.py` (via `sync-state.sh`) |
| `inbox/.manifest.json` | script-owned | `lore_tool.py manifest add` |
| `inbox/baselines/` (last ingested copy of each tracked document, plus `index.json`) | script-owned | `lore_tool.py baseline save` |
| `planning/series-status.json`, `lore-index.json`, `quality-metrics.json`, `system-health.json` | derived (gitignored) | `sync-state.sh`, `quality-check.sh`, `system-health-check.sh` |

The canon guard denies Edit/Write on derived and script-owned files.

## Lore store

One Markdown file per entity in `lore/{characters,locations,factions,items,systems,world}/`, plus `timeline.md`,
`ideas.md`, and `references.md`. Each file has YAML front matter (`id`, `type`, `name`, `aliases`) and a body of facts:

```
- [evelyn-roth#014] Born in 1986 in Lincoln Square, Chicago. {notes | StoryNotes.md > Character Notes > Evelyn Roth > History}
```

Facts have stable per-entity IDs that are never reused, and provenance (status, sources, optional `secret`/`known_by`/
`supersedes`/`conflict`). The full specification is in `.agents/reference/lore-format.md`.

`automation/lorelib.py` parses the format. `automation/lore_tool.py` provides:

| Command | Purpose |
| --- | --- |
| `index` | build `planning/lore-index.json` (alias → entity, fact → file); detect alias collisions and duplicate IDs |
| `lookup <name>` | resolve any alias (case, punctuation, and leading "the" ignored) and print the entity's facts |
| `find <text>` | fuzzy fact search, used to dedupe before adding |
| `next-id <slug>` | next unused fact ID (also scans `ingest-log.md`, so removed IDs are never reused) |
| `check` | format, provenance, idea/canon separation, ledgers present, canon-lock drift |
| `manifest has/add <file>` | content-hash record of ingested files (idempotent ingest) |
| `baseline diff/save/list` | tracked documents: section-level diff against the last ingested copy, with the facts citing each changed section |

## Canon lock

Priority: `published > drafted > outlined > notes > idea`. The lock is enforced in three places:

1. **Edit time.** `automation/canon_guard.py` is a `PreToolUse` hook on `Edit|Write|MultiEdit`. It denies edits to
   installments whose front matter says `published`, and any change that alters or removes a fact line tagged
   `published:ep-NNN` in `lore/` or `ledgers/`. Additions are allowed.
2. **Sync time.** `series_state.py` appends each newly published installment (SHA-256) and its published fact lines
   to `ledgers/canon-lock.json`. It never overwrites an entry, except for IDs listed in `ledgers/retcons.md`.
3. **Check time.** `lore_tool.py check` compares current files with the lock. It catches changes made outside
   Claude (by hand, or with other tools).

`ledgers/retcons.md` is the only unlock. Agents add entries only when the user explicitly approves a specific retcon.

## Ledgers

- `threads.md`: setups, promises, and mysteries with status `open | paid | dropped` and planned or actual payoff
- `reveals.md`: an author-only secrets table, then per installment what the reader learns and what each character learns
- `hooks.md`: opening and closing hooks per installment, and where each was answered
- `retcons.md`: approved exceptions to the canon lock

## Ingestion (lore-keeper)

`/ingest` runs the `lore-keeper` procedure (`.agents/roles/lore-keeper.md`) over `inbox/`. It checks the manifest,
segments and classifies the material, looks up each entity, dedupes and merges, files each fact in one home, auto-resolves
minor conflicts, queues major ones in `questions.md`, logs everything to `ingest-log.md`, then moves the file and records it
in the manifest.

A **tracked document** (one the author re-sends under the same name, such as the master story notes) is diff-ingested:
`lore_tool.py baseline diff` compares the new copy with `inbox/baselines/<name>` and the lore-keeper processes only the
added, changed and removed hunks, renamed sections and moved lines. Removed text never deletes lore on its own; facts
whose only source disappeared are put to the author as one question. After the run, `baseline save` stores the new copy.

The `SubagentStop` hook for `lore-keeper` runs `lore_tool.py check` and returns any errors to the agent
once, so it can fix them before finishing.

## Linked Google documents

`external/documents.json` lists Google Docs and Sheets with per-document `access` (`none`/`read`/`read-write`),
`auto_update`, and for sheets the writable input cells. Claude uses the claude.ai Google connectors;
`automation/external_docs.py` handles the deterministic parts (change detection, staging story notes for diff
ingest, reading sheet fields from a CSV export of the first tab, planning exact cell writes from
`ledgers/status-changes.md`, recording author edits on the sheet, Markdown snapshots in `manuscript/status/`).
The `PreToolUse` hook `automation/google_guard.py` enforces the registry on every connector call: unregistered or
read-only documents are never changed, sheet writes stay inside `write_ranges` and never carry formulas, structural
sheet changes are refused, and doc edits must be suggestions. Reference: `.agents/reference/external-documents.md`.

## Roles and skills

Canonical roles live in `.agents/roles/` and canonical skills in `.agents/skills/`. Claude adapters (`.claude/agents/`,
`.claude/skills/`) only point at them. `automation/manifest_lists.py` is the single list that the health and verify checks enforce.

## Hooks

| Event | Script | Effect |
| --- | --- | --- |
| SessionStart | `session-init.sh` | sync, health check, series summary as context |
| PreToolUse Edit/Write/MultiEdit | `canon_guard.py` | canon lock and derived-file protection |
| SubagentStop `installment-writer` | `installment-completed.sh` | sync, writing signals, completion log |
| SubagentStop `lore-keeper` | `lore-keeper-completed.sh` | sync, lore check (errors returned to the agent once) |
| PreCompact | `pre-compact-backup.sh` | copy of all source directories to `backups/` |
| SessionEnd | `session-summary.sh` | word-delta log |

## Validation

`./verify-system.sh` checks required files and directories, role and skill adapters and metadata, shell and Python
syntax, JSON validity, hook wiring, stale references, unit tests (`automation/tests/`), sync, lore check, and health.

## Quality signals

`automation/quality-check.sh` records mechanical signals (words, scenes, paragraph lengths, dialogue share).
They flag anomalies. They do not measure literary quality.
