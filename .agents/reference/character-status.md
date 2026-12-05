# Character status (characters other than Lyn)

Lyn's System status lives in her Google sheet (`.agents/reference/external-documents.md`). Every other character
whose status matters is tracked in their own lore file, and `automation/status_calc.py` computes it with the same
formulas as that sheet. Only the current status is kept; the ledger keeps the history of changes.

## How it works

- **The catalogue.** The bonus tables (Titles, Classes, Races, Dao, Cultivation) and two settings (class gained at
  level, limited title slots) come from the sheet named by the registry's `catalog` key. They are cached in
  `external/state/<doc>-catalog.json` (script-owned). The sheet is the only place they are edited: a new title, class,
  race or Dao must be added to the sheet first. `/sync-docs` refreshes the cache.
- **Parity.** Each catalogue refresh also runs the script on Lyn's inputs and compares the result with the sheet's
  own Status tab. `PARITY MISMATCH` means the sheet's formulas changed: tell the author, and don't trust NPC status
  until the script is updated.
- **One deliberate difference:** "Base Attributes +N" counts as "All Attributes +N" (every stat except Luck). The
  sheet files it under Other bonuses, so parity can't be checked while Lyn holds such a title (the report says so).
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
| Base | STR 3, DEX 5, END 4, VIT 4, INT 9, WIS 8, LCK 5 |
| Point Buy | auto |
| Build | INT 3, WIS 2, VIT 1 |
| Nexus Coins | 0 |
| Known by | evelyn-roth: Level, Race, Titles (ep-004 s02, Eye of Insight) |
```

Entries are written exactly as on the sheet: `[grade] Race`, `Stage of Dao (Proficiency)`, `[grade] Manual`,
`Technique [Stage]`, comma-separated lists. `—` or an empty cell means none. A name the catalogue doesn't list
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

## Commands

```bash
python3 automation/status_calc.py catalog lyn-status "<xlsx export>"   # refresh the cache + parity check
python3 automation/status_calc.py render [slug ...] [--check]          # write (or check) Status sections
python3 automation/status_calc.py show <slug>                          # full calculation, bonus by bonus
python3 automation/status_calc.py apply [--dry-run]                    # apply pending char:<slug> ledger lines
```

The .xlsx export is Drive `download_file_content` with
`exportMimeType: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"`; the saved path is in the result.
