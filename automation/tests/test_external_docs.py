"""Tests for automation/external_docs.py and automation/google_guard.py."""

from __future__ import annotations

import contextlib
import io
import json
import shutil
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
import external_docs as X  # noqa: E402
import google_guard as G  # noqa: E402
from test_lore_tool import make_workspace  # noqa: E402

SHEET_ID = "sheet-123"
DOC_ID = "doc-456"
REGISTRY = {
    "documents": [
        {
            "id": "lyn-status", "title": "Sheet", "kind": "sheet", "file_id": SHEET_ID, "access": "read-write",
            "auto_update": True, "csv_tab": "Status", "write_ranges": ["Status!B2:B6", "Status!C7", "Status!B9"],
            "fields": {
                "Level": {"cell": "Status!B2"},
                "Class": {"cell": "Status!B3"},
                "Titles": {"cell": "Status!B6", "list": ", "},
                "Point Buy: Strength": {"cell": "Status!C7"},
                "Limited Titles": {"cell": "Status!B9", "list": ", "},
            },
            "limits": [
                {"name": "Free Points", "kind": "budget", "read_from": "Status!B8", "min": 0, "fields": ["Point Buy: Strength"]},
                {"name": "Limited title slots", "kind": "capacity", "read_from": "Status!A9", "regex": r"\[\d+/(\d+)\]", "field": "Limited Titles"},
            ],
        },
        {"id": "notes", "title": "Notes", "kind": "doc", "file_id": DOC_ID, "access": "read", "ingest_as": "Notes.md"},
    ]
}
CSV = 'Lyn,,\nLevel:,1,\nClass:,—,\nRace:,Vampire,\nAlignment:,Human,\nTitles:,"Deliberate Death, Collector of Secrets",\nStrength:,5,0\nFree Points:,2,\nLimited Titles [0/1]:,,\n'
LEDGER_HEAD = "# Status changes\n\n```\n- SC-NNN | where | doc | field | op value | state\n```\n\n## Entries\n\n"


def run(root: Path, *argv: str) -> tuple[int, str]:
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
        try:
            code = X.main(["--root", str(root), *argv])
        except SystemExit as exc:
            code = exc.code if isinstance(exc.code, int) else 1
            if not isinstance(exc.code, int):
                print(exc.code)
    return code, out.getvalue()


