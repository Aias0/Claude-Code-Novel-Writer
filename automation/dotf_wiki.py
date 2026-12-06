#!/usr/bin/env python3
"""Defiance of the Fall wiki reference: a read-only Markdown library built from a MediaWiki XML dump.

  python3 automation/dotf_wiki.py build <dump-current.xml> [--out reference/dotf-wiki]
  python3 automation/dotf_wiki.py lookup "<name>" [--full]
  python3 automation/dotf_wiki.py find "<phrase>" [--limit N]
  python3 automation/dotf_wiki.py info

The wiki ranks BELOW the author's notes and the project's story. The rules for using it (static facts versus
events, promotion into lore/) are in .agents/reference/dotf-wiki.md. The generated files are read-only: the
canon guard denies edits under reference/; rebuild them with `build` instead.

Only main-namespace articles are converted. Redirects become aliases. Talk, user, file, template and
message-wall pages are skipped. The converter is a pragmatic wikitext-to-Markdown pass (templates become
"Infobox" lists, links become relative Markdown links, tables become Markdown tables or row blocks).
"""

from __future__ import annotations

import argparse
import difflib
import html
import json
import re
import sys
import unicodedata
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote

sys.path.insert(0, str(Path(__file__).resolve().parent))
import lorelib as L  # noqa: E402

DEFAULT_OUT = "reference/dotf-wiki"
RULES_DOC = ".agents/reference/dotf-wiki.md"
BANNER = (
    "> DotF wiki reference (fan-maintained). Ranks below the author's notes and the project's story. "
    "Static facts may be used; events and character states apply only once the project's story reaches them. "
    f"Rules: {RULES_DOC}"
)
INFOBOX_NOTE = "*Infobox values show the latest state the wiki records, often far ahead of the project's story.*"
SKIP_PARAM_KEYS = {"image", "image1", "image2", "image3", "imagecaption", "caption", "caption1", "disablechapteroverview"}
ALIAS_PARAM_KEYS = {"aliases", "alias", "other names", "nicknames"}
NOWIKI_MARK = "\x02"  # keeps bracket runs apart where <nowiki/> separated them; removed at the end
BLOCK_MARK = "\x03"  # wraps the index of a finished Markdown block (infobox) so later passes leave it alone
# Wiki list prefixes are swapped for these before the inline pass, so a line that *starts* with emphasis
# (''text'' -> *text*) is not mistaken for a list item afterwards.
LIST_MARKS = {"*": "\x05", "#": "\x06", ":": "\x07", ";": "\x08"}
LIST_UNMARK = {v: k for k, v in LIST_MARKS.items()}
LIST_PREFIX_RE = re.compile("^([\x05\x06\x07\x08]+)\\s*(.*)$")


def mark_lists(text: str) -> str:
    return re.sub(r"(?m)^[ \t]*([*#:;]+)", lambda m: "".join(LIST_MARKS[c] for c in m.group(1)), text)

# ----------------------------------------------------------------------------------------------- helpers


def slugify(title: str) -> str:
    text = unicodedata.normalize("NFKD", title).encode("ascii", "ignore").decode("ascii").replace("'", "")
    parts = [re.sub(r"[^a-z0-9]+", "-", seg.lower()).strip("-") for seg in text.split("/")]
    return "--".join(p for p in parts if p) or "page"


def norm_key(name: str) -> str:
    text = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode("ascii").lower().replace("'", "")
    return re.sub(r"[^a-z0-9]+", " ", text).strip()


def find_close(text: str, start: int, open_: str, close: str) -> int:
    """Index just past the delimiter closing the one opened at `start`, or -1 if unbalanced."""
    depth, k, n = 0, start, len(text)
    while k < n:
        if text.startswith(open_, k):
            depth += 1
            k += len(open_)
        elif text.startswith(close, k):
            depth -= 1
            k += len(close)
            if depth == 0:
                return k
        else:
            k += 1
    return -1


