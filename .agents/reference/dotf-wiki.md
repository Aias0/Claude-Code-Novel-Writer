# Defiance of the Fall wiki reference

A read-only Markdown copy of the Defiance of the Fall fandom wiki, for DotF facts that the project's own material
does not cover. It is **reference material, not project lore**: it ranks below the author's notes and below every
installment, outline and lore fact.

## Where it is and how to search it

| What | Where |
| --- | --- |
| One file per wiki article (762 articles; redirects are listed as aliases) | `reference/dotf-wiki/pages/<slug>.md` |
| Alphabetical index with categories and aliases (grep it, don't read it whole) | `reference/dotf-wiki/INDEX.md` |
| Build details (dump date, counts) | `reference/dotf-wiki/meta.json`, `python3 automation/dotf_wiki.py info` |

```bash
python3 automation/dotf_wiki.py lookup "Zac"                 # name, redirect or infobox alias -> page, sections
python3 automation/dotf_wiki.py lookup "Tutorial" --full     # print the whole page
python3 automation/dotf_wiki.py find "first mission"         # phrase search; prints file:line, anchor, snippet
```

Grep over `reference/dotf-wiki/pages/` works too. Pages link to each other with relative Markdown links.
Character pages may have subpages (`zachary-atwood--cultivation.md`, `--gear`, `--titles`, `--status-sheets`).

Everything under `reference/` is generated and read-only. The canon guard denies edits. To refresh it from a
newer dump: `python3 automation/dotf_wiki.py build <path to *-current.xml>`.

## Linking lore to the reference

Lore files link back to the reference automatically (`automation/ref_links.py`, run by `./sync-state.sh`):
a `> DotF reference:` header line to the matching wiki page, and `(see ...)` links in facts that carry a `ref:` anchor
to a wiki section or book chapter. The format is in `.agents/reference/lore-format.md` > Reference links. When
answering a DotF question from lore, follow those links to the cited passage.

## Rank

The wiki sits between notes and ideas in the ground-truth order (`AGENTS.md` > Canon priority):

```
user > published > drafted > outlined > notes > DotF books > DotF wiki > ideas > derived state
```

- The project always wins. When the wiki disagrees with the author's notes, lore, outlines or installments, the
  project's version stands. This is intended divergence (it is an alternate Earth, and Evelyn's presence changes
  things), not a continuity error. Never "correct" project material to match the wiki.
- The wiki is fan-written and can be wrong, incomplete or speculative. "Word of God" pages and
  `[ref: discord...]` notes are the DotF author's out-of-story statements, still at wiki rank.
- Use the wiki only to fill gaps. Before using it, check the project first: `python3 automation/lore_tool.py lookup` / `find`.
- The original books (`reference/books/`, `.agents/reference/dotf-books.md`) outrank the wiki. When the books cover
  a point, check them (`python3 automation/dotf_books.py find`); if the wiki disagrees, the books win.

## Facts versus events: what may be used when

DotF material falls into two kinds. Judge each item you take from the wiki.

