#!/usr/bin/env python3
"""Link lore files to the Defiance of the Fall reference library (reference/dotf-wiki/, reference/books/).

Usage:
  python3 automation/ref_links.py apply [--quiet]   # write header and fact links into lore/ files
  python3 automation/ref_links.py check             # report what apply would change (exit 1 if anything)
  python3 automation/ref_links.py match "<name>"    # which wiki page a lore name would link to

Two kinds of generated links, both rebuilt from data on every run (never edit them by hand):

1. Header link: a `> DotF reference: ...` line under the file's H1, linking the wiki page whose title, redirect or
   infobox alias exactly matches the entity's name or one of its aliases. Override in front matter:
   `dotf_wiki: [zachary-atwood]` (page slugs) or `dotf_wiki: none`.
2. Fact links: a fact whose provenance cites a reference anchor, either as a source or in the `ref:` field,
       {notes | StoryNotes.md > Zac | ref: dotf-wiki > Zachary Atwood > Class; dotf-book-1 > Chapter 3: Battle Tactics}
   gets `(see [DotF wiki: Zachary Atwood > Class](...))` appended to its text.

Facts tagged published:ep-NNN are locked canon and are never changed; check reports them instead.
Rules: .agents/reference/dotf-wiki.md > Linking lore to the reference.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import unicodedata
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import lorelib as L  # noqa: E402

HEADER_PREFIX = "> DotF reference:"
LINK_RE = re.compile(r"\s*\(see \[DotF (?:wiki|Book \d+)[^\]]*\]\([^)]*\)(?:, \[DotF (?:wiki|Book \d+)[^\]]*\]\([^)]*\))*\)")
WIKI_ANCHOR_RE = re.compile(r"^dotf-wiki\s*>\s*(.+)$")
BOOK_ANCHOR_RE = re.compile(r"^dotf-book-(\d+)\s*>\s*Chapter\s+(\d+)\b(?::\s*(.*))?$", re.I)


def norm_key(name: str) -> str:
    text = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode("ascii").lower().replace("'", "")
    return re.sub(r"[^a-z0-9]+", " ", text).strip()


def strip_the(key: str) -> str:
    return key[4:] if key.startswith("the ") else key


def md_anchor(heading: str) -> str:
    """GitHub / VS Code heading slug."""
    text = heading.strip().lower()
    text = re.sub(r"[^\w\- ]", "", text)
    return text.replace(" ", "-")


class Library:
    def __init__(self, root: Path):
        self.root = root
        wiki = root / "reference" / "dotf-wiki"
        self.pages = wiki / "pages"
        idx = json.loads((wiki / "aliases.json").read_text(encoding="utf-8")) if (wiki / "aliases.json").is_file() else {}
        self.titles = idx.get("titles", {})
        self.redirects = idx.get("redirects", {})
        self.infobox = idx.get("infobox_aliases", {})
        self.title_of = {slug: title for title, slug in self.titles.items()}
        self.exact: dict[str, list[str]] = {}
        for title, slug in self.titles.items():
            self.exact.setdefault(strip_the(norm_key(title)), []).append(slug)
        for title, slug in self.redirects.items():
            self.exact.setdefault(strip_the(norm_key(title)), []).append(slug)
        for alias, slugs in self.infobox.items():
            for slug in slugs:
                self.exact.setdefault(strip_the(norm_key(alias)), []).append(slug)
        self.chapters: dict[tuple[int, int], Path] = {}
        books = root / "reference" / "books"
        if books.is_dir():
            for path in books.glob("Book-*/chapters/ch-*.md"):
                m = re.match(r"Book-(\d+)$", path.parent.parent.name)
                c = re.match(r"ch-(\d+)", path.name)
                if m and c:
                    self.chapters[(int(m.group(1)), int(c.group(1)))] = path

    def match(self, names: list[str]) -> list[str]:
        found: list[str] = []
        for name in names:
            key = strip_the(norm_key(name))
            if len(key) < 3:
                continue
            for slug in self.exact.get(key, []):
                if slug not in found and "--" not in slug:  # subpages are linked from facts, not headers
                    found.append(slug)
        return found

    def page_path(self, slug: str) -> Path:
        return self.pages / f"{slug}.md"

    def wiki_link(self, anchor_path: str) -> tuple[str, Path, str] | None:
        """'Zachary Atwood > Class > Skills' -> (label, page path, #fragment)."""
        parts = [p.strip() for p in anchor_path.split(">") if p.strip()]
        if not parts:
            return None
        title = parts[0]
        slug = self.titles.get(title) or self.redirects.get(title)
        if not slug:
            hits = self.exact.get(strip_the(norm_key(title)), [])
            slug = hits[0] if hits else None
        if not slug or not self.page_path(slug).is_file():
            return None
        frag = f"#{md_anchor(parts[-1])}" if len(parts) > 1 else ""
        return " > ".join(parts), self.page_path(slug), frag

    def book_link(self, book: int, chapter: int) -> Path | None:
        return self.chapters.get((book, chapter))


def rel(from_file: Path, target: Path) -> str:
    return os.path.relpath(target, from_file.parent).replace(os.sep, "/").replace(" ", "%20")


def fact_anchors(prov_raw: str) -> list[str]:
    prov = L.parse_provenance(prov_raw)
    anchors = [s for s in prov.sources if s.startswith(("dotf-wiki", "dotf-book-"))]
    ref = prov.flags.get("ref")
    if isinstance(ref, str):
        anchors += [s.strip() for s in ref.split(";") if s.strip()]
    return anchors


def render_links(lib: Library, path: Path, anchors: list[str], problems: list[str], where: str) -> str:
    links = []
    for anchor in anchors:
        w = WIKI_ANCHOR_RE.match(anchor)
        b = BOOK_ANCHOR_RE.match(anchor)
        if w:
            hit = lib.wiki_link(w.group(1))
            if not hit:
                problems.append(f"{where}: no wiki page for anchor '{anchor}'")
                continue
            label, target, frag = hit
            links.append(f"[DotF wiki: {label}]({rel(path, target)}{frag})")
        elif b:
            book, chapter = int(b.group(1)), int(b.group(2))
            target = lib.book_link(book, chapter)
            if not target:
                problems.append(f"{where}: no chapter file for anchor '{anchor}'")
                continue
            title = (b.group(3) or "").strip()
            label = f"Book {book}, ch. {chapter}" + (f": {title}" if title else "")
            links.append(f"[DotF {label}]({rel(path, target)})")
        else:
            problems.append(f"{where}: unrecognised reference anchor '{anchor}'")
    return f" (see {', '.join(links)})" if links else ""


FACT_LINE_RE = re.compile(r"^(?P<head>\s*(?:[-*]|#{2,6}) \[(?P<id>" + L.FACT_ID + r")\]\s+)(?P<text>.*?)(?P<tail>\s*\{(?P<prov>[^{}]*)\}\s*)$")


def process(lib: Library, path: Path, root: Path, problems: list[str]) -> str:
    text = path.read_text(encoding="utf-8")
    data, _, body_start = L.parse_front_matter(text)
    lines = text.split("\n")
    relpath = path.relative_to(root).as_posix()

    # 1. header link
    override = data.get("dotf_wiki")
    if isinstance(override, str):
        override = [override]
    if override and [o.lower() for o in override] == ["none"]:
        slugs: list[str] = []
    elif override:
        slugs = [s for s in override if lib.page_path(s).is_file()]
        for s in override:
            if not lib.page_path(s).is_file():
                problems.append(f"{relpath}: dotf_wiki override '{s}' is not a wiki page")
    else:
        names = [L.scalar(data.get("name"))] + list(data.get("aliases") or [])
        slugs = lib.match([n for n in names if n])
    lines = [l for i, l in enumerate(lines) if not (i >= body_start and l.startswith(HEADER_PREFIX))]
    if slugs and data.get("type") not in ("timeline", "ideas", "references"):
        header = HEADER_PREFIX + " " + ", ".join(
            f"[DotF wiki: {lib.title_of.get(s, s)}]({rel(path, lib.page_path(s))})" for s in slugs)
        h1 = next((i for i in range(body_start, len(lines)) if lines[i].startswith("# ")), None)
        if h1 is not None:
            lines[h1 + 1:h1 + 1] = (["", header] if h1 + 1 < len(lines) and lines[h1 + 1].strip() == "" else ["", header, ""])
        else:
            lines[body_start:body_start] = [header, ""]
        # collapse blank runs created by removal/insert
        out: list[str] = []
        for l in lines:
            if l.strip() == "" and out and out[-1].strip() == "" and len(out) > body_start:
                continue
            out.append(l)
        lines = out

    # 2. fact links
    for i, line in enumerate(lines):
        m = FACT_LINE_RE.match(line)
        if not m:
            continue
        prov = L.parse_provenance(m.group("prov"))
        current = m.group("text")
        bare = LINK_RE.sub("", current)
        anchors = fact_anchors(m.group("prov"))
        wanted = bare + render_links(lib, path, anchors, problems, f"{relpath}:{i + 1} {m.group('id')}")
        if wanted == current:
            continue
        if prov.status.startswith("published:"):
            problems.append(f"{relpath}:{i + 1}: {m.group('id')} is published (locked); its reference links were not changed")
            continue
        lines[i] = m.group("head") + wanted + m.group("tail")
    return "\n".join(lines)


def run(root: Path, write: bool, quiet: bool) -> int:
    lib = Library(root)
    problems: list[str] = []
    changed = []
    for path in L.iter_lore_files(root):
        old = path.read_text(encoding="utf-8")
        new = process(lib, path, root, problems)
        if new != old:
            changed.append(path.relative_to(root).as_posix())
            if write:
                path.write_text(new, encoding="utf-8", newline="\n")
    for p in problems:
        print(f"WARN: {p}")
    verb = "updated" if write else "would update"
    if changed and not quiet:
        print(f"{verb}: " + ", ".join(changed))
    if not quiet or problems:
        print(f"ref links: {len(changed)} file(s) {verb}, {len(problems)} warning(s)")
    return 1 if (changed and not write) else 0


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("apply"); a.add_argument("--quiet", action="store_true")
    sub.add_parser("check")
    m = sub.add_parser("match"); m.add_argument("name")
    args = ap.parse_args()
    root = L.find_root()
    if args.cmd == "match":
        lib = Library(root)
        print(lib.match([args.name]) or "no exact wiki match")
        return 0
    return run(root, write=(args.cmd == "apply"), quiet=getattr(args, "quiet", False))


if __name__ == "__main__":
    raise SystemExit(main())