def replace_balanced(text: str, open_: str, close: str, fn) -> str:
    out: list[str] = []
    i = 0
    while True:
        j = text.find(open_, i)
        if j < 0:
            out.append(text[i:])
            break
        k = find_close(text, j, open_, close)
        if k < 0:
            out.append(text[i:])
            break
        out.append(text[i:j])
        out.append(fn(text[j + len(open_):k - len(close)]))
        i = k
    return "".join(out)


def split_top(text: str, sep: str = "|") -> list[str]:
    """Split on `sep` outside [[...]] and {{...}}."""
    parts, buf, depth_l, depth_t, i = [], [], 0, 0, 0
    while i < len(text):
        two = text[i:i + 2]
        if two == "[[":
            depth_l += 1
            buf.append(two)
            i += 2
            continue
        if two == "]]" and depth_l:
            depth_l -= 1
            buf.append(two)
            i += 2
            continue
        if two == "{{":
            depth_t += 1
            buf.append(two)
            i += 2
            continue
        if two == "}}" and depth_t:
            depth_t -= 1
            buf.append(two)
            i += 2
            continue
        if text[i] == sep and not depth_l and not depth_t:
            parts.append("".join(buf))
            buf = []
        else:
            buf.append(text[i])
        i += 1
    parts.append("".join(buf))
    return parts


MD_LINK_RE = re.compile(r"\[((?:\\.|[^\]\\])*)\]\([^)\s]*\)")


def plain(text: str) -> str:
    """Markdown line -> plain text (links to labels, emphasis removed) for searching and anchors."""
    text = MD_LINK_RE.sub(r"\1", text)
    text = text.replace("\\[", "[").replace("\\]", "]")
    text = re.sub(r"\*{1,3}|~~", "", text)
    return text.strip()


# ----------------------------------------------------------------------------------------------- dump


class Page:
    def __init__(self, title: str, text: str, redirect: str | None):
        self.title = title
        self.text = text
        self.redirect = redirect
        self.slug = ""
        self.categories: list[str] = []
        self.aliases: list[str] = []        # redirect titles that point here
        self.infobox_aliases: list[str] = []
        self.headings: list[str] = []


def load_dump(path: Path) -> tuple[dict, list[Page]]:
    root = ET.parse(path).getroot()
    ns = root.tag.split("}")[0] + "}" if root.tag.startswith("{") else ""
    site: dict = {}
    info = root.find(ns + "siteinfo")
    if info is not None:
        site["sitename"] = (info.findtext(ns + "sitename") or "").strip()
        site["base"] = (info.findtext(ns + "base") or "").strip()
    pages: list[Page] = []
    for el in root.iter(ns + "page"):
        if (el.findtext(ns + "ns") or "").strip() != "0":
            continue
        title = (el.findtext(ns + "title") or "").strip()
        text = el.findtext(f"{ns}revision/{ns}text") or ""
        red = el.find(ns + "redirect")
        target = red.get("title") if red is not None else None
        if target is None:
            m = re.match(r"\s*#REDIRECT\s*\[\[([^\]|#]+)", text, re.I)
            target = m.group(1).strip() if m else None
        if title:
            pages.append(Page(title, text, target))
    return site, pages


# ----------------------------------------------------------------------------------------------- converter


