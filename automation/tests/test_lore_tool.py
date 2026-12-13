"""Tests for automation/lore_tool.py and lorelib. Run: python3 -m unittest discover automation/tests"""

from __future__ import annotations

import contextlib
import io
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import lore_tool  # noqa: E402
import lorelib as L  # noqa: E402

ENTITY = """---
id: character.{slug}
type: character
name: {name}
aliases: [{aliases}]
---
# {name}

## Overview
- [{slug}#001] {fact} {{notes | notes.md > Characters}}
"""


def make_workspace() -> Path:
    root = Path(tempfile.mkdtemp(prefix="lore-test-"))
    (root / "AGENTS.md").write_text("test\n", encoding="utf-8")
    for folder in L.ENTITY_DIRS:
        (root / "lore" / folder).mkdir(parents=True)
    for name, kind in L.SPECIAL_FILES.items():
        (root / "lore" / name).write_text(f"---\nid: {kind}.{kind}\ntype: {kind}\nname: {kind}\naliases: []\n---\n# {kind}\n", encoding="utf-8")
    (root / "ledgers").mkdir()
    for name in ("threads.md", "reveals.md", "hooks.md", "retcons.md"):
        (root / "ledgers" / name).write_text("# ledger\n", encoding="utf-8")
    (root / "ledgers" / "canon-lock.json").write_text("{}\n", encoding="utf-8")
    (root / "questions.md").write_text("# q\n", encoding="utf-8")
    (root / "ingest-log.md").write_text("# log\n", encoding="utf-8")
    (root / "inbox").mkdir()
    (root / "manuscript" / "installments").mkdir(parents=True)
    return root


def add_character(root: Path, slug: str, name: str, aliases: str, fact: str = "A fact.") -> Path:
    path = root / "lore" / "characters" / f"{slug}.md"
    path.write_text(ENTITY.format(slug=slug, name=name, aliases=aliases, fact=fact), encoding="utf-8")
    return path


def run(root: Path, *argv: str) -> tuple[int, str]:
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
        code = lore_tool.main(["--root", str(root), *argv])
    return code, out.getvalue()


