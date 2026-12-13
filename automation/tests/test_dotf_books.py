"""Tests for automation/dotf_books.py: chapter labels, book-number detection, and `add` (EPUB -> Book-N folder)."""

from __future__ import annotations

import io
import os
import sys
import tempfile
import unittest
import zipfile
from contextlib import redirect_stdout
from pathlib import Path
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import dotf_books as B  # noqa: E402

OPF = """<?xml version="1.0"?>
<package xmlns="http://www.idpf.org/2007/opf" version="3.0"><metadata xmlns:dc="http://purl.org/dc/elements/1.1/">
<dc:title>{title}</dc:title>{meta}</metadata>
<manifest>
<item id="nav" href="nav.xhtml" properties="nav" media-type="application/xhtml+xml"/>
<item id="c1" href="c1.xhtml" media-type="application/xhtml+xml"/>
<item id="c2" href="c2.xhtml" media-type="application/xhtml+xml"/>
</manifest><spine><itemref idref="c1"/><itemref idref="c2"/></spine></package>"""

NAV = """<html><body><nav epub:type="toc"><ol>
<li><a href="c1.xhtml">Chapter 1: The Start</a></li><li><a href="c2.xhtml">Chapter 2</a></li>
</ol></nav></body></html>"""


def make_epub(path: Path, title: str = "Defiance of the Fall", meta: str = "") -> Path:
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("OEBPS/content.opf", OPF.format(title=title, meta=meta))
        z.writestr("OEBPS/nav.xhtml", NAV)
        z.writestr("OEBPS/c1.xhtml", "<html><body><p>Zac woke up.</p></body></html>")
        z.writestr("OEBPS/c2.xhtml", "<html><body><p>He walked.</p></body></html>")
    return path


class ChapterLabelTests(unittest.TestCase):
    def test_forms(self):
        self.assertEqual(B.CHAPTER_LABEL.match("12. Outpost").group(1, 2), ("12", "Outpost"))
        self.assertEqual(B.CHAPTER_LABEL.match("Chapter 12: Outpost").group(3, 4), ("12", "Outpost"))
        self.assertEqual(B.CHAPTER_LABEL.match("Chapter 12").group(3), "12")
        self.assertIsNone(B.CHAPTER_LABEL.match("Acknowledgments"))


class ConvTests(unittest.TestCase):
    def convert(self, doc: str) -> str:
        c = B.Conv()
        c.feed(doc)
        c.flush()
        return B.render(c.out)

    def test_chapter_wrapper_with_heading_in_class_is_kept(self):
        # Book 8: the whole chapter sits in a div whose class contains "element-with-heading".
        doc = ('<html><head><title>Chapter 1: Stocking Up</title></head><body>'
               '<div class="element element-with-heading"><div class="heading heading-container-single">'
               '<h1 class="element-title">STOCKING UP</h1></div>'
               '<div class="text"><p>Zac left the balcony.</p></div></div></body></html>')
        out = self.convert(doc)
        self.assertIn('Zac left the balcony.', out)
        self.assertNotIn('STOCKING UP', out)

    def test_head_title_not_in_body(self):
        out = self.convert('<html><head><title>Chapter 1: Roll</title></head><body><p>Text.</p></body></html>')
        self.assertEqual(out, 'Text.\n')

    def test_numbered_heading_class_hidden(self):
        out = self.convert('<html><body><div class="heading1"><h1>ONE</h1></div><p>Body.</p></body></html>')
        self.assertEqual(out, 'Body.\n')


class DetectBookTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())

    def test_file_name_wins(self):
        p = make_epub(self.tmp / "Defiance of the Fall (Book 5) x.epub", meta='<meta name="calibre:series_index" content="6.0"/>')
        self.assertEqual(B.detect_book(str(p)), 5)

    def test_series_index_and_title(self):
        p = make_epub(self.tmp / "a.epub", meta='<meta name="calibre:series_index" content="6.0"/>')
        self.assertEqual(B.detect_book(str(p)), 6)
        p = make_epub(self.tmp / "b.epub", title="07. Defiance Of The Fall")
        self.assertEqual(B.detect_book(str(p)), 7)

    def test_unknown(self):
        self.assertIsNone(B.detect_book(str(make_epub(self.tmp / "c.epub"))))


class AddTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.root = self.tmp / "books"
        self.root.mkdir()
        self.old_root, B.ROOT = B.ROOT, str(self.root)

    def tearDown(self):
        B.ROOT = self.old_root

    def run_add(self, epub, **kw):
        args = SimpleNamespace(epub=str(epub), book=kw.get("book"), force=kw.get("force", False), dry_run=False)
        with redirect_stdout(io.StringIO()):
            return B.cmd_add(args)

    def test_add_creates_book_folder_and_moves_epub(self):
        epub = make_epub(self.tmp / "Defiance of the Fall (Book 5).epub")
        self.assertEqual(self.run_add(epub), 0)
        chapters = self.root / "Book-5" / "chapters"
        self.assertEqual(sorted(os.listdir(chapters)), ["INDEX.md", "ch-001-the-start.md", "ch-002.md"])
        self.assertIn("book: 5\nchapter: 1\n", (chapters / "ch-001-the-start.md").read_text(encoding="utf-8"))
        self.assertFalse(epub.exists())
        self.assertTrue((self.root / "Book-5" / epub.name).exists())

    def test_existing_book_and_unknown_number_are_refused(self):
        self.assertEqual(self.run_add(make_epub(self.tmp / "Book 5.epub")), 0)
        again = make_epub(self.tmp / "Book 5 copy.epub")
        self.assertEqual(self.run_add(again), 3)
        self.assertTrue(again.exists())
        self.assertEqual(self.run_add(make_epub(self.tmp / "x.epub")), 2)
        self.assertEqual(self.run_add(again, force=True), 0)


if __name__ == "__main__":
    unittest.main()