class Converter:
    def __init__(self, resolver):
        self.resolve = resolver  # title -> slug or None

    # -- entry
    def convert(self, page: Page) -> str:
        self.page = page
        self.categories: list[str] = []
        self.infobox_aliases: list[str] = []
        self.held: list[str] = []
        text = page.text.replace("\r\n", "\n")
        text = self.preprocess(text)
        text = replace_balanced(text, "{{", "}}", self.template)
        text = self.inline(mark_lists(text), in_value=False)
        text = self.blocks(text)
        for _ in range(5):  # held blocks can contain markers of nested templates
            if BLOCK_MARK not in text:
                break
            text = re.sub(BLOCK_MARK + r"(\d+)" + BLOCK_MARK, lambda m: self.held[int(m.group(1))], text)
        text = self.finish(text)
        page.categories = list(dict.fromkeys(self.categories))
        page.infobox_aliases = list(dict.fromkeys(self.infobox_aliases))
        return text

    # -- stage 1: comments, nowiki, galleries, refs, blockquotes, magic words
    def preprocess(self, text: str) -> str:
        text = re.sub(r"<!--.*?-->", "", text, flags=re.S)
        text = re.sub(r"<nowiki\s*/>", NOWIKI_MARK, text, flags=re.I)
        text = re.sub(r"<nowiki>(.*?)</nowiki>", lambda m: NOWIKI_MARK + m.group(1) + NOWIKI_MARK, text, flags=re.I | re.S)
        text = re.sub(r"<gallery[^>]*>.*?</gallery>", "", text, flags=re.I | re.S)
        text = re.sub(r"<references\s*/>|<references[^>]*>.*?</references>", "", text, flags=re.I | re.S)
        text = re.sub(r"<ref[^>/]*/>", "", text, flags=re.I)
        text = re.sub(r"<ref[^>]*>(.*?)</ref>", lambda m: f" [ref: {m.group(1).strip()}]", text, flags=re.I | re.S)
        text = re.sub(
            r"<blockquote[^>]*>(.*?)</blockquote>",
            lambda m: "\n" + "\n".join("> " + l.strip() for l in m.group(1).strip().splitlines() if l.strip()) + "\n",
            text, flags=re.I | re.S,
        )
        text = re.sub(r"__[A-Z]+__", "", text)
        return text

    # -- stage 2: templates
    def template(self, inner: str) -> str:
        parts = split_top(inner, "|")
        name = parts[0].strip()
        key = re.sub(r"[\s_]+", " ", name).lower()
        if key.startswith(("displaytitle:", "defaultsort:", "#", "w:")) or key in ("parent tab template", "!"):
            return ""
        if key == "sitename":
            return "Defiance of the Fall Wiki"
        named: list[tuple[str, str]] = []
        positional: list[str] = []
        for part in parts[1:]:
            m = re.match(r"^\s*([^=\[\]{}\n]+?)\s*=(.*)$", part, re.S)
            if m:
                named.append((m.group(1).strip(), m.group(2)))
            elif part.strip():
                positional.append(part)
        if not named and not positional:
            return ""
        if not named:
            return " - ".join(self.value(p) for p in positional)
        rows = []
        for k, v in named:
            kl = k.lower().replace("_", " ")
            if kl.replace(" ", "") in SKIP_PARAM_KEYS:
                continue
            val = self.value(v)
            if not val:
                continue
            if kl in ("title1", "title") and plain(val) == self.page.title:
                continue
            if kl in ALIAS_PARAM_KEYS:
                for a in val.split("; "):
                    a = re.sub(r"\s*\(.*?\)\s*$", "", plain(a)).strip()
                    if a and len(a) <= 60:
                        self.infobox_aliases.append(a)
            label = k.replace("_", " ").strip()
            label = label[:1].upper() + label[1:]
            rows.append(f"- **{label}:** {val}")
        if not rows:
            return ""
        if key in ("ladder rank",):
            return " (Ladder rank: " + "; ".join(r[4:].replace(":**", ":", 1) for r in rows) + ")"
        heading = "Chapter info" if key == "chapterinfo" else "Infobox"
        note = "" if key == "chapterinfo" else INFOBOX_NOTE + "\n\n"
        self.held.append(f"## {heading}\n\n{note}" + "\n".join(rows))
        return f"\n\n{BLOCK_MARK}{len(self.held) - 1}{BLOCK_MARK}\n\n"

    def value(self, raw: str) -> str:
        text = replace_balanced(raw, "{{", "}}", self.template)
        text = self.inline(mark_lists(text), in_value=True)
        items = []
        for line in text.split("\n"):
            line = re.sub("^[\x05\x06\x07\x08]+\\s*", "", line.strip())
            if line:
                items.append(line)
        return "; ".join(items)

    # -- stage 3: links, external links, formatting, html
    def link(self, inner: str) -> str:
        if "[[" in inner:  # captions with nested links, e.g. [[File:x.png|thumb|see [[A]]]]
            head = inner.split("|", 1)[0].strip().lower()
            if head.startswith(("file:", "image:", "media:")):
                return ""
            inner = replace_balanced(inner, "[[", "]]", self.link)
        target, _, label = inner.partition("|")
        target = target.strip().replace("_", " ")
        colon_lead = target.startswith(":")
        if colon_lead:
            target = target[1:].strip()
        low = target.lower()
        if low.startswith(("file:", "image:", "media:")):
            return ""
        if low.startswith("category:"):
            if colon_lead:
                return label.strip() or target.split(":", 1)[1].strip()
            self.categories.append(target.split(":", 1)[1].strip())
            return ""
        if re.match(r"^(w|wikipedia|wp|wikia|fandom|c|community):", low):
            return label.strip() or target.split(":", 1)[1].strip()
        page_part, _, anchor = target.partition("#")
        shown = label.strip() or (f"{page_part} § {anchor}" if page_part and anchor else (page_part or anchor))
        shown = shown.replace("[", "\\[").replace("]", "\\]")
        slug = self.resolve(page_part) if page_part else None
        if slug and slug != self.page.slug:
            return f"[{shown}]({slug}.md)"
        return shown

    def inline(self, text: str, in_value: bool) -> str:
        # link trails: [[Dao]]s -> [[Dao|Daos]]
        text = re.sub(r"\[\[([^\[\]|]+)\|([^\[\]]*)\]\]([a-z]+)", r"[[\1|\2\3]]", text)
        text = re.sub(r"\[\[([^\[\]|]+)\]\]([a-z]+)", r"[[\1|\1\2]]", text)
        text = replace_balanced(text, "[[", "]]", self.link)
        text = re.sub(r"\[(https?://[^\s\]]+)\s+([^\]\n]+)\]", lambda m: f"[{m.group(2).strip()}]({m.group(1)})", text)
        text = re.sub(r"\[(https?://[^\s\]]+)\]", r"\1", text)
        text = re.sub(r"<br\s*/?>", "; " if in_value else "\n", text, flags=re.I)
        text = re.sub(r"<(strong|b)>(.*?)</\1>", r"'''\2'''", text, flags=re.I | re.S)
        text = re.sub(r"<(em|i)>(.*?)</\1>", r"''\2''", text, flags=re.I | re.S)
        text = re.sub(r"<s>(.*?)</s>", r"~~\1~~", text, flags=re.I | re.S)
        text = re.sub(r"</?[A-Za-z][A-Za-z0-9]*(\s[^<>]*)?/?>", "", text)
        lines = []
        for line in text.split("\n"):
            line = re.sub(r"'''(\[|\])'''", r"\1", line)
            line = re.sub(r"'''''(.+?)'''''", r"***\1***", line)
            line = re.sub(r"'''(.+?)'''", r"**\1**", line)
            line = re.sub(r"''(.+?)''", r"*\1*", line)
            line = line.replace("'''", "")
            lines.append(line)
        return "\n".join(lines)

    # -- stage 4: tables, headings, lists
    def blocks(self, text: str) -> str:
        lines = text.split("\n")
        out: list[str] = []
        i = 0
        while i < len(lines):
            if lines[i].lstrip().startswith("{|"):
                depth, j, block = 0, i, []
                while j < len(lines):
                    s = lines[j].lstrip()
                    if s.startswith("{|"):
                        depth += 1
                    elif s.startswith("|}"):
                        depth -= 1
                    block.append(lines[j])
                    j += 1
                    if depth == 0:
                        break
                out.extend(self.table(block))
                i = j
                continue
            out.append(self.block_line(lines[i]))
            i += 1
        return "\n".join(out)

    def block_line(self, line: str) -> str:
        m = re.match(r"^\s*(={1,6})\s*(.+?)\s*\1\s*$", line)
        if m:
            level = max(2, len(m.group(1)))
            title = plain(m.group(2)).replace(NOWIKI_MARK, "").strip()
            return f"\n{'#' * level} {title}\n" if title else ""
        m = LIST_PREFIX_RE.match(line)
        if m:
            prefix, body = "".join(LIST_UNMARK[c] for c in m.group(1)), m.group(2)
            depth = len(prefix)
            indent = "  " * (depth - 1)
            last = prefix[-1]
            if last == "*":
                return f"{indent}- {body}"
            if last == "#":
                return f"{indent}1. {body}"
            if last == ";":
                term, sep, rest = body.partition(":")
                return f"{indent}**{term.strip()}**" + (f": {rest.strip()}" if sep and rest.strip() else "")
            return f"{indent}{body}"  # ':' indentation
        return line

    def table(self, block: list[str]) -> list[str]:
        rows: list[list[list]] = []
        cur: list[list] | None = None
        caption = ""
        for line in block[1:-1]:
            s = line.strip()
            if s.startswith("|+"):
                caption = s[2:].strip()
                continue
            if s.startswith("|-"):
                cur = None
                continue
            if s.startswith("!") or (s.startswith("|") and not s.startswith("|}")):
                if cur is None:
                    cur = []
                    rows.append(cur)
                header = s.startswith("!")
                body = s[1:]
                cells = re.split(r"!!|\|\|", body) if header else body.split("||")
                for cell in cells:
                    cur.append([header, [self.strip_cell_attr(cell)]])
            elif cur:
                cur[-1][1].append(line)
            elif s:
                if cur is None:
                    cur = []
                    rows.append(cur)
                cur.append([False, [line]])
        rendered = [[(h, self.blocks("\n".join(c)).strip()) for h, c in row] for row in rows if row]
        out: list[str] = [""]
        if caption:
            out.append(f"**{plain(caption)}**")
            out.append("")
        widths = {len(r) for r in rendered}
        simple = rendered and len(widths) == 1 and all(
            "\n" not in c and not c.startswith(("#", "- ", "1. ")) for r in rendered for _, c in r
        )
        if simple:
            width = widths.pop()
            for n, row in enumerate(rendered):
                out.append("| " + " | ".join(c.replace("|", "\\|") for _, c in row) + " |")
                if n == 0:
                    out.append("|" + " --- |" * width)
        else:
            for row in rendered:
                for header, content in row:
                    if not content:
                        continue
                    if header and not content.startswith("#") and "\n" not in content:
                        out.append(f"**{content}**")
                    else:
                        out.append(content)
                out.append("")
        out.append("")
        return out

    @staticmethod
    def strip_cell_attr(cell: str) -> str:
        m = re.match(r"""^\s*(?:[\w-]+\s*=\s*(?:"[^"]*"|'[^']*'|[^\s|]+)\s*)+\|(?!\|)(.*)$""", cell, re.S)
        return m.group(1) if m else cell

    # -- stage 5: cleanup
    @staticmethod
    def finish(text: str) -> str:
        text = text.replace(NOWIKI_MARK, "")
        text = text.translate(str.maketrans(LIST_UNMARK))
        text = html.unescape(text).replace("\xa0", " ")
        text = "\n".join(l.rstrip() for l in text.split("\n"))
        text = re.sub(r"\n{3,}", "\n\n", text)
        return text.strip() + "\n"