class ExternalDocsTests(unittest.TestCase):
    def setUp(self):
        self.root = make_workspace()
        (self.root / "external").mkdir()
        (self.root / "external" / "documents.json").write_text(json.dumps(REGISTRY), encoding="utf-8")
        (self.root / "ledgers" / "status-changes.md").write_text(LEDGER_HEAD, encoding="utf-8")
        self.csv = self.root / "status.csv"
        self.csv.write_text(CSV, encoding="utf-8")

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)

    def add_change(self, line: str):
        with (self.root / "ledgers" / "status-changes.md").open("a", encoding="utf-8") as fh:
            fh.write(line + "\n")

    def ledger(self) -> str:
        return (self.root / "ledgers" / "status-changes.md").read_text(encoding="utf-8")

    def test_a1_parsing_and_containment(self):
        self.assertTrue(X.range_allowed("Status!B6", ["Status!B2:B12"]))
        self.assertTrue(X.range_allowed("'Status'!B3:B4", ["Status!B2:B12"]))
        self.assertFalse(X.range_allowed("Status!B14", ["Status!B2:B12"]))
        self.assertFalse(X.range_allowed("Status!B2:C2", ["Status!B2:B12"]))
        self.assertFalse(X.range_allowed("B6", ["Status!B2:B12"]))  # no tab name
        self.assertFalse(X.range_allowed("Titles!B6", ["Status!B2:B12"]))

    def test_check_flags_bad_registry_and_ledger(self):
        self.assertEqual(run(self.root, "check")[0], 0)
        self.add_change("- SC-001 | ep-001 | lyn-status | Class | add Mage | pending")
        self.add_change("- SC-002 | ep-001 | nope | Titles | add X | pending")
        code, out = run(self.root, "check")
        self.assertEqual(code, 1)
        self.assertIn("single-value field 'Class'", out)
        self.assertIn("unknown document 'nope'", out)

    def test_push_cycle_marks_applied(self):
        run(self.root, "sheet-read", "lyn-status", str(self.csv), "--save")
        self.add_change("- SC-001 | ep-003 s02 | lyn-status | Titles | add Adventurer | pending")
        self.add_change("- SC-002 | ep-003 s02 | lyn-status | Titles | add Collector of Secrets | pending")
        self.add_change("- SC-003 | ep-003 s04 | lyn-status | Level | set 2 | pending")
        code, out = run(self.root, "plan-push", "lyn-status", str(self.csv))
        self.assertEqual(code, 0)
        plan = json.loads(out)
        writes = {w["range"]: w["values"][0][0] for w in plan["writes"]}
        self.assertEqual(writes, {"Status!B6": "Deliberate Death, Collector of Secrets, Adventurer", "Status!B2": 2})
        self.assertEqual(plan["entries"]["SC-002"], "already-present")
        self.csv.write_text(CSV.replace('"Deliberate Death, Collector of Secrets"', '"Deliberate Death, Collector of Secrets, Adventurer"').replace("Level:,1", "Level:,2"), encoding="utf-8")
        code, out = run(self.root, "sheet-read", "lyn-status", str(self.csv), "--save")
        self.assertEqual(code, 0, out)
        self.assertIn("PUSHED  Titles", out)
        ledger = self.ledger()
        self.assertRegex(ledger, r"SC-001 .*\| applied \d{4}-\d{2}-\d{2}")
        self.assertRegex(ledger, r"SC-002 .*\| already-present \d{4}")
        self.assertNotIn("pending", ledger.split("## Entries")[1])

    def test_author_edit_is_recorded_and_blocks_stale_push(self):
        run(self.root, "sheet-read", "lyn-status", str(self.csv), "--save")
        self.csv.write_text(CSV.replace("Class:,—", "Class:,Sanguine Magus"), encoding="utf-8")
        self.add_change("- SC-001 | ep-003 | lyn-status | Titles | add Adventurer | pending")
        code, out = run(self.root, "plan-push", "lyn-status", str(self.csv))
        self.assertEqual(code, 2)
        self.assertIn("sheet changed since the last read", out)
        code, out = run(self.root, "sheet-read", "lyn-status", str(self.csv), "--save")
        self.assertIn("AUTHOR EDIT  Class", out)
        self.assertIn("- SC-002 | - | lyn-status | Class | set Sanguine Magus | from-sheet", self.ledger())
        self.assertEqual(run(self.root, "plan-push", "lyn-status", str(self.csv))[0], 0)

    def test_push_refused_for_read_only_and_before_first_read(self):
        code, out = run(self.root, "plan-push", "lyn-status", str(self.csv))
        self.assertEqual(code, 2)
        self.assertIn("no previous read", out)
        code, out = run(self.root, "plan-push", "notes", str(self.csv))
        self.assertNotEqual(code, 0)

    def test_point_buy_within_free_points(self):
        run(self.root, "sheet-read", "lyn-status", str(self.csv), "--save")
        self.add_change("- SC-001 | ep-004 | lyn-status | Point Buy: Strength | increase 2 | pending")
        code, out = run(self.root, "plan-push", "lyn-status", str(self.csv))
        self.assertEqual(code, 0, out)
        self.assertEqual(json.loads(out)["writes"], [{"range": "Status!C7", "values": [[2]]}])

    def test_point_buy_over_budget_refused(self):
        run(self.root, "sheet-read", "lyn-status", str(self.csv), "--save")
        self.add_change("- SC-001 | ep-004 | lyn-status | Point Buy: Strength | increase 3 | pending")
        code, out = run(self.root, "plan-push", "lyn-status", str(self.csv))
        self.assertEqual(code, 3)
        self.assertIn("LIMIT: Free Points", out)
        self.assertIn("pending", self.ledger())

    def test_limited_titles_over_capacity_refused(self):
        run(self.root, "sheet-read", "lyn-status", str(self.csv), "--save")
        self.add_change("- SC-001 | ep-004 | lyn-status | Limited Titles | add First | pending")
        self.add_change("- SC-002 | ep-004 | lyn-status | Limited Titles | add Second | pending")
        code, out = run(self.root, "plan-push", "lyn-status", str(self.csv))
        self.assertEqual(code, 3)
        self.assertIn("2 entries in Limited Titles but only 1 slot", out)

    def test_limited_fields_wait_for_other_fields(self):
        run(self.root, "sheet-read", "lyn-status", str(self.csv), "--save")
        self.add_change("- SC-001 | ep-004 | lyn-status | Level | set 2 | pending")
        self.add_change("- SC-002 | ep-004 | lyn-status | Point Buy: Strength | increase 4 | pending")
        code, out = run(self.root, "plan-push", "lyn-status", str(self.csv))
        self.assertEqual(code, 0, out)
        plan = json.loads(out)
        self.assertEqual(plan["deferred"], ["SC-002"])
        self.assertEqual([w["range"] for w in plan["writes"]], ["Status!B2"])

    def test_new_field_is_baseline_not_author_edit(self):
        run(self.root, "sheet-read", "lyn-status", str(self.csv), "--save")
        state_file = self.root / "external" / "state" / "lyn-status.json"
        state = json.loads(state_file.read_text(encoding="utf-8"))
        del state["fields"]["Point Buy: Strength"]
        state_file.write_text(json.dumps(state), encoding="utf-8")
        code, out = run(self.root, "sheet-read", "lyn-status", str(self.csv), "--save")
        self.assertIn("NEW FIELD", out)
        self.assertNotIn("SC-001", self.ledger())

    def test_check_rejects_increase_on_list(self):
        self.add_change("- SC-001 | ep-004 | lyn-status | Titles | increase 1 | pending")
        code, out = run(self.root, "check")
        self.assertEqual(code, 1)
        self.assertIn("'increase' on list field", out)

    def test_snapshot_written_and_locked_after_publish(self):
        code, out = run(self.root, "snapshot", "lyn-status", str(self.csv), "ep-003", "start")
        self.assertEqual(code, 0, out)
        snap = (self.root / "manuscript" / "status" / "ep-003-start.md").read_text(encoding="utf-8")
        self.assertIn("| 6 | Titles: | Deliberate Death, Collector of Secrets |", snap)
        ep = self.root / "manuscript" / "installments" / "ep-003.md"
        ep.write_text("---\nid: ep-003\nstatus: published\n---\nText\n", encoding="utf-8")
        code, out = run(self.root, "snapshot", "lyn-status", str(self.csv), "ep-003", "start")
        self.assertNotEqual(code, 0)
        self.assertIn("published", out)

    def test_stage_skips_identical_baseline(self):
        (self.root / "inbox" / "baselines").mkdir(parents=True)
        (self.root / "inbox" / "baselines" / "Notes.md").write_text("# A\ntext\n", encoding="utf-8")
        export = self.root / "export.md"
        export.write_bytes(b"# A\r\ntext  \r\n")
        code, out = run(self.root, "stage", "notes", str(export), "--modified", "T1")
        self.assertEqual(code, 1)
        self.assertIn("UNCHANGED", out)
        self.assertEqual(run(self.root, "changed", "notes", "T1")[0], 1)
        self.assertEqual(run(self.root, "changed", "notes", "T2")[0], 0)
        export.write_text("# A\ntext\nmore\n", encoding="utf-8")
        code, out = run(self.root, "stage", "notes", str(export), "--modified", "T2")
        self.assertEqual(code, 0)
        self.assertTrue((self.root / "inbox" / "Notes.md").is_file())


