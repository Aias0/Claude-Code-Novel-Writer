# Character status (characters other than Lyn)

Lyn's System status lives in her Google sheet (`.agents/reference/external-documents.md`). Every other character
whose status matters is tracked in their own lore file, and `automation/status_calc.py` computes it with the same
formulas as that sheet. Only the current status is kept; the ledger keeps the history of changes.

## How it works

- **The catalogue.** The bonus tables (Titles, Classes, Races, Dao, Cultivation, Treasures) and three settings
  (class gained at level, limited title slots, default attribute cap per race grade) come from the sheet named by the registry's `catalog` key. They are cached in
  `external/state/<doc>-catalog.json` (script-owned). The sheet is the only place they are edited: a new title, class,
  race or Dao must be added to the sheet first. `/sync-docs` refreshes the cache.
- **Parity.** Each catalogue refresh also runs the script on Lyn's inputs and compares the result with the sheet's
  own Status tab. `PARITY MISMATCH` means the script no longer reproduces the sheet: don't trust NPC status until
  it is fixed.
- **Formula tracking.** Each catalogue refresh also compares the sheet's *calculation* with the one the script was
  last verified against (`external/state/<doc>-formulas.json`, script-owned). The calculation is every formula in
  the workbook plus the header row of each bonus tab (the script reads those tabs by column position). New or
  edited entries (titles, classes, races, Lyn's inputs) are not calculation changes; they only refresh the
  catalogue. When the calculation changed, `catalog` prints `FORMULAS CHANGED` with the cells, and exits 4: the
  script has to be rebuilt (below). Parity alone can't catch this, because it only exercises Lyn's current entries.
  Until the rebuild is accepted, `render` warns and `./verify-system.sh` reports it.
- **Opt-in.** A character is tracked once their file has a `## Status inputs` table. `status_calc.py render` (also run
  by `./sync-state.sh`) writes the `## Status` section right after it. That section is generated: the canon guard
  refuses hand edits to it.

## The inputs table

```markdown
## Status inputs

| Field | Value |
| --- | --- |
| Level | 12 |
| Class | — |
| Race | [F] Human |
| Alignment | [Earth] Human |
| Titles | Chosen, Adventurer, Giantsbane |
| Limited Titles | |
| Dao | Seed of Inscription (Early) |
| Cultivation Manual | |
| Body Tempering | |
| Soul Strengthening | |
| Heart Cultivation | |
| Treasures | |
| Base | STR 3, DEX 5, END 4, VIT 4, INT 9, WIS 8, LCK 5 |
| Point Buy | auto |
| Build | INT 3, WIS 2, VIT 1 |
| Nexus Coins | 0 |
| Known by | evelyn-roth: Level, Race, Titles (ep-004 s02, Eye of Insight) |
```

Entries are written exactly as on the sheet: `[grade] Race`, `Stage of Dao (Proficiency)`, `[grade] Manual`,
`Technique [Stage]`, `[Quality] Treasure` or `Treasure [Quality]` (no quality means Average),
comma-separated lists. `—` or an empty cell means none. A name the catalogue doesn't list
is shown under **Check** in the Status section and gives no bonus.

- **Base**: what the character would have with no System, enhancements or external modifiers. The scale runs
  1 (preternaturally weak), 5 (average), 10 (preternaturally strong). Start at 5 and adjust from the
  character's established traits. For example, a notably intelligent character who isn't much of a fighter:
  `STR 3, DEX 5, END 4, VIT 4, INT 9, WIS 8, LCK 5`. A stat left out counts as 5.
- **Point Buy**: `auto` (default) spends all free points by **Build**. Or give explicit numbers (`INT 10, WIS 4`) when
  the story fixes them. Luck can't be bought.
- **Build**: relative weights for automatic point buy (`INT 3, WIS 2, VIT 1`: half the points to Intelligence, a
  third to Wisdom, a sixth to Vitality). Choose it from how the character fights and thinks. If it's left empty,
  stats with a high Base are favoured. A stat at the attribute cap gets no more points; the rest flow to the others.
- **Known by** (repeatable rows): who has read this character's status, which parts, and how. The status is
  author-side truth: a character only knows the parts an ability let them read, as of when they read it. Record the
  reveal itself in `ledgers/reveals.md` as well (with the values seen, since the status will change later).

## Changes from the story

Record them in `ledgers/status-changes.md` like Lyn's, with the document `char:<slug>`:

```
- SC-012 | ep-004 s02 | char:thea-marshall | Titles | add Giantsbane | pending
- SC-013 | ep-004 s05 | char:thea-marshall | Level | increase 3 | pending
```

Fields are the input fields above, except Known by. `add`/`remove`/`replace` work on list fields (Titles, Limited
Titles, Dao, the cultivation fields); `set` on any field; `increase` on Level and Nexus Coins. Then
run `python3 automation/status_calc.py apply`: it updates the inputs, marks the lines applied, and re-renders.
Exit 3 means Limited Titles would exceed the slots: ask the author which to drop.

## Rebuilding the script

Run this whenever `catalog` reports `FORMULAS CHANGED` (from `/sync-docs` or `/ingest`). Keep the .xlsx export it
was given; every step below uses it.

1. `python3 automation/status_calc.py formulas lyn-status` lists every changed cell (`old -> new`) and header.
   Read each new formula in the export, with the labels and neighbouring cells it refers to, and work out what it
   changes in the rules: how bonuses are classified or summed, earned free points, the attribute cap, the order of
   flat, percent and effect bonuses, slots, rounding, a new bonus source or tab, a moved column. Changes that leave
   the result the same (a reference shifted by an inserted row, a reformatted label) need no code change.
2. Change `automation/status_calc.py` so it computes what the new formulas compute: the calculation section
   (`classify`, `collect_bonuses`, the `lookup_*` functions, `earned_points`, `compute`) and, if a bonus tab's
   columns moved, the column indexes. Make the smallest change that reproduces the sheet; don't restructure the
   script.
3. Bring the registry (`external/documents.json`) in line with the sheet. Look for:
   - **moved cells** that it names (`fields`, `write_ranges`, `limits`, `catalog.settings`, `catalog.parity`);
   - **new input fields**: an entry cell on the Status tab that the new formulas read (for example a new
     `Treasures:` row). Each needs a `fields` entry (with `"list": ", "` if it holds a comma-separated list), its
     cell in `write_ranges` (otherwise the Google guard refuses pushes to it), and `limits`/`agent_note` entries if
     the sheet limits it. The script needs the same field in `LIST_FIELDS` or `SINGLE_FIELDS` and `INPUT_FIELDS`, and
     it goes into the inputs table format above;
   - **new or renamed bonus tabs** the calculation reads: `catalog.tabs`;
   - **removed fields or tabs**: drop them from the registry and the script.

   Ask the author **one batched question** that lists every proposed registry change (old -> new for each key), and
   edit `external/documents.json` only after they approve. `write_ranges` is the permission boundary for writing to
   the sheet, so never widen it unasked. Then run `python3 automation/external_docs.py check`. The Google guard
   reads the registry on every call, so it needs no change of its own.
4. Add or update a test in `automation/tests/test_status_calc.py` for each changed rule, so rules Lyn's entries
   don't exercise are still covered. Run `python3 -m unittest discover automation/tests`.
5. `python3 automation/status_calc.py parity lyn-status "<xlsx>"` must say `PARITY OK`. If it doesn't, keep fixing
   the script. If the change can't be reproduced (for example it depends on something the export doesn't contain),
   stop and ask the author; don't accept.
6. `python3 automation/status_calc.py accept-formulas lyn-status "<xlsx>"` records the new calculation as verified
   (it refuses without parity; `--force` only when the author approves a known difference). Then
   `python3 automation/status_calc.py render` and note which characters were RENDERED: their numbers changed.
7. Add a `CHANGELOG.md` entry and report to the author: which formulas changed, what the script now does
   differently, and which characters' status changed.

## Commands

```bash
python3 automation/status_calc.py catalog lyn-status "<xlsx export>"   # refresh the cache, parity, formula check
python3 automation/status_calc.py formulas [lyn-status] [--check]      # calculation changes not yet in the script
python3 automation/status_calc.py accept-formulas lyn-status "<xlsx>"  # after a rebuild: mark the formulas verified
python3 automation/status_calc.py render [slug ...] [--check]          # write (or check) Status sections
python3 automation/status_calc.py show <slug>                          # full calculation, bonus by bonus
python3 automation/status_calc.py apply [--dry-run]                    # apply pending char:<slug> ledger lines
```

The .xlsx export is Drive `download_file_content` with
`exportMimeType: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"`; the saved path is in the result.