# ----------------------------------------------------------------------------------------------- build


def build(dump: Path, out: Path) -> dict:
    site, pages = load_dump(dump)
    articles = [p for p in pages if not p.redirect and p.text.strip()]
    redirects = [p for p in pages if p.redirect]

    used: set[str] = set()
    for p in sorted(articles, key=lambda p: p.title):
        slug = slugify(p.title)
        base, n = slug, 2
        while slug in used:
            slug, n = f"{base}-{n}", n + 1
        used.add(slug)
        p.slug = slug
    by_title = {p.title: p for p in articles}
    by_lower = {p.title.lower(): p for p in articles}
    red_map = {p.title: p.redirect for p in redirects}

    def resolve_page(title: str) -> Page | None:
        t = title.strip().replace("_", " ")
        for _ in range(5):
            if not t:
                return None
            t = t[:1].upper() + t[1:]
            if t in by_title:
                return by_title[t]
            if t in red_map:
                t = red_map[t].split("#")[0].strip()
                continue
            return by_lower.get(t.lower())
        return None

    def resolver(title: str) -> str | None:
        page = resolve_page(title)
        return page.slug if page else None

    for r in redirects:
        target = resolve_page(r.redirect or "")
        if target and r.title != target.title and "/" not in r.title:
            target.aliases.append(r.title)

    conv = Converter(resolver)
    bodies = {p.slug: conv.convert(p) for p in articles}

    base_url = re.sub(r"/wiki/.*$", "/wiki/", site.get("base", "")) or "https://defiance-of-the-fall.fandom.com/wiki/"
    m = re.search(r"-(\d{4})(\d{2})(\d{2})-", dump.name)
    dump_date = f"{m.group(1)}-{m.group(2)}-{m.group(3)}" if m else ""

    pages_dir = out / "pages"
    pages_dir.mkdir(parents=True, exist_ok=True)
    for old in pages_dir.glob("*.md"):
        old.unlink()

    for p in articles:
        body = bodies[p.slug]
        p.headings = [plain(l.lstrip("#").strip()) for l in body.split("\n") if re.match(r"^#{2,6} ", l)]
        parent = p.title.rsplit("/", 1)[0] if "/" in p.title else None
        subs = sorted((q for q in articles if q.title.startswith(p.title + "/")), key=lambda q: q.title)
        nav = []
        if parent and resolver(parent):
            nav.append(f"Parent page: [{parent}]({resolver(parent)}.md)")
        if subs:
            nav.append("Subpages: " + ", ".join(f"[{q.title.split('/', 1)[1]}]({q.slug}.md)" for q in subs))
        front = [
            "---",
            f"title: {json.dumps(p.title, ensure_ascii=False)}",
            f"wiki_url: {base_url}{quote(p.title.replace(' ', '_'), safe='/()_,-.:')}",
            f"categories: {json.dumps(p.categories, ensure_ascii=False)}",
            f"also_known_as: {json.dumps(p.aliases + [a for a in p.infobox_aliases if a not in p.aliases], ensure_ascii=False)}",
            f"dump: {dump_date}",
            "tier: dotf-wiki reference (below the author's notes)",
            "---",
            f"# {p.title}",
            "",
            BANNER,
            "",
        ]
        if nav:
            front += nav + [""]
        (pages_dir / f"{p.slug}.md").write_text("\n".join(front) + "\n" + body, encoding="utf-8")

    index = {
        "titles": {p.title: p.slug for p in articles},
        "redirects": {r.title: resolver(r.redirect or "") for r in redirects if resolver(r.redirect or "")},
        "infobox_aliases": {},
    }
    for p in articles:
        for a in p.infobox_aliases:
            index["infobox_aliases"].setdefault(a, [])
            if p.slug not in index["infobox_aliases"][a]:
                index["infobox_aliases"][a].append(p.slug)
    (out / "aliases.json").write_text(json.dumps(index, ensure_ascii=False, indent=1, sort_keys=True), encoding="utf-8")

    lines = [
        "# Defiance of the Fall wiki: index",
        "",
        BANNER,
        "",
        f"Generated by `automation/dotf_wiki.py build` from the {dump_date} dump. Do not edit. "
        f"{len(articles)} articles; search them with `python3 automation/dotf_wiki.py lookup \"<name>\"` "
        "or `find \"<phrase>\"`, or grep this index for a title or category.",
        "",
        "Format: `- [Title](pages/<slug>.md): categories · aka aliases`",
        "",
    ]
    for p in sorted(articles, key=lambda p: p.title.lower()):
        entry = f"- [{p.title}](pages/{p.slug}.md)"
        if p.categories:
            entry += ": " + ", ".join(p.categories)
        if p.aliases:
            entry += " · aka " + ", ".join(p.aliases)
        lines.append(entry)
    (out / "INDEX.md").write_text("\n".join(lines) + "\n", encoding="utf-8")

    (out / "README.md").write_text(
        "# reference/dotf-wiki (generated, read-only)\n\n"
        f"{BANNER}\n\n"
        "A Markdown conversion of the Defiance of the Fall fandom wiki. Every file here is generated by\n"
        "`python3 automation/dotf_wiki.py build <dump.xml>` and is overwritten on rebuild; the canon guard denies\n"
        "edits. Start from `INDEX.md`, or use `dotf_wiki.py lookup` / `find`.\n",
        encoding="utf-8",
    )
    meta = {
        "sitename": site.get("sitename", ""),
        "dump_file": str(dump.resolve()),
        "dump_date": dump_date,
        "built_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%MZ"),
        "articles": len(articles),
        "redirects": len(redirects),
        "skipped_non_article_pages": "only namespace 0 is read",
    }
    (out / "meta.json").write_text(json.dumps(meta, indent=1), encoding="utf-8")
    return meta