def call(tool: str, **data) -> dict:
    return {"tool_name": f"mcp__claude_ai_Google_{tool}", "tool_input": data}


def verdict(result) -> str:
    return result["hookSpecificOutput"]["permissionDecision"] if result else "allow"


class GoogleGuardTests(unittest.TestCase):
    def setUp(self):
        self.root = make_workspace()
        (self.root / "external").mkdir()
        registry = json.loads(json.dumps(REGISTRY))
        registry["documents"].append({"id": "secret", "title": "S", "kind": "doc", "file_id": "doc-none", "access": "none"})
        registry["documents"].append({"id": "draft", "title": "D", "kind": "doc", "file_id": "doc-rw", "access": "read-write", "edit_mode": "suggest"})
        (self.root / "external" / "documents.json").write_text(json.dumps(registry), encoding="utf-8")

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)

    def decide(self, payload):
        return verdict(G.decide(payload, self.root))

    def test_reads(self):
        self.assertEqual(self.decide(call("Sheets__get_values", spreadsheetId=SHEET_ID, range="Status!A1:H30")), "allow")
        self.assertEqual(self.decide(call("Drive__read_file_content", fileId="unregistered")), "allow")
        self.assertEqual(self.decide(call("Docs__read_doc", documentId="doc-none")), "deny")

    def test_sheet_writes_limited_to_registered_cells(self):
        self.assertEqual(self.decide(call("Sheets__update_values", spreadsheetId=SHEET_ID, range="Status!B6", values=[["A, B"]])), "allow")
        self.assertEqual(self.decide(call("Sheets__update_values", spreadsheetId=SHEET_ID, range="Status!B14", values=[[9]])), "deny")
        self.assertEqual(self.decide(call("Sheets__update_values", spreadsheetId=SHEET_ID, range="Status!B6", values=[["=1+1"]])), "deny")
        self.assertEqual(self.decide(call("Sheets__update_formulas", spreadsheetId=SHEET_ID, range="Status!B6", formulas=[["=1"]])), "deny")
        self.assertEqual(self.decide(call("Sheets__append_values", spreadsheetId=SHEET_ID, range="Status!B6", values=[["x"]])), "deny")
        self.assertEqual(self.decide(call("Sheets__update_spreadsheet", spreadsheetId=SHEET_ID, requests=[])), "deny")
        self.assertEqual(self.decide(call("Sheets__batch_clear_values", spreadsheetId=SHEET_ID, ranges=["Status!B3", "Status!F14"])), "deny")

    def test_unregistered_and_read_only_writes_denied(self):
        self.assertEqual(self.decide(call("Sheets__update_values", spreadsheetId="other", range="Status!B6", values=[["x"]])), "deny")
        self.assertEqual(self.decide(call("Docs__update_doc", documentId=DOC_ID, requests=[], writeControl={"writeMode": "SUGGEST"})), "deny")
        self.assertEqual(self.decide(call("Drive__trash_file", fileId=SHEET_ID)), "deny")

    def test_doc_edits_must_be_suggestions(self):
        self.assertEqual(self.decide(call("Docs__update_doc", documentId="doc-rw", requests=[])), "deny")
        self.assertEqual(self.decide(call("Docs__update_doc", documentId="doc-rw", requests=[], writeControl={"writeMode": "SUGGEST"})), "allow")

    def test_create_asks_and_other_tools_ignored(self):
        self.assertEqual(self.decide(call("Drive__create_file", title="x")), "ask")
        self.assertEqual(verdict(G.decide({"tool_name": "Edit", "tool_input": {}}, self.root)), "allow")


if __name__ == "__main__":
    unittest.main()
