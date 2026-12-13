# Status changes

Changes the story makes to a character's System status that a linked sheet tracks (titles, class, level, Dao, ...).
Format: `.agents/reference/external-documents.md` > Status changes. The sheet computes stats from these entries;
stat numbers are never written.

```
- SC-NNN | <where: ep-NNN sNN, or - > | <document id> | <field> | <add|remove|replace|set|increase> <value> | <state>
```

States: `pending` (not on the sheet yet), `applied YYYY-MM-DD`, `already-present YYYY-MM-DD`,
`from-sheet YYYY-MM-DD` (the author changed the sheet directly; the sheet wins), `cancelled`.

## Entries

- SC-001 | - | lyn-status | Race | set [F] Cainite | from-sheet 2026-12-10
- SC-002 | ep-001 s04 | lyn-status | Titles | add Chosen | applied 2026-12-10
- SC-003 | ep-001 s05 | lyn-status | Cultivation Manual | set F-Grade Cultivation Manual | applied 2026-12-10
