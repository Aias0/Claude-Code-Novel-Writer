# Lore format specification

Every role that reads or writes story canon follows this file. `automation/lore_tool.py`
parses exactly this format, so deviations are reported by `lore_tool.py check`.

## Source versus derived

| Path | Kind | Who writes it |
| --- | --- | --- |
| `series/`, `manuscript/`, `lore/`, `ledgers/*.md`, `questions.md`, `ingest-log.md`, `inbox/` | SOURCE | agents and the user |
| `planning/` (everything) | DERIVED | `sync-state.sh`, `lore_tool.py index`, other scripts |
| `ledgers/canon-lock.json`, `inbox/.manifest.json`, `inbox/baselines/` | SCRIPT-OWNED | only `sync-state.sh` and `lore_tool.py` |

Never edit DERIVED or SCRIPT-OWNED files by hand or with Edit/Write tools. The canon guard hook denies it.

## Canon priority

When two facts disagree, the higher status wins unless the user decides otherwise:

```
published  >  drafted  >  outlined  >  notes  >  idea
```

The Defiance of the Fall wiki (`reference/dotf-wiki/`) ranks below `notes` and is not lore. A wiki fact enters
`lore/` only when story material uses it; see `.agents/reference/dotf-wiki.md` for when it is promoted
automatically and when to ask first.

`published` facts are **locked canon**. They are never edited or removed. A later correction is a new fact,
an errata note, or a story event, unless the user approves a retcon entry in `ledgers/retcons.md`.

## Entity files

One file per entity:

```
lore/characters/<slug>.md    people, creatures with personhood, named groups of individuals
lore/locations/<slug>.md     places at any scale (city, district, building, region)
lore/factions/<slug>.md      organisations, sects, governments, companies
lore/items/<slug>.md         objects, artifacts, gear, materials
lore/systems/<slug>.md       rules: magic, classes, skills, titles, rituals, game mechanics
lore/world/<slug>.md         cosmology, regions too abstract for locations, history eras, species
lore/timeline.md             dated events (type: timeline)
lore/ideas.md                speculative material, never canon (type: ideas)
lore/references.md           external links, art, research material (type: references)
```

Slugs are lowercase ASCII words joined by hyphens: `evelyn-roth`, `create-blood-draught`.

A character file may also hold a `## Status inputs` table and the generated `## Status` section that
`automation/status_calc.py` writes after it (System status of characters other than Lyn). Neither holds fact
bullets; the format is in `.agents/reference/character-status.md`.

### Front matter

```markdown
---
id: character.evelyn-roth
type: character
name: Evelyn Roth
aliases: [Evelyn, Lyn, Evelyn Adele Roth, Lady of Ars Obscura]
---
```

- `id` is `<type>.<slug>` and must match the file path. IDs never change once created.
- `aliases` lists every name, nickname, title, or epithet that refers to this entity.
  The `name` counts as an alias automatically. Two entities may not share an alias.
  Matching ignores case, punctuation, and a leading "the".
- Quote an alias with double quotes only if it contains a comma.

### Facts

A fact is one discrete, checkable statement. Two forms:

**Line fact** (most facts):

```markdown
- [evelyn-roth#014] Born in 1986; grew up in Lincoln Square on Chicago's North Side. {notes | StoryNotes.md > Character Notes > Evelyn Roth > History}
```

**Block fact** (tables, stat blocks, verbatim text, long recipes): the ID goes on a heading, and the block
runs until the next heading of the same or higher level.

```markdown
### [evelyn-roth#030] DotF status at tutorial start {notes | StoryNotes.md > Character Notes > Evelyn Roth > Status | Defiance of the Fall}

| Stat | Value |
| --- | --- |
| Level | 1 |
```

Fact ID: `<slug>#NNN`, where `<slug>` is the file's slug and `NNN` is a zero-padded counter of at least three digits.
IDs are never reused, even after a fact is superseded. Get the next ID with `python3 automation/lore_tool.py next-id <slug>`.

