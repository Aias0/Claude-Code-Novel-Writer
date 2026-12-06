"""Tests for automation/canon_guard.py."""

from __future__ import annotations

import shutil
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
import canon_guard as G  # noqa: E402
from test_lore_tool import add_character, make_workspace  # noqa: E402


def edit(path: Path, old: str, new: str, tool: str = "Edit") -> dict:
    return {"tool_name": tool, "tool_input": {"file_path": str(path), "old_string": old, "new_string": new}}


def denied(result) -> bool:
    return bool(result) and result["hookSpecificOutput"]["permissionDecision"] == "deny"


class CanonGuardTests(unittest.TestCase):
    def setUp(self):
        self.root = make_workspace()
        self.ep = self.root / "manuscript" / "installments" / "ep-001.md"

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)

    def write_ep(self, status: str):
        self.ep.write_text(f"---\nid: ep-001\nstatus: {status}\n---\nShe opened the door.\n", encoding="utf-8")

    def test_published_installment_edit_denied(self):
        self.write_ep("published")
        self.assertTrue(denied(G.decide(edit(self.ep, "opened", "closed"), self.root)))
        write = {"tool_name": "Write", "tool_input": {"file_path": str(self.ep), "content": "new"}}
        self.assertTrue(denied(G.decide(write, self.root)))

    def test_reference_library_is_read_only(self):
        page = self.root / "reference" / "dotf-wiki" / "pages" / "zachary-atwood.md"
        page.parent.mkdir(parents=True)
        page.write_text("# Zachary Atwood\nGrade: Peak Hegemon\n", encoding="utf-8")
        self.assertTrue(denied(G.decide(edit(page, "Peak", "Early"), self.root)))
        write = {"tool_name": "Write", "tool_input": {"file_path": str(page.parent / "new.md"), "content": "x"}}
        self.assertTrue(denied(G.decide(write, self.root)))

    def test_drafted_installment_edit_allowed(self):
        self.write_ep("drafted")
        self.assertIsNone(G.decide(edit(self.ep, "opened", "closed"), self.root))

    def test_retcon_unlocks_installment(self):
        self.write_ep("published")
        (self.root / "ledgers" / "retcons.md").write_text("- ep-001: typo (approved by the user 2026-12-05)\n", encoding="utf-8")
        self.assertIsNone(G.decide(edit(self.ep, "opened", "closed"), self.root))

    def test_published_fact_edit_denied_but_additions_allowed(self):
        path = add_character(self.root, "kat-vale", "Katherine Vale", "Kat", fact="Kat is left-handed.")
        text = path.read_text(encoding="utf-8").replace("{notes | notes.md > Characters}", "{published:ep-001 | ep-001}")
        path.write_text(text, encoding="utf-8")
        self.assertTrue(denied(G.decide(edit(path, "left-handed", "right-handed"), self.root)))
        line = [l for l in text.splitlines() if "kat-vale#001" in l][0]
        self.assertTrue(denied(G.decide(edit(path, line + "\n", ""), self.root)))
        addition = edit(path, line, line + "\n- [kat-vale#002] Kat sings. {notes | x}")
        self.assertIsNone(G.decide(addition, self.root))
        self.assertIsNone(G.decide(edit(path, "aliases: [Kat]", "aliases: [Kat, Katie]"), self.root))

    def test_retcon_unlocks_fact(self):
        path = add_character(self.root, "kat-vale", "Katherine Vale", "Kat", fact="Kat is left-handed.")
        path.write_text(path.read_text(encoding="utf-8").replace("{notes | notes.md > Characters}", "{published:ep-001 | ep-001}"), encoding="utf-8")
        (self.root / "ledgers" / "retcons.md").write_text("- kat-vale#001: hand swap (approved by the user 2026-12-05)\n", encoding="utf-8")
        self.assertIsNone(G.decide(edit(path, "left-handed", "right-handed"), self.root))

    def test_planning_and_script_owned_denied(self):
        (self.root / "planning").mkdir()
        target = self.root / "planning" / "series-status.json"
        target.write_text("{}", encoding="utf-8")
        self.assertTrue(denied(G.decide(edit(target, "{}", "[]"), self.root)))
        lock = self.root / "ledgers" / "canon-lock.json"
        self.assertTrue(denied(G.decide({"tool_name": "Write", "tool_input": {"file_path": str(lock), "content": "{}"}}, self.root)))
        manifest = self.root / "inbox" / ".manifest.json"
        self.assertTrue(denied(G.decide({"tool_name": "Write", "tool_input": {"file_path": str(manifest), "content": "{}"}}, self.root)))
        baseline = self.root / "inbox" / "baselines" / "Notes.md"
        self.assertTrue(denied(G.decide({"tool_name": "Write", "tool_input": {"file_path": str(baseline), "content": "x"}}, self.root)))
        for rel in ("external/state/lyn-status.json", "manuscript/status/ep-001-start.md"):
            self.assertTrue(denied(G.decide({"tool_name": "Write", "tool_input": {"file_path": str(self.root / rel), "content": "x"}}, self.root)))
        registry = {"tool_name": "Write", "tool_input": {"file_path": str(self.root / "external" / "documents.json"), "content": "{}"}}
        self.assertEqual(G.decide(registry, self.root)["hookSpecificOutput"]["permissionDecision"], "ask")

    def test_files_outside_workspace_ignored(self):
        outside = self.root.parent / "elsewhere.md"
        self.assertIsNone(G.decide(edit(outside, "a", "b"), self.root))

    def test_non_edit_tools_ignored(self):
        self.assertIsNone(G.decide({"tool_name": "Read", "tool_input": {"file_path": str(self.ep)}}, self.root))


if __name__ == "__main__":
    unittest.main()
