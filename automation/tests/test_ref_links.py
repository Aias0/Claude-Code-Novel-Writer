"""Tests for automation/ref_links.py (lore -> DotF wiki/book links)."""

from __future__ import annotations

import json
import shutil
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
import ref_links as R  # noqa: E402
from test_lore_tool import make_workspace  # noqa: E402


def add_character(root: Path, slug: str, name: str, aliases: str, fact: str = "A fact. {notes | n.md > X}") -> Path:
    path = root / "lore" / "characters" / f"{slug}.md"
    path.write_text(f"---\nid: character.{slug}\ntype: character\nname: {name}\naliases: {aliases}\n---\n"
                    f"# {name}\n\n- [{slug}#001] {fact}\n", encoding="utf-8")
    return path


class RefLinksTests(unittest.TestCase):
    def setUp(self):
        self.root = make_workspace()
        wiki = self.root / "reference" / "dotf-wiki"
        (wiki / "pages").mkdir(parents=True)
        (wiki / "pages" / "zachary-atwood.md").write_text("# Zachary Atwood\n\n## Class\n\ntext\n", encoding="utf-8")
        (wiki / "aliases.json").write_text(json.dumps({
            "titles": {"Zachary Atwood": "zachary-atwood"},
            "redirects": {"Zac Atwood": "zachary-atwood"},
            "infobox_aliases": {"Zac": ["zachary-atwood"]},
        }), encoding="utf-8")
        chapters = self.root / "reference" / "books" / "Book-1" / "chapters"
        chapters.mkdir(parents=True)
        (chapters / "ch-024-class.md").write_text("# Chapter 24: Class\n", encoding="utf-8")

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)

    def apply(self) -> str:
        R.run(self.root, write=True, quiet=True)
        return (self.root / "lore" / "characters" / "zac-atwood.md").read_text(encoding="utf-8")

    def test_header_link_and_fact_link_and_idempotent(self):
        add_character(self.root, "zac-atwood", "Zac Atwood", "[Zac]",
                      fact="He is a faction leader. {notes | n.md > Zac | ref: dotf-wiki > Zachary Atwood > Class; dotf-book-1 > Chapter 24: Class}")
        text = self.apply()
        self.assertIn("> DotF reference: [DotF wiki: Zachary Atwood](../../reference/dotf-wiki/pages/zachary-atwood.md)", text)
        self.assertIn("(see [DotF wiki: Zachary Atwood > Class](../../reference/dotf-wiki/pages/zachary-atwood.md#class), "
                      "[DotF Book 1, ch. 24: Class](../../reference/books/Book-1/chapters/ch-024-class.md))", text)
        self.assertEqual(text, self.apply())
        self.assertEqual(text.count("> DotF reference:"), 1)

    def test_published_fact_is_never_changed(self):
        fact = "He is a faction leader. {published:ep-001 | ep-001 | ref: dotf-wiki > Zachary Atwood > Class}"
        add_character(self.root, "zac-atwood", "Zac Atwood", "[Zac]", fact=fact)
        self.assertNotIn("(see [DotF", self.apply())

    def test_override_none_and_no_fuzzy_match(self):
        add_character(self.root, "zac-atwood", "Zachary Atwoodson", "[]")
        self.assertNotIn("DotF reference", self.apply())
        path = self.root / "lore" / "characters" / "zac-atwood.md"
        path.write_text(path.read_text(encoding="utf-8").replace("aliases: []", "aliases: [Zac]\ndotf_wiki: none"), encoding="utf-8")
        self.assertNotIn("DotF reference", self.apply())


if __name__ == "__main__":
    unittest.main()