Fact text is written in a flat, factual, clinical register: plain statements of what is true, no figurative
language, dramatic phrasing or narrative voice (verbatim block facts excepted). Lore is read while drafting, and
flair in it leaks into the prose. Full rules: "Fact wording" in `.agents/roles/lore-keeper.md`.

Plain headings without an ID (`## History`) only group facts. Outside a block fact, every bullet in an entity
file must be a fact with an ID.

### Provenance

The `{...}` at the end of every fact holds pipe-separated fields:

```
{<status> | <source>[; <source>...] [| secret] [| known_by: <slug>, <slug>] [| supersedes: <fact-id>] [| superseded_by: <fact-id>]}
```

- **status**: `published:ep-NNN`, `drafted:ep-NNN`, `outlined:ep-NNN`, `notes`, or `idea` (only in `lore/ideas.md`).
- **source**: where the fact came from. Use `ep-NNN` for prose, or `<file> > <section path>` for notes.
  When a fact is merged from several sources, list them all separated by `; `.
  A fact promoted from the DotF wiki cites the story material and the wiki anchor:
  `{drafted:ep-003 | ep-003; dotf-wiki > Tutorial > New Earth's Tutorial}` (anchor from `dotf_wiki.py find`).
  The section path is the document's heading titles joined with ` > `, normalised the way
  `lorelib.heading_title` does it: drop markdown emphasis and escapes and a trailing colon, and write a `|` in a
  heading as `/` (`### **Status \| World of Darkness**` becomes `Status / World of Darkness`), because `|`
  separates provenance fields. Braces around placeholders are dropped for the same reason (`## **Ilune {BLOODLINE}'Velith**`
  becomes `Ilune BLOODLINE'Velith`). A source may go one level deeper than the headings to name a bold label or list
  item (`... > Tutorial > Rewards after the first mission`). `lore_tool.py check` rejects unknown provenance fields.
- **ref**: the DotF reference passages a fact draws on, separated by `; `: `dotf-wiki > <Page> > <Section>` or
  `dotf-book-N > Chapter M: <Title>` (anchors from `dotf_wiki.py find` / `dotf_books.py find`). Add it to every fact
  that states or depends on Defiance of the Fall canon (a canon character, class, skill, title, place or System rule),
  whatever its status. It is a citation, not a source: the fact still came from its `source`. Leave it off homebrew
  and the project's own plot. `ref_links.py` turns it into a link in the fact text (see below).
- **secret**: author-only truth that the reader has not been told. Track its reveal in `ledgers/reveals.md`.
- **known_by**: which characters (by slug) know a secret. `nobody` is allowed.
- **supersedes / superseded_by**: links between an old fact and the fact that replaced it.
  Superseded facts stay in the file and are marked, never deleted.

### Reference links (generated)

`automation/ref_links.py` (run by `./sync-state.sh`) writes two kinds of links into lore files. Never type or edit them by hand:

- **Header**: `> DotF reference: [DotF wiki: <Title>](...)` under the H1, for an entity whose name or alias exactly
  matches a wiki page title, redirect or infobox alias. Override a wrong or missing match in front matter with
  `dotf_wiki: [<page-slug>, ...]`, or `dotf_wiki: none`.
- **Fact links**: ` (see [DotF wiki: <Page> > <Section>](...), [DotF Book N, ch. M: <Title>](...))` at the end of the
  fact text, generated from `dotf-wiki` / `dotf-book-N` anchors in `ref:` or in the sources.

When writing a fact, put only the `ref:` field in; the link appears on the next sync, or run
`python3 automation/ref_links.py apply` right away. Published facts are locked: the script never changes them, so give a
fact its `ref:` before it is published. `ref_links.py check` reports anchors that point nowhere.

### Tracked documents

A document the author keeps editing and re-sends under the same file name (for example the master story notes)
can be **tracked**. Its last ingested copy is kept in `inbox/baselines/<file name>`, listed in
`inbox/baselines/index.json` with its hash and any former names (`aka`). Both are script-owned:

