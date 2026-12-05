"""Tests for automation/series_state.py (status collection and append-only canon lock)."""

from __future__ import annotations

import json
import shutil
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
import lore_tool  # noqa: E402
import series_state as S  # noqa: E402
from test_lore_tool import add_character, make_workspace, run  # noqa: E402


class SeriesStateTests(unittest.TestCase):
    def setUp(self):
        self.root = make_workspace()
        for d in ("outlines", "recaps"):
            (self.root / "manuscript" / d).mkdir()
        (self.root / "series" / "arcs").mkdir(parents=True)
        (self.root / "series" / "arcs" / "arc-01-start.md").write_text("---\nid: arc-01\ntitle: Start\nstatus: active\n---\n", encoding="utf-8")
        (self.root / "manuscript" / "outlines" / "ep-001.md").write_text("---\nid: ep-001\narc: arc-01\ntitle: One\nstatus: outlined\n---\n", encoding="utf-8")
        (self.root / "manuscript" / "outlines" / "ep-002.md").write_text("---\nid: ep-002\narc: arc-01\ntitle: Two\nstatus: outlined\n---\n", encoding="utf-8")

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)

    def test_status_and_next_action(self):
        status, warnings = S.collect(self.root)
        self.assertEqual([r["status"] for r in status["installments"]], ["outlined", "outlined"])
        self.assertIn("ep-001", status["next_action"])
        self.assertEqual(status["arcs"][0]["installments"], ["ep-001", "ep-002"])

    def test_lock_is_append_only_and_check_detects_tampering(self):
        ep = self.root / "manuscript" / "installments" / "ep-001.md"
        ep.write_text("---\nid: ep-001\narc: arc-01\nstatus: published\n---\nOne two three.\n", encoding="utf-8")
        (self.root / "manuscript" / "recaps" / "ep-001.md").write_text("recap\n", encoding="utf-8")
        path = add_character(self.root, "kat-vale", "Katherine Vale", "Kat")
        path.write_text(path.read_text(encoding="utf-8").replace("{notes | notes.md > Characters}", "{published:ep-001 | ep-001}"), encoding="utf-8")
        status, _ = S.collect(self.root)
        notes = S.update_canon_lock(self.root, status)
        self.assertIn("locked ep-001", notes)
        lock = json.loads((self.root / "ledgers" / "canon-lock.json").read_text(encoding="utf-8"))
        self.assertIn("kat-vale#001", lock["ep-001"]["facts"])
        self.assertEqual(run(self.root, "check")[0], 0)
        # Tamper with prose: sync must NOT silently re-lock; check must fail.
        ep.write_text(ep.read_text(encoding="utf-8") + "Four.\n", encoding="utf-8")
        status, _ = S.collect(self.root)
        S.update_canon_lock(self.root, status)
        code, out = run(self.root, "check")
        self.assertEqual(code, 1)
        self.assertIn("changed since it was locked", out)
        # Approved retcon: sync re-locks and check passes.
        (self.root / "ledgers" / "retcons.md").write_text("- ep-001: added a word (approved by the user 2026-12-05)\n", encoding="utf-8")
        status, _ = S.collect(self.root)
        self.assertIn("re-locked ep-001 after approved retcon", S.update_canon_lock(self.root, status))
        self.assertEqual(run(self.root, "check")[0], 0)


if __name__ == "__main__":
    unittest.main()