# ----------------------------------------------------------------------------------------------- query


def load_index(out: Path) -> dict:
    path = out / "aliases.json"
    if not path.is_file():
        raise SystemExit(f"No wiki reference at {out}. Build it: python3 automation/dotf_wiki.py build <dump.xml>")
    return json.loads(path.read_text(encoding="utf-8"))


def lookup(out: Path, name: str) -> list[tuple[str, str]]:
    """Return [(slug, how matched)] best first."""
    index = load_index(out)
    key = norm_key(name)
    found: list[tuple[str, str]] = []

    def add(slug: str, how: str):
        if slug and slug not in [s for s, _ in found]:
            found.append((slug, how))

    for title, slug in index["titles"].items():
        if norm_key(title) == key or slug == name.strip().lower():
            add(slug, "title")
    for title, slug in index["redirects"].items():
        if norm_key(title) == key:
            add(slug, f"redirect '{title}'")
    for alias, slugs in index["infobox_aliases"].items():
        if norm_key(alias) == key:
            for slug in slugs:
                add(slug, f"infobox alias '{alias}'")
    if found:
        return found
    for title, slug in sorted(index["titles"].items()):
        if key and key in norm_key(title):
            add(slug, f"title contains '{name}'")
    if found:
        return found[:15]
    names = {norm_key(t): s for t, s in index["titles"].items()}
    names.update({norm_key(t): s for t, s in index["redirects"].items()})
    for close in difflib.get_close_matches(key, list(names), n=8, cutoff=0.6):
        add(names[close], f"similar to '{close}'")
    return found


