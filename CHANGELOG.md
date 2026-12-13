# Changelog

## 5.7.1 - 2026-12-13

### Fixes
- **Formula tracking ignored Google's cached results.** Google's .xlsx export wraps formulas Excel lacks as
  `=IFERROR(__xludf.DUMMYFUNCTION("<formula>"),<cached value>)`, and the cells an array formula spills into as
  `DUMMYFUNCTION("""COMPUTED_VALUE""")`. Both carry results, so a new title or manual on the sheet was reported as
  `FORMULAS CHANGED`. `status_calc.py` now compares only the inner formula and drops spill cells
  (`normalize_formula`); older baselines are normalised when compared.
- **Placeholder braces in note headings.** `lorelib.heading_title` drops `{` and `}` (`## Ilune {BLOODLINE}'Velith`
  is cited as `Ilune BLOODLINE'Velith`), because braces delimit provenance and such a section could not be cited.

## 5.7.0 - 2026-12-10

### Character sheet formula tracking
- `status_calc.py catalog` now also compares the character sheet's calculation (every formula in the .xlsx
  export, plus each bonus tab's header row) with the baseline the script was last verified against
  (`external/state/<doc>-formulas.json`). New or edited entries only refresh the catalogue; a calculation change
  prints `FORMULAS CHANGED` with the changed cells and exits 4.
- `/sync-docs` (and `/ingest`, which now runs the catalogue step for the character sheet) then rebuild
  `status_calc.py` to match, following "Rebuilding the script" in `.agents/reference/character-status.md`: change
  the calculation, add tests, reach parity, and record the new formulas with `status_calc.py accept-formulas`
  (refused without parity). `status_calc.py formulas` lists pending changes; `render` and `./verify-system.sh` warn
  until they are accepted. The first refresh records the baseline when parity passes.
- The rebuild procedure also brings `external/documents.json` in line with the sheet (moved cells, new input fields
  with their `write_ranges`, new bonus tabs), after one batched approval from the author. The Google guard reads
  the registry on every call, so it needs no change of its own.

### Rebuilt for the current character sheet
- **Treasures:** new list field (`Status!B25`, registered as a field and write range) and bonus tab. Entries are
  `[Quality] Treasure` or `Treasure [Quality]`; no quality means Average, or the treasure's first row if it has none.
- **Classes:** the bonus columns moved to D (Bonus) and E (Level).
- **Default attribute cap:** a race without a cap (or no race) uses `'Bonus Breakdown'!I17` by grade (F, E, ...).
- **Base Attributes:** the sheet now counts it like All Attributes (every stat but Luck); the script mirrors the sheet
  exactly, and the old deliberate difference is gone.
- Registry: Attribute Cap, Lifespan and Other bonuses moved to `Status!B27`, `B28`, `B29:B60`.

## 5.6.0 - 2026-12-09

### Books dropped in the inbox
- `/ingest` no longer files an EPUB into lore. `automation/dotf_books.py add <file.epub> [--book N]` creates
  `reference/books/Book-N/` (the EPUB plus `chapters/` with one Markdown file per chapter and `INDEX.md`, the same
  layout as Books 1-4). The book number comes from the file name (`(Book N)`), `calibre:series_index`, or a leading
  number in the EPUB title; otherwise the author is asked. An existing `Book-N` is replaced only with `--force`.
- The converter also reads EPUB 3 nav tables of contents and `Chapter N: Title` labels. Books 1-4 convert unchanged.

## 5.5.0 - 2026-12-09

### Defiance of the Fall books reference
- `reference/books/Book-N/chapters/` holds Books 1-4 as one Markdown file per chapter (front matter, `INDEX.md` per
  book; System notifications as blockquotes). `automation/dotf_books.py build` regenerates them from the EPUBs;
  `find` searches them and prints anchors (`dotf-book-N > Chapter M: <Title>`).
- The books rank above the wiki and below notes. The wiki's facts-versus-events and promotion rules apply to them
  (`.agents/reference/dotf-books.md`). AGENTS.md, CLAUDE.md and the roles now tell agents to search `reference/`
  for any DotF question instead of stopping at `lore/`.

### Lore links to the DotF reference
- New provenance field `ref:` cites the wiki section or book chapter a canon-based fact draws on
  (`dotf-wiki > Page > Section`, `dotf-book-N > Chapter M: Title`). 40 existing facts were given one.
- `automation/ref_links.py` (run by `./sync-state.sh`) adds a `> DotF reference:` header line to lore files whose
  name or alias exactly matches a wiki page (override with `dotf_wiki:` in front matter), and renders each `ref:` as
  a `(see ...)` link in the fact text. Published facts are never changed. `lore_tool.py find` ignores the links.

