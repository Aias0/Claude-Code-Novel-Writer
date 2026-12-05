# Serial Fiction Writer v5

A Claude Code workspace for **serialized fiction**: stories released in installments over time.

Forked from Multi-Agent Novel Writer v4.1 and reworked around:

- a **series → arc → installment → scene** hierarchy with per-installment status
  (`idea / outlined / drafted / revised / scheduled / published`)
- **published = locked canon**, enforced by a `PreToolUse` hook, an append-only canon lock, and a checker
- a **lore store** of Markdown entity files with stable fact IDs, alias resolution, and per-fact provenance
- **ledgers** for open threads and promises, reveals (reader vs. character knowledge), hooks, and approved retcons
- a **lore-keeper** agent that ingests raw notes from `inbox/` without duplicating or discarding anything,
  asks you about real conflicts, and logs every action

## Quick start

```bash
./launch-novel.sh
claude
```

Inside Claude Code:

```text
/ingest                  # file the notes you dropped into inbox/
/plan-series             # series bible + arc roadmap
/plan-arc 1              # arc plan + installment outlines with scenes
/write-installment       # draft the next installment
/revise-installment ep-003 tighten the ending
/continuity-pass arc-01
/publish-installment ep-003 2027-01-10 <url>
```

## Layout

```text
AGENTS.md                     canonical guidance (CLAUDE.md imports it)
.agents/roles/                8 canonical specialist roles
.agents/skills/               7 canonical workflows
.agents/reference/lore-format.md   file formats for lore, ledgers, questions, log
.claude/                      agents, skills, output style, hooks (settings.json)
series/                       series bible, arcs
manuscript/outlines|installments|recaps/
lore/                         characters, locations, factions, items, systems, world, timeline, ideas, references
ledgers/                      threads, reveals, hooks, retcons, canon-lock.json
inbox/                        drop raw notes here; processed/ archive; baselines/ last copy of tracked documents
questions.md  ingest-log.md
planning/                     derived only (gitignored)
automation/                   lorelib, lore_tool, canon_guard, series_state, hooks, dashboard, tests
```

## Requirements

- Python 3.9+ (standard library only)
- Bash (Git Bash on Windows)
- Claude Code

## Documentation

- `Documentation/User-Guide.md`
- `Documentation/System-Architecture.md`
- `.agents/reference/lore-format.md`
- `CHANGELOG.md`
