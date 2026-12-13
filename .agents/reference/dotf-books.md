# Defiance of the Fall books (reference)

The author's copies of the first nine Defiance of the Fall books (TheFirstDefier and J.F. Brink), converted to
one Markdown file per chapter. They are the **primary source** for DotF: when the books and the fan wiki
disagree, the books win. Like the wiki, they are **reference material, not project lore**, and rank below
everything the author and the project's story have established.

**For any question about Defiance of the Fall, search here.** After checking the project's own lore, search the books
and the wiki; don't answer from memory or from `lore/` alone when the books may cover the question.

## Where they are and how to search them

| What | Where |
| --- | --- |
| Chapter text (front matter: book, chapter, title, words) | `reference/books/Book-N/chapters/ch-NNN-<slug>.md` (`ch-000` is Book 1's prologue, `ch-999` Book 9's epilogue) |
| Chapter list per book, with word counts | `reference/books/Book-N/chapters/INDEX.md` |
| Source EPUBs | `reference/books/Book-N/*.epub` |

```bash
python3 automation/dotf_books.py find "Nexus Coins"            # phrase search, all books: file:line, anchor, snippet
python3 automation/dotf_books.py find "Tutorial" --book 1      # one book only
python3 automation/dotf_books.py info                          # chapter counts
```

Grep over `reference/books/` works too (for example the `Grep` tool with path `reference/books`). System
notifications (status screens, titles, quest prompts) are `>` blockquotes, and scene breaks are `* * *`.
Chapters are long (about 2,000 words), so read the region around a hit instead of whole chapters.

Coverage: Book 1 (prologue + chapters 1-112), Book 2 (1-101), Book 3 (1-105), Book 4 (1-98), Book 5 (1-92), Book 6 (1-92), Book 7 (1-87), Book 8 (1-76), Book 9 (1-71 + epilogue). For anything
after Book 9, only the wiki is available.

Everything under `reference/` is read-only, and the canon guard denies edits. To add a new book, drop its EPUB in
`inbox/` and run `/ingest`: it runs `python3 automation/dotf_books.py add inbox/<file>.epub [--book N]`, which creates
`reference/books/Book-N/` (EPUB plus `chapters/`) instead of filing anything into lore. To regenerate all chapters
from the EPUBs already in place: `python3 automation/dotf_books.py build`.

## Rank

```
user > published > drafted > outlined > notes > DotF books > DotF wiki > ideas > derived state
```

- The project always wins. Divergence from the books is intended (it is an alternate Earth, and Evelyn's presence
  changes things), not an error. Never "correct" project material to match the books.
- The books outrank the wiki. When the wiki states something the books contradict or don't support, go by the
  books and say so.

## Using book material

The rules in `.agents/reference/dotf-wiki.md` apply to the books unchanged, with "book" in place of "wiki":

- **Facts versus events.** How the world, the System, Classes and cultivation work may be used whichever
  book revealed it. Plot events and character states are not used or assumed until the project's story has reached that point.
  Each chapter is a point in the DotF timeline, so check where the project stands before using an event.
- **Characters know only what they've learned.** A late-book revelation is still a reveal decision for the author.
- **Promotion into lore.** A book fact becomes lore only when the story uses it. If used wholesale, promote it with source
  `ep-NNN; dotf-book-N > Chapter M: <Title>` (the `anchor:` line from `dotf_books.py find`). If used in part,
  or if it conflicts with the project, ask first, exactly as for wiki facts.
- **When answering the author**, cite the chapter ("Book 2, ch. 14") so they can check it, and keep quotations
  short: quote only the sentence or System line that matters, and summarize the rest.