## 5.4.0 - 2026-12-06

### Defiance of the Fall wiki reference
- `automation/dotf_wiki.py build <dump.xml>` converts the fandom wiki dump (main-namespace articles only) into
  `reference/dotf-wiki/`: one Markdown page per article, `INDEX.md`, redirect and infobox aliases. `lookup` and
  `find` search it and print provenance anchors (`dotf-wiki > Page > Section`).
- The wiki ranks below notes in the ground-truth order. Timeless facts are usable whichever book revealed them.
  DotF events and states are used only once the project's story reaches them. A wiki fact used wholesale in story
  material is promoted to lore automatically; partial or conflicting use is queued for the author
  (`.agents/reference/dotf-wiki.md`).
- The canon guard denies edits under `reference/`. Roles and skills (write, revise, publish, continuity) apply the rules.

## 5.3.0 - 2026-12-05

### Status of other characters
- `automation/status_calc.py`: computes a character's System status with the same formulas as the linked character
  sheet, from a `## Status inputs` table in their lore file (opt-in), and writes a compact generated `## Status`
  section. Free points are spent automatically by a build weighting (or given explicitly); base attributes follow the
  1-5-10 scale. "Base Attributes" bonuses count as All Attributes.
- The bonus tables are cached from the sheet (`catalog` key in `external/documents.json`, `.xlsx` export), and every
  refresh checks the script against the sheet's own Status tab (parity).
- Story changes use `ledgers/status-changes.md` with the document `char:<slug>` and `status_calc.py apply`.
- The canon guard refuses hand edits to the generated section; `./sync-state.sh` re-renders it.

## 5.2.0 - 2026-12-05

### Linked Google documents
- `external/documents.json`: the author's list of Google Docs/Sheets with per-document access (`none`, `read`,
  `read-write`), `auto_update`, writable cells and named fields. Edits to it require confirmation.
- `automation/google_guard.py` PreToolUse hook enforces the list on every Google connector call (writable cells only,
  no formulas or structural changes, doc edits as suggestions).
- `automation/external_docs.py`: change detection, story-notes staging for diff ingest, sheet field reads (author
  edits on the sheet win and are recorded), push planning from `ledgers/status-changes.md`, installment snapshots
  in `manuscript/status/`.
- New `/sync-docs` skill; `/ingest` pulls changed Google notes first; `/write-installment`, `/revise-installment`
  and `/publish-installment` record status changes, push them, and take start/end snapshots.

## 5.1.0 - 2026-12-05

### Tracked documents (diff ingest)
- `lore_tool.py baseline diff|save|list`: keeps the last ingested copy of a recurring document in `inbox/baselines/`
  and reports only what changed (by section, with the facts citing each section; renamed sections and moved lines
  detected; line endings ignored). Former document names are kept as `aka`.
- `/ingest` and the lore-keeper diff-ingest tracked documents: UPDATED, SOURCE-REMOVED and ANCHOR-UPDATED log actions;
  removed text never deletes lore without a question.
- `inbox/baselines/` is script-owned (canon guard).

### Fixes
- A `|` in a source heading broke provenance parsing; source anchors now write it as `/` and `lore_tool.py check`
  rejects unknown provenance fields.

## 5.0.0 - 2026-12-05

Serial Fiction Writer. Breaking rework from single-novel to serialized fiction.

### Structure
- Replaced flat `manuscript/chapters/` with series → arc → installment (`ep-NNN`) → scene:
  `series/series.md`, `series/arcs/`, `manuscript/outlines/`, `manuscript/installments/`, `manuscript/recaps/`.
- Installment status (`idea/outlined/drafted/revised/scheduled/published`) is authored in front matter, not inferred from word count.
- `planning/` is now derived-only and gitignored. Removed `novel-outline.json`, `chapter-status.json`, `plot-progress.json`,
  `scene-tracker.json`, `style-guide.json`, `manuscript/metadata.json`, `characters/`, `worldbuilding/`.

### Canon
- Canon priority: published > drafted > outlined > notes > idea.
- Published = locked canon: `automation/canon_guard.py` PreToolUse hook, append-only `ledgers/canon-lock.json`,
  drift detection in `lore_tool.py check`, and `ledgers/retcons.md` as the only unlock.

### Lore and ledgers
- Lore store of Markdown entity files with stable fact IDs, aliases and provenance (`.agents/reference/lore-format.md`).
- `automation/lore_tool.py`: index, alias lookup, fuzzy find, next-id, check, ingest manifest.
- Ledgers: `threads.md`, `reveals.md`, `hooks.md`, `retcons.md`; plus `questions.md` and `ingest-log.md`.