class LoreToolTests(unittest.TestCase):
    def setUp(self):
        self.root = make_workspace()

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)

    def test_clean_store_passes_check(self):
        add_character(self.root, "kat-vale", "Katherine Vale", "Kat, the captain")
        code, out = run(self.root, "check")
        self.assertEqual(code, 0, out)

    def test_alias_resolution_variants(self):
        add_character(self.root, "kat-vale", "Katherine Vale", "Kat, the Captain")
        for name in ("Kat", "katherine vale", "Captain", "The captain"):
            code, out = run(self.root, "lookup", name, "--brief")
            self.assertEqual(code, 0, f"{name}: {out}")
            self.assertIn("character.kat-vale", out)

    def test_alias_collision_is_error(self):
        add_character(self.root, "kat-vale", "Katherine Vale", "Kat, the captain")
        add_character(self.root, "jon-reyes", "Jon Reyes", "The Captain")
        code, out = run(self.root, "index")
        self.assertEqual(code, 1)
        self.assertIn("alias collision", out)

    def test_duplicate_fact_id_is_error(self):
        path = add_character(self.root, "kat-vale", "Katherine Vale", "Kat")
        path.write_text(path.read_text(encoding="utf-8") + "- [kat-vale#001] Again. {notes | x}\n", encoding="utf-8")
        code, out = run(self.root, "check")
        self.assertEqual(code, 1)
        self.assertIn("duplicate fact ID", out)

    def test_missing_provenance_and_unidentified_bullet(self):
        path = add_character(self.root, "kat-vale", "Katherine Vale", "Kat")
        path.write_text(path.read_text(encoding="utf-8") + "- [kat-vale#002] No provenance\n- a loose bullet\n", encoding="utf-8")
        code, out = run(self.root, "check")
        self.assertEqual(code, 1)
        self.assertIn("without provenance", out)
        self.assertIn("has no fact ID", out)

    def test_block_fact_allows_tables_and_bullets(self):
        path = add_character(self.root, "kat-vale", "Katherine Vale", "Kat")
        block = "\n### [kat-vale#002] Stat block {notes | notes.md > Stats}\n\n| a | b |\n| --- | --- |\n- inner bullet\n\n## Next\n- [kat-vale#003] After. {notes | x}\n"
        path.write_text(path.read_text(encoding="utf-8") + block, encoding="utf-8")
        code, out = run(self.root, "check")
        self.assertEqual(code, 0, out)

    def test_fact_swallowed_by_block_is_error(self):
        path = add_character(self.root, "kat-vale", "Katherine Vale", "Kat")
        block = "\n### [kat-vale#002] Stat block {notes | x}\n\n| a | b |\n\n- [kat-vale#003] Lost fact. {notes | x}\n"
        path.write_text(path.read_text(encoding="utf-8") + block, encoding="utf-8")
        code, out = run(self.root, "check")
        self.assertEqual(code, 1)
        self.assertIn("inside block fact", out)

    def test_idea_status_only_in_ideas(self):
        add_character(self.root, "kat-vale", "Katherine Vale", "Kat", fact="Maybe she lies.")
        path = self.root / "lore" / "characters" / "kat-vale.md"
        path.write_text(path.read_text(encoding="utf-8").replace("{notes |", "{idea |"), encoding="utf-8")
        code, out = run(self.root, "check")
        self.assertEqual(code, 1)
        self.assertIn("outside lore/ideas.md", out)

    def test_wrong_slug_prefix(self):
        path = add_character(self.root, "kat-vale", "Katherine Vale", "Kat")
        path.write_text(path.read_text(encoding="utf-8") + "- [other#001] Wrong owner. {notes | x}\n", encoding="utf-8")
        code, out = run(self.root, "check")
        self.assertEqual(code, 1)
        self.assertIn("does not belong", out)

    def test_next_id_never_reuses_logged_ids(self):
        add_character(self.root, "kat-vale", "Katherine Vale", "Kat")
        code, out = run(self.root, "next-id", "kat-vale")
        self.assertEqual(out.strip(), "kat-vale#002")
        (self.root / "ingest-log.md").write_text("- ADDED kat-vale#007 then removed\n", encoding="utf-8")
        code, out = run(self.root, "next-id", "kat-vale")
        self.assertEqual(out.strip(), "kat-vale#008")

    def test_manifest_idempotency(self):
        note = self.root / "inbox" / "note.md"
        note.write_text("Kat is the captain.\n", encoding="utf-8")
        self.assertEqual(run(self.root, "manifest", "has", str(note))[0], 1)
        self.assertEqual(run(self.root, "manifest", "add", str(note))[0], 0)
        self.assertEqual(run(self.root, "manifest", "has", str(note))[0], 0)
        copy = self.root / "inbox" / "renamed.md"
        copy.write_text("Kat is the captain.\n", encoding="utf-8")
        self.assertEqual(run(self.root, "manifest", "has", str(copy))[0], 0, "same content under a new name is still a no-op")
        note.write_text("Kat is the captain. New line.\n", encoding="utf-8")
        self.assertEqual(run(self.root, "manifest", "has", str(note))[0], 1)

    def test_canon_lock_detects_altered_fact_and_installment(self):
        path = add_character(self.root, "kat-vale", "Katherine Vale", "Kat")
        text = path.read_text(encoding="utf-8").replace("{notes | notes.md > Characters}", "{published:ep-001 | ep-001}")
        path.write_text(text, encoding="utf-8")
        ep = self.root / "manuscript" / "installments" / "ep-001.md"
        ep.write_text("---\nid: ep-001\nstatus: published\n---\nProse.\n", encoding="utf-8")
        line = [l for l in text.splitlines() if "kat-vale#001" in l][0]
        lock = {"ep-001": {"sha256": L.sha256_file(ep), "facts": {"kat-vale#001": line}}}
        (self.root / "ledgers" / "canon-lock.json").write_text(json.dumps(lock), encoding="utf-8")
        self.assertEqual(run(self.root, "check")[0], 0)
        path.write_text(text.replace("A fact.", "A changed fact."), encoding="utf-8")
        ep.write_text(ep.read_text(encoding="utf-8") + "Edited.\n", encoding="utf-8")
        code, out = run(self.root, "check")
        self.assertEqual(code, 1)
        self.assertIn("published fact kat-vale#001 was altered", out)
        self.assertIn("ep-001 changed since it was locked", out)
        (self.root / "ledgers" / "retcons.md").write_text("- ep-001: typo (approved by the user 2026-12-05)\n- kat-vale#001: reworded (approved by the user 2026-12-05)\n", encoding="utf-8")
        self.assertEqual(run(self.root, "check")[0], 0)

    def test_find_reports_similar_fact(self):
        add_character(self.root, "kat-vale", "Katherine Vale", "Kat", fact="Kat was born in 1986 in Chicago.")
        code, out = run(self.root, "find", "born in 1986 in Chicago")
        self.assertEqual(code, 0)
        self.assertIn("kat-vale#001", out)

    def test_front_matter_block_list_and_quoted_comma(self):
        data, _, _ = L.parse_front_matter('---\nid: x\naliases:\n  - One\n  - "Two, Three"\n---\nbody')
        self.assertEqual(data["aliases"], ["One", "Two, Three"])
        data, _, _ = L.parse_front_matter('---\naliases: [A, "B, C", D]\n---\n')
        self.assertEqual(data["aliases"], ["A", "B, C", "D"])


    def test_unknown_provenance_field_is_error(self):
        add_character(self.root, "kat-vale", "Katherine Vale", "Kat")
        path = self.root / "lore" / "characters" / "kat-vale.md"
        path.write_text(path.read_text(encoding="utf-8").replace("notes.md > Characters}", "notes.md > Status | World}"), encoding="utf-8")
        code, out = run(self.root, "check")
        self.assertEqual(code, 1)
        self.assertIn("unknown provenance field 'World'", out)

    def test_section_paths_normalise_headings(self):
        lines = ["# Notes", "## **Status \\| World:**", "text", "```", "# not a heading", "```", "### Sub", "more"]
        paths = L.section_paths(lines)
        self.assertEqual(paths[2], "Notes > Status / World")
        self.assertEqual(paths[4], "Notes > Status / World")
        self.assertEqual(paths[7], "Notes > Status / World > Sub")

    def test_heading_placeholders_lose_their_braces(self):
        # Braces delimit provenance, so a placeholder in a heading must not carry them into a source anchor.
        self.assertEqual(L.heading_title("**Ilune {BLOODLINE}'Velith**"), "Ilune BLOODLINE'Velith")
        self.assertEqual(L.section_paths(["# Notes", "#### {NAME}:", "x"])[2], "Notes > NAME")


