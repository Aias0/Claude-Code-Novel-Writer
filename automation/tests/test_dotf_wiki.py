"""Tests for automation/dotf_wiki.py (wiki dump -> read-only Markdown reference)."""

from __future__ import annotations

import io
import json
import shutil
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import dotf_wiki as W  # noqa: E402

DUMP = """<mediawiki xmlns="http://www.mediawiki.org/xml/export-0.11/" version="0.11">
  <siteinfo><sitename>Defiance of the Fall Wiki</sitename>
    <base>https://defiance-of-the-fall.fandom.com/wiki/Defiance_of_the_Fall_Wiki</base></siteinfo>
  <page><title>Zachary Atwood</title><ns>0</ns><revision><text>{{Parent Tab Template|tab1=Overview|tab2=Gear}}
{{Character_DotF
|title1 = Zachary Atwood
|aliases =
* Zac
* Monk (alias used at the [[New Washington]] Auction)
|grade=Peak Hegemon
|image1=&lt;gallery&gt;
x.png|cap
&lt;/gallery&gt;}}
The protagonist, a [[Cultivation#Defiers|Defier]] who uses [&lt;nowiki/&gt;[[Chop]]].
==Appearance==
===Pre-System===
*"Standing at 5'11" '''Prologue'''
** nested point&lt;ref&gt;https://discord.example/1&lt;/ref&gt;
{| class="fandom-table"
!Grade!!Age
|-
|style="x"|F||29
|}
[[Category:Characters]][[File:Zac.png|thumb|A [[Zac]] picture]]
</text></revision></page>
  <page><title>Zachary Atwood/Gear</title><ns>0</ns><revision><text>An axe.</text></revision></page>
  <page><title>Chop</title><ns>0</ns><revision><text>''There is greatness in simplicity.''
Fused with [[Nature's Barrier]]s.</text></revision></page>
  <page><title>Cultivation</title><ns>0</ns><revision><text>How it works.</text></revision></page>
  <page><title>Zac</title><ns>0</ns><redirect title="Zachary Atwood" /><revision><text>#REDIRECT [[Zachary Atwood]]</text></revision></page>
  <page><title>Talk:Chop</title><ns>1</ns><revision><text>chatter</text></revision></page>
</mediawiki>
"""


class DotfWikiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="dotf-wiki-test-"))
        dump = cls.tmp / "dotf-20261206-current.xml"
        dump.write_text(DUMP, encoding="utf-8")
        cls.out = cls.tmp / "out"
        cls.meta = W.build(dump, cls.out)
        cls.zac = (cls.out / "pages" / "zachary-atwood.md").read_text(encoding="utf-8")

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def test_only_articles_are_built(self):
        names = sorted(p.name for p in (self.out / "pages").glob("*.md"))
        self.assertEqual(names, ["chop.md", "cultivation.md", "zachary-atwood--gear.md", "zachary-atwood.md"])
        self.assertEqual(self.meta["dump_date"], "2026-12-06")

    def test_front_matter_banner_and_subpages(self):
        self.assertIn('title: "Zachary Atwood"', self.zac)
        self.assertIn('categories: ["Characters"]', self.zac)
        self.assertIn('"Zac"', self.zac)  # redirect and infobox alias
        self.assertIn("> DotF wiki reference", self.zac)
        self.assertIn("Subpages: [Gear](zachary-atwood--gear.md)", self.zac)

    def test_infobox(self):
        self.assertIn("## Infobox", self.zac)
        self.assertIn("- **Grade:** Peak Hegemon", self.zac)
        self.assertIn("Monk (alias used at the New Washington Auction)", self.zac)  # unknown page: plain text
        self.assertNotIn("Title1", self.zac)
        self.assertNotIn("gallery", self.zac.lower())
        self.assertNotIn("Image1", self.zac)

    def test_inline_and_blocks(self):
        self.assertIn("[Defier](cultivation.md)", self.zac)
        self.assertIn("[[Chop](chop.md)]", self.zac)
        self.assertIn("## Appearance", self.zac)
        self.assertIn("### Pre-System", self.zac)
        self.assertIn("- \"Standing at 5'11\" **Prologue**", self.zac)
        self.assertIn("  - nested point [ref: https://discord.example/1]", self.zac)
        self.assertIn("| Grade | Age |", self.zac)
        self.assertIn("| F | 29 |", self.zac)
        self.assertNotIn("[[", self.zac.replace("[[Chop]", ""))
        self.assertNotIn("Zac.png", self.zac)
        chop = (self.out / "pages" / "chop.md").read_text(encoding="utf-8")
        self.assertIn("*There is greatness in simplicity.*", chop)
        self.assertIn("Nature's Barriers", chop)  # link trail, target missing -> plain text

    def test_lookup(self):
        self.assertEqual(W.lookup(self.out, "Zac")[0][0], "zachary-atwood")
        self.assertEqual(W.lookup(self.out, "zachary atwood")[0][0], "zachary-atwood")
        self.assertEqual(W.lookup(self.out, "Monk")[0][0], "zachary-atwood")
        self.assertEqual(W.lookup(self.out, "Chopp")[0][0], "chop")

    def test_find_gives_anchor(self):
        mode, hits = W.find(self.out, "standing at", 10)
        self.assertEqual(mode, "phrase")
        self.assertIn("anchor: dotf-wiki > Zachary Atwood > Appearance > Pre-System", hits[0])
        mode, hits = W.find(self.out, "simplicity greatness", 10)
        self.assertEqual(mode, "all words")
        self.assertEqual(len(hits), 1)

    def test_rebuild_replaces_pages(self):
        stale = self.out / "pages" / "stale.md"
        stale.write_text("old", encoding="utf-8")
        W.build(self.tmp / "dotf-20261206-current.xml", self.out)
        self.assertFalse(stale.exists())
        aliases = json.loads((self.out / "aliases.json").read_text(encoding="utf-8"))
        self.assertEqual(aliases["redirects"]["Zac"], "zachary-atwood")

    def test_cli_lookup_missing_library(self):
        buf = io.StringIO()
        with redirect_stdout(buf), self.assertRaises(SystemExit):
            W.lookup(self.tmp / "nowhere", "Zac")


if __name__ == "__main__":
    unittest.main()