### Agents and skills
- New `lore-keeper` role and `/ingest` skill (inbox → lore, conflict queue, audit log, idempotent).
- `chapter-writer` → `installment-writer`; plot-architect, continuity-editor and smart-planner rewritten for serials.
- Skills: `plan-novel` → `plan-series`; `write-chapter` → `write-installment`; `revise-chapter` → `revise-installment`;
  `finalize-manuscript` → `publish-installment`; new `plan-arc` and `ingest`; `continuity-pass` adapted.
- Output style renamed to Serial Novelist.

### Removed
- OpenAI Codex (`.codex/`) and Pi (`.pi/`) adapters. The `.agents/` core stays harness-neutral.
- Unwired legacy scripts: duplicate-checker, auto-sync-progress, performance-monitor, auto-backup, backup,
  codex-chapter-completed, setup-enhancements.

### Tooling
- `sync-state.sh` now runs `automation/series_state.py`. The dashboard, health, verify, session and backup scripts were rewritten.
- Unit tests in `automation/tests/` for the lore tool, canon guard and series state; `verify-system.sh` runs them.

## 4.1.0 - 2026-08-21

### Shared multi-harness core

- Added root `AGENTS.md` as the canonical project instruction file.
- Added canonical specialist definitions under `.agents/roles/`.
- Added canonical Agent Skills workflows under `.agents/skills/`.
- Changed `CLAUDE.md` to import `AGENTS.md` and keep only Claude-specific adapter notes.
- Replaced full Claude role and skill copies with thin adapters to the shared core.

### OpenAI Codex

- Added `.codex/config.toml` with bounded multi-agent concurrency.
- Added seven project custom agents under `.codex/agents/`.
- Added `.codex/hooks.json` for session start, chapter completion, pre-compaction backup, and session-end logging.
- Added a JSON-safe Codex `SubagentStop` adapter for chapter maintenance.
- Documented `$skill-name`, `/skills`, `/agent`, and `/hooks` usage.

### Pi

- Added native discovery through `.agents/skills/`.
- Added `.pi/prompts/` templates for short `/plan-novel`, `/write-chapter`, `/continuity-pass`, `/revise-chapter`, and `/finalize-manuscript` commands.
- Added direct canonical-role fallback so Pi works without a third-party subagent extension.
- Documented `/skill:<name>` invocation and project trust.

### Automation and validation

- Generalized session temporary-file names beyond Claude Code.
- Expanded system health and verification across Claude Code, Codex, and Pi.
- Added JSON and TOML validation for harness configuration.
- Updated the launcher to detect all three supported CLIs.

### Documentation

- Rebranded v4.1 as Multi-Agent Novel Writer.
- Added a compatibility guide and cross-harness invocation matrices.
- Rewrote the README, user guide, architecture guide, and documentation index.

## 4.0.0 - 2026-08-21

### Claude Code modernization

- Replaced active `Task` terminology with the current `Agent` tool.
- Replaced the stale `PostToolUse` agent-name matcher with a `SubagentStop` hook for `chapter-writer`.
- Removed the `.claude/context-injection.txt` feedback loop from the active architecture.
- Added project skills for planning, chapter drafting, continuity review, revision, and manuscript finalization.
- Moved the Autonomous Novelist output style into `.claude/output-styles/`.
- Updated project settings to select the project output style directly.
- Rewrote `CLAUDE.md` as concise stable project instructions.
- Rebuilt all seven agent definitions around current Claude Code tool names and bounded responsibilities.

### Automation

- Reworked `sync-state.sh` so manuscript files are the source of truth.
- Reworked chapter-completion maintenance around the `SubagentStop` lifecycle.
- Replaced the old numeric quality-control system with mechanical writing signals and explicit warnings that they do not measure literary quality.
- Reworked session initialization to inject a concise current-state summary through hook stdout.
- Reworked session summaries to use the hook `session_id`.
- Rebuilt system health and verification checks around the v4 layout.
- Removed automatic package installation and bypass-permission recommendations from setup.

### Documentation

- Rewrote the README, user guide, and architecture guide for v4.
- Corrected the `scene-writer` versus `chapter-writer` drift.
- Documented current project skill, output style, subagent, and hook locations.

### Compatibility

- `setup-enhancements.sh` remains as a wrapper around `launch-novel.sh`.
- Existing manuscript, planning, character, worldbuilding, dashboard, backup, and ancillary automation files remain in place unless superseded by the v4 scripts.