def summary(out: Path, slug: str) -> str:
    path = out / "pages" / f"{slug}.md"
    text = path.read_text(encoding="utf-8")
    meta = dict(re.findall(r"^(title|categories|also_known_as): (.*)$", text, re.M))
    heads = [l for l in text.split("\n") if re.match(r"^#{2,4} ", l)]
    return (
        f"{show(path)}\n  title: {meta.get('title', '')}\n  categories: {meta.get('categories', '')}\n"
        f"  aka: {meta.get('also_known_as', '')}\n  size: {len(text)} chars\n  sections: "
        + (" | ".join(h.lstrip("# ").strip() for h in heads) or "(none)")
    )


def find(out: Path, phrase: str, limit: int) -> tuple[str, list[str]]:
    load_index(out)
    words = [w for w in re.findall(r"\w+", phrase.lower()) if w]
    needle = phrase.lower().strip()
    exact: list[str] = []
    loose: list[str] = []
    for path in sorted((out / "pages").glob("*.md")):
        lines = path.read_text(encoding="utf-8").split("\n")
        title = ""
        stack: list[tuple[int, str]] = []
        in_front = False
        for n, line in enumerate(lines, 1):
            if n == 1 and line == "---":
                in_front = True
                continue
            if in_front:
                if line == "---":
                    in_front = False
                continue
            m = re.match(r"^(#{1,6}) (.*)$", line)
            if m:
                level = len(m.group(1))
                if level == 1:
                    title = plain(m.group(2))
                    stack = []
                else:
                    stack = [(lv, t) for lv, t in stack if lv < level] + [(level, plain(m.group(2)))]
                continue
            if line.startswith("> DotF wiki reference"):
                continue
            text = plain(line)
            low = text.lower()
            anchor = " > ".join(["dotf-wiki", title] + [t for _, t in stack])
            if needle and needle in low:
                pos = low.find(needle)
                exact.append(fmt_hit(path, n, anchor, text, pos))
            elif words and all(w in low for w in words):
                loose.append(fmt_hit(path, n, anchor, text, low.find(words[0])))
    if exact:
        return "phrase", exact[:limit] + ([f"... {len(exact) - limit} more (use --limit)"] if len(exact) > limit else [])
    return "all words", loose[:limit] + ([f"... {len(loose) - limit} more (use --limit)"] if len(loose) > limit else [])