class BaselineTests(unittest.TestCase):
    DOC = "# Characters\n## Kat\nKat is a pilot.\nShe was born in 1986.\n## Places\nThe Gate.\n"

    def setUp(self):
        self.root = make_workspace()
        add_character(self.root, "kat-vale", "Katherine Vale", "Kat")
        path = self.root / "lore" / "characters" / "kat-vale.md"
        path.write_text(path.read_text(encoding="utf-8").replace("notes.md > Characters}", "Old Notes.md > Characters > Kat}"), encoding="utf-8")
        self.doc = self.root / "inbox" / "Story Notes.md"

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)

    def test_untracked_document_has_no_baseline(self):
        self.doc.write_text(self.DOC, encoding="utf-8")
        code, out = run(self.root, "baseline", "diff", str(self.doc))
        self.assertEqual(code, 3)
        self.assertIn("NO BASELINE", out)

    def test_save_then_unchanged_ignores_line_endings(self):
        self.doc.write_text(self.DOC, encoding="utf-8")
        self.assertEqual(run(self.root, "baseline", "save", str(self.doc), "--aka", "Old Notes.md")[0], 0)
        self.doc.write_bytes(self.DOC.replace("\n", "  \r\n").encode())
        code, out = run(self.root, "baseline", "diff", str(self.doc))
        self.assertEqual(code, 0)
        self.assertIn("UNCHANGED", out)
        index = json.loads((self.root / "inbox" / "baselines" / "index.json").read_text(encoding="utf-8"))
        self.assertEqual(index["Story Notes.md"]["aka"], ["Old Notes.md"])

    def test_diff_reports_changes_with_citing_facts(self):
        self.doc.write_text(self.DOC, encoding="utf-8")
        run(self.root, "baseline", "save", str(self.doc), "--aka", "Old Notes.md")
        self.doc.write_text(self.DOC.replace("a pilot", "a navigator") + "New line.\n", encoding="utf-8")
        code, out = run(self.root, "baseline", "diff", str(self.doc))
        self.assertEqual(code, 1)
        self.assertIn("CHANGED  Characters > Kat", out)
        self.assertIn("- Kat is a pilot.", out)
        self.assertIn("+ Kat is a navigator.", out)
        self.assertIn("kat-vale#001", out)
        self.assertIn("ADDED  Characters > Places", out)

    def test_renamed_section_and_moved_line(self):
        self.doc.write_text(self.DOC, encoding="utf-8")
        run(self.root, "baseline", "save", str(self.doc), "--aka", "Old Notes.md")
        moved = self.DOC.replace("## Kat", "## Kat Vale").replace("The Gate.\n", "").replace("# Characters\n", "# Characters\nThe Gate.\n")
        self.doc.write_text(moved, encoding="utf-8")
        code, out = run(self.root, "baseline", "diff", str(self.doc))
        self.assertEqual(code, 1)
        self.assertIn("SECTION RENAMED/MOVED  Characters > Kat  ->  Characters > Kat Vale", out)
        self.assertIn("facts citing the old path: kat-vale#001", out)
        self.assertIn("MOVED LINES", out)

    def test_save_under_new_name_keeps_former_name(self):
        old = self.root / "inbox" / "Old Notes.md"
        old.write_text(self.DOC, encoding="utf-8")
        run(self.root, "baseline", "save", str(old))
        self.doc.write_text(self.DOC, encoding="utf-8")
        run(self.root, "baseline", "save", str(self.doc), "--aka", "Old Notes.md")
        index = json.loads((self.root / "inbox" / "baselines" / "index.json").read_text(encoding="utf-8"))
        self.assertEqual(list(index), ["Story Notes.md"])
        self.assertFalse((self.root / "inbox" / "baselines" / "Old Notes.md").exists())
        code, out = run(self.root, "baseline", "list")
        self.assertIn("formerly: Old Notes.md", out)


    def test_archived_copy_with_timestamp_updates_the_tracked_document(self):
        self.doc.write_text(self.DOC, encoding="utf-8")
        run(self.root, "baseline", "save", str(self.doc), "--aka", "Old Notes.md")
        archived = self.root / "inbox" / "processed" / "Story Notes-20261208-0121.md"
        archived.parent.mkdir(parents=True, exist_ok=True)
        archived.write_text(self.DOC + "New line.\n", encoding="utf-8")
        self.assertEqual(run(self.root, "baseline", "save", str(archived))[0], 0)
        index = json.loads((self.root / "inbox" / "baselines" / "index.json").read_text(encoding="utf-8"))
        self.assertEqual(list(index), ["Story Notes.md"])
        self.assertEqual(index["Story Notes.md"]["aka"], ["Old Notes.md"])
        self.assertFalse((self.root / "inbox" / "baselines" / archived.name).exists())
        self.doc.write_text(self.DOC + "New line.\n", encoding="utf-8")
        self.assertEqual(run(self.root, "baseline", "diff", str(self.doc))[0], 0)

    def test_save_cleans_archive_names_from_former_names(self):
        self.doc.write_text(self.DOC, encoding="utf-8")
        run(self.root, "baseline", "save", str(self.doc), "--aka", "Old Notes.md", "--aka", "Story Notes-20261208-0121.md")
        run(self.root, "baseline", "save", str(self.doc))
        index = json.loads((self.root / "inbox" / "baselines" / "index.json").read_text(encoding="utf-8"))
        self.assertEqual(index["Story Notes.md"]["aka"], ["Old Notes.md"])

if __name__ == "__main__":
    unittest.main()