```bash
python3 automation/lore_tool.py baseline diff "inbox/<file>"            # what changed since the last ingest
python3 automation/lore_tool.py baseline save "inbox/processed/<file>" [--aka "<former name>"]
python3 automation/lore_tool.py baseline list
```

`baseline diff` exits 0 when nothing changed, 1 with changes, and 3 when the file is not tracked. It ignores line
endings and trailing spaces, and reports changes by section: `ADDED`, `REMOVED` and `CHANGED` hunks, renamed or
moved sections, and moved lines. For each section it lists the facts whose sources cite it, under the current name
and every former name. Facts keep the document name they were filed under; new and re-anchored facts cite the
current name.

### Placeholders

Unknown values stay visible: write `{TBD}` or `???` in the fact text, and add a matching open question to
`questions.md` only if a decision is needed soon.

## Ledgers

### `ledgers/threads.md` (open threads and promises)

```markdown
## T-001 Eidetic memory must be set up before it is used
- status: open            # open | paid | dropped
- kind: craft             # setup | mystery | promise | craft | subplot
- setup: evelyn-roth#041 (notes)
- promise: Readers see the memory's limits before it solves a problem.
- payoff: planned ep-002
- notes:
```

### `ledgers/reveals.md` (what the reader knows vs. what each character knows)

Starts with a **Secrets** table of author-only truths, then one section per installment:

```markdown
## Secrets (author-only)
| ID | Truth (fact) | Known by | Planned reveal |
| --- | --- | --- | --- |
| S-001 | adelheid-roth#006 | nobody | TBD |

## ep-001
### Reader learns
- ...
### Character knowledge changes
- evelyn-roth: learns the System exists (character knowledge, not yet the reader's)
```

### `ledgers/hooks.md` (cliffhangers and hooks)

```markdown
## ep-001
- opening hook: ...
- closing hook: ...
- answered in: ep-002
```

### `ledgers/retcons.md`

User-approved exceptions to the canon lock, one bullet per approved change:

```markdown
- ep-003: fix a typo in the published text (approved by the user 2027-01-04)
- evelyn-roth#014: birth year corrected to 1985 (approved by the user 2027-01-04)
```

Agents add an entry only when the user explicitly approves that retcon in the conversation.

## questions.md

```markdown
## Q-001 Free skill timing
- status: open            # open | answered
- kind: major-conflict    # major-conflict | decision | concern
- version A: ... {source}
- version B: ... {source}
- affects: tutorial-structure#012, ep-001
- answer:
```

## ingest-log.md

Append-only. One section per run, one line per action:

```markdown
## Run 2026-12-05T18:00Z: StoryNotes.md (sha256 1a2b3c4d)
- ADDED evelyn-roth#014 -> lore/characters/evelyn-roth.md  (src: StoryNotes.md > ... > History)
- MERGED evelyn-roth#022 <- second mention (src: ...) ; before: "..." ; after: "..."
- AUTO-RESOLVED legend#004 spelling "-CS-" -> "-SC-" ; kept: "-SC-" ; discarded variant recorded here: "-CS-"
- QUEUED Q-001 free skill timing (tutorial-structure#012 vs ep-001 outline)
- IDEA ideas#007 phone-charging ritual
- SKIPPED inbox/StoryNotes.md already ingested (sha256 1a2b3c4d)
- RESOLVED-BY-USER Q-001 -> version B ; facts changed: tutorial-structure#012
- UPDATED evelyn-roth#007 (diff H3) ; before: "Politics 3" ; after: "Politics 2"
- SOURCE-REMOVED evelyn-roth#014 (diff H5) ; dropped source "Notes.md > Merits" ; other sources remain
- ANCHOR-UPDATED evelyn-roth#001..#007 "Notes.md > Status" -> "Notes.md > Status (V20)" (section renamed)
- BASELINE "VtM + Defiance of the Fall.md" saved (sha256 297a0fa13823)
```

A diff-ingest run section names the baseline it compared against and the hunk count, and every action
in it cites its hunk (`diff H3`).