def fmt_hit(path: Path, n: int, anchor: str, text: str, pos: int) -> str:
    start = max(0, pos - 90)
    snippet = ("..." if start else "") + text[start:start + 240] + ("..." if len(text) > start + 240 else "")
    return f"{show(path)}:{n}\n  anchor: {anchor}\n  {snippet}"


ROOT: Path | None = None


def show(path: Path) -> str:
    """Project-relative path when possible (what agents pass to Read/Grep)."""
    if ROOT is not None:
        try:
            return path.resolve().relative_to(ROOT.resolve()).as_posix()
        except ValueError:
            pass
    return path.as_posix()


# ----------------------------------------------------------------------------------------------- cli


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", default=None, help=f"library directory (default: <project>/{DEFAULT_OUT})")
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build", help="convert a MediaWiki XML dump (pages-current) into the Markdown library")
    b.add_argument("dump")
    lk = sub.add_parser("lookup", help="resolve a name (title, redirect, infobox alias) to its wiki page")
    lk.add_argument("name")
    lk.add_argument("--full", action="store_true", help="print the whole page instead of a summary")
    fd = sub.add_parser("find", help="search page text; prints file:line, a provenance anchor and a snippet")
    fd.add_argument("phrase")
    fd.add_argument("--limit", type=int, default=25)
    sub.add_parser("info", help="show what dump the library was built from")
    args = ap.parse_args(argv)

    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    global ROOT
    root = ROOT = L.find_root(Path.cwd())
    out =Path(args.out) if args.out else root / DEFAULT_OUT

    if args.cmd == "build":
        meta = build(Path(args.dump), out)
        print(f"Built {meta['articles']} articles ({meta['redirects']} redirects as aliases) into {out}")
        return 0
    if args.cmd == "info":
        path = out / "meta.json"
        print(path.read_text(encoding="utf-8") if path.is_file() else f"No wiki reference at {out}.")
        return 0 if path.is_file() else 1
    if args.cmd == "lookup":
        hits = lookup(out, args.name)
        if not hits:
            print(f"No wiki page matches '{args.name}'. Try: dotf_wiki.py find \"{args.name}\"")
            return 1
        if args.full and len(hits) == 1:
            print((out / "pages" / f"{hits[0][0]}.md").read_text(encoding="utf-8"))
            return 0
        for slug, how in hits:
            print(f"[{how}] " + summary(out, slug))
        return 0
    if args.cmd == "find":
        mode, hits = find(out, args.phrase, args.limit)
        if not hits:
            print(f"No matches for '{args.phrase}'.")
            return 1
        print(f"({mode} match) {RULES_DOC} applies: wiki facts rank below the author's notes.\n")
        print("\n".join(hits))
        return 0
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