**1. Factual information: usable at any time, whichever book revealed it** (unless project lore contradicts it).
How the world *is*, independent of the DotF plot's progress:
- how the System, Classes, skills, titles, attributes, grades, races, cultivation, Dao, Nexus Coins and so on work
- cosmology, species, the Multiverse, and the history of everything before the Integration (eras, empires,
  the Technocrats, a character's origin or ancestry)
- places, factions and people that already exist, and their nature (but not what they later do, see 2)

A fact revealed late in the books is still a fact from the start of the story. It is not automatically
*known* to anyone in the story, though: characters know only what they have learned (`ledgers/reveals.md`), and
putting a late-book revelation in front of the reader is a reveal decision for the author. Track it as a
`secret` if it is used.

**2. Events and states: not used or assumed until the project's story has reached that point** (and, even
then, not if the project's story contradicts them). Everything that *happens* in the DotF plot after the
Integration:
- fights, deaths, deals, discoveries, foundings (Port Atwood, empires), wars and crusades
- what any character gains or becomes: levels, grades, Classes, titles, items, bloodlines, Dao, relationships, positions
- the **current-state values in infoboxes** (grade, age, title, affiliation, partners, gear). Infoboxes show the
  latest state the wiki records, often many books ahead. Read them as "eventually", never as "now".

Most wiki pages cite their source after each statement (`Chapter 70`, `Book 2, Chapter 16`,
`Ch 1,060 / Bk 13 Ch. 2`). Use those citations to place an event. The `Timeline` page gives dates as years since
the Integration (year 0); chapter summary pages (`Chapter 1`, ...) and `Dramatis Personae` pages help too.

**The project's current point** is the in-world time reached by its latest installment with status `drafted` or
later (`lore/timeline.md`, `planning/series-status.json`, the latest recap). When you work on a specific
installment, its own in-world time is the point.
- DotF events up to that point may be assumed to have happened in the background, unless the project's story,
  notes or lore say otherwise. Remember that the project starts a little under a week before the Integration,
  and that its Earth may diverge.
- DotF events after that point must not appear in, be assumed by, or be foreshadowed as certain in
  installments, outlines, character knowledge or lore. A planner may *propose* one for a future installment
  as an explicit proposal for the author (`lore/ideas.md` or the arc plan's open questions), never as established.
- If you can't tell whether an event comes before or after the point, treat it as later and say so.

## Promoting wiki facts into lore

Wiki facts are looked up when needed. They are **not** imported in bulk. A wiki fact becomes project lore only
when the story uses it, meaning an outline or installment. Whoever records the facts that story material
establishes (the `write-installment` step 7, `publish-installment` step 8, `lore-keeper`, `plot-architect` when
filing outline facts) applies these rules:

| The story material ... | Action |
| --- | --- |
| uses a wiki fact **wholesale**: all of it, as the wiki states it, with nothing in the project contradicting it | **Promote it automatically.** File it as a normal lore fact (lookup first; one home per fact). Status from the story material (`outlined:ep-NNN`, `drafted:ep-NNN`; publishing later promotes it to `published:ep-NNN` as usual). Source: the installment plus the wiki anchor, e.g. `{drafted:ep-003 \| ep-003; dotf-wiki > Tutorial > New Earth's Tutorial}`. Log: `- ADDED <id> -> <file> (drafted:ep-003; src: ep-003; dotf-wiki > Tutorial > New Earth's Tutorial) wiki promotion` |
| uses **only part** of a wiki fact, or a changed version of it | File only what the story itself establishes, sourced to the installment alone, as usual. **Ask before importing the whole wiki fact.** Queue a `decision` question (format below) and log `QUEUED`. |
| uses a wiki fact that **contradicts** anything in the project (lore, notes, outlines, prose, ledgers) | The project's version stands. Do not import the wiki fact. **Ask** whether any of it should be imported. Queue a `decision` question and log `QUEUED`. |
| only consulted the wiki (for planning or research) without putting the fact in story material | Do nothing. Nothing is imported. |

Get the anchor for the source from `dotf_wiki.py find` (the `anchor:` line): `dotf-wiki > <Page title> > <Section path>`.
A promoted event (category 2) is filed only once the story has actually reached it, which is automatically the case when an
installment depicts it.

Question format for a partial or conflicting use (in `questions.md`, next free `Q-NNN`; in an interactive
session, also ask with `AskUserQuestion`):

```markdown
## Q-NNN Import wiki fact: <short name>
- status: open
- kind: decision
- version A: <what the story uses> {ep-NNN}
- version B: <the full wiki fact> {dotf-wiki > Page > Section}
- conflicts with: <fact IDs or files, if any>
- affects: ep-NNN, <fact IDs>
- options: (1) import the whole wiki fact, with the project's version overriding any conflicting part; (2) keep only what the story uses; (3) other
- answer:
```

## Continuity checks

- Project material that differs from the wiki is **not** a finding. Divergence is allowed.
- A DotF detail in a draft that matches neither the project's lore nor the wiki: **possible concern** (it may be invented or misremembered).
- A draft, outline or lore fact that uses or assumes a DotF event past the project's current point: **likely inconsistency**.
- A character acting on a late-book fact they have not learned: a knowledge leak, as for any other secret.
