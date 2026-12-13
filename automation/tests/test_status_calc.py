"""Tests for automation/status_calc.py (character status computed like the linked character sheet)."""

from __future__ import annotations

import contextlib
import io
import json
import shutil
import sys
import unittest
import zipfile
from pathlib import Path
from xml.sax.saxutils import escape

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
import canon_guard as CG  # noqa: E402
import external_docs as X  # noqa: E402
import lore_tool  # noqa: E402
import status_calc as S  # noqa: E402
from test_lore_tool import add_character, make_workspace  # noqa: E402

TABS = {
    "Titles": [
        ["Title", "Description", "Limited", "Bonus"],
        ["Deliberate Death", "", "", "Wisdom +5, Vitality +5"],
        ["Chosen", "", "", "All Stats +5"],
        ["Adventurer", "", "", "Strength +1, Endurance +1, Intelligence +1"],
        ["Apex Hunter", "", "", "Effect of Attributes +10%"],
        ["Runebinder", "", "", "Base Attributes +50"],
        ["Scholar of the Blood", "", "", "Intelligence +10, +10% Growth Rate of [Blood] skills"],
        ["Giantsbane", "", "", "All Stats +1"],
    ],
    "Classes": [
        ["Class", "Grade", "Rarity", "Bonus", "Level"],
        ["Sanguine Magus", "F", "Rare", "Intelligence +10, Intelligence +10%, Vitality +5, Vitality +5%", "+3 Intelligence, +1 Vitality, +1 Wisdom, +1 Free Point"],
    ],
    "Races": [
        ["Race", "Grade", "Attribute Cap", "Lifespan", "Bonus"],
        ["Vampire(Cainite)", "F", "200", "Indefinite", "+10% Efficacy of [Blood] skills"],
        ["", "E", "2650", "Indefinite", "+20% Efficacy of [Blood] skills"],
        ["Human", "F", "175", "75-100"],
    ],
    "Dao": [
        ["Dao", "Stage", "Proficiency", "Bonus"],
        ["Inscription", "Seed", "Early", "Intelligence +10, Dexterity +5"],
        ["", "", "Middle", "Intelligence +25, Dexterity +5"],
    ],
    "Cultivation": [
        ["Cultivation Manual", "Grade", "Bonus", "", "Body Tempering", "Stage", "Bonus"],
        ["F-Grade Cultivation Manual", "F", "All Stats +2%, Cosmic Energy Absorbtion +5%", "", "Iron Skin", "First", "Endurance +4"],
        ["", "", "", "", "", "Second", "Endurance +9"],
    ],
    "Treasures": [
        ["Treasure", "Quality", "Bonus"],
        ["Fruit of Vitality", "Poor", "Vitality +3"],
        ["", "Average", "Vitality +4"],
        ["", "Good", "Vitality +5"],
        ["Odd Pebble", "Poor", "Luck +1"],
    ],
}
CATALOG = {"doc": "lyn-status", "tabs": TABS, "settings": {"class_level": 25, "limited_slots": 2,
                                                         "default_attribute_cap": "175, 2500"}}

REGISTRY = {
    "documents": [{
        "id": "lyn-status", "title": "Sheet", "kind": "sheet", "file_id": "x", "access": "read-write", "csv_tab": "Status",
        "write_ranges": ["Status!B2:B12"],
        "fields": {"Level": {"cell": "Status!B2"}, "Class": {"cell": "Status!B3"}, "Race": {"cell": "Status!B4"},
                   "Titles": {"cell": "Status!B6", "list": ", "}},
        "catalog": {
            "tabs": ["Titles", "Classes", "Races", "Dao", "Cultivation"],
            "settings": {"class_level": "'Bonus Breakdown'!I14", "limited_slots": "'Bonus Breakdown'!I16"},
            "parity": {"base": "Status!B14:B20", "point_buy": "Status!C14:C19", "total": "Status!F14:F20",
                       "effective": "Status!H14:H20", "free_points": "Status!B22", "attribute_cap": "Status!B25",
                       "lifespan": "Status!B26", "other": "Status!B27:B40"},
        },
    }]
}

INPUTS = """
## Status inputs

| Field | Value |
| --- | --- |
| Level | {level} |
| Class | Sanguine Magus |
| Race | [F] Human |
| Titles | {titles} |
| Limited Titles | |
| Dao | Seed of Inscription (Middle) |
| Cultivation Manual | [F] F-Grade Cultivation Manual |
| Base | STR 3, DEX 5, END 4, VIT 4, INT 9, WIS 8, LCK 5 |
| Point Buy | auto |
| Build | INT 3, WIS 1 |
| Known by | evelyn-roth: Level, Race (ep-004 s02, Eye of Insight) |

## History

Text after.
"""


def run(root: Path, *argv: str) -> tuple[int, str]:
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
        code = S.main(["--root", str(root), *argv])
    return code, out.getvalue()


def write_xlsx(path: Path, tabs: dict[str, list[list[str]]], formulas: dict[str, dict[str, str]] | None = None) -> None:
    """A minimal .xlsx: inline strings, numbers as numbers; `formulas` ({tab: {cell: formula}}) add <f> elements."""
    formulas = formulas or {}
    with zipfile.ZipFile(path, "w") as z:
        sheets, rels = [], []
        for n, (name, rows) in enumerate(tabs.items(), 1):
            xml_rows = []
            for r, row in enumerate(rows, 1):
                cells = []
                for c, value in enumerate(row, 1):
                    ref = f"{X.col_letters(c)}{r}"
                    f = formulas.get(name, {}).get(ref)
                    if value == "" and f is None:
                        continue
                    if f is not None:
                        cells.append(f'<c r="{ref}" t="str"><f>{escape(f)}</f><v>{escape(str(value))}</v></c>')
                    elif X.NUMBER_RE.match(str(value)):
                        cells.append(f'<c r="{ref}"><v>{value}</v></c>')
                    else:
                        cells.append(f'<c r="{ref}" t="inlineStr"><is><t>{escape(str(value))}</t></is></c>')
                xml_rows.append(f'<row r="{r}">{"".join(cells)}</row>')
            z.writestr(f"xl/worksheets/sheet{n}.xml",
                       '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData>'
                       + "".join(xml_rows) + "</sheetData></worksheet>")
            sheets.append(f'<sheet name="{escape(name)}" sheetId="{n}" r:id="rId{n}"/>')
            rels.append(f'<Relationship Id="rId{n}" Type="worksheet" Target="worksheets/sheet{n}.xml"/>')
        z.writestr("xl/workbook.xml",
                   '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
                   'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets>'
                   + "".join(sheets) + "</sheets></workbook>")
        z.writestr("xl/_rels/workbook.xml.rels",
                   '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">' + "".join(rels) + "</Relationships>")


class CalculationTests(unittest.TestCase):
    def inputs(self, **extra) -> dict:
        base = {"Level": "30", "Class": "Sanguine Magus", "Race": "[F] Human",
                "Titles": "Chosen, Adventurer, Apex Hunter, Runebinder",
                "Dao": "Seed of Inscription (Middle)", "Cultivation Manual": "[F] F-Grade Cultivation Manual",
                "Base": "", "Point Buy": "auto", "Build": "INT 3, WIS 1"}
        base.update(extra)
        return base

    def test_full_build(self):
        r = S.compute(CATALOG, self.inputs())
        # flat: All Stats 5 + Base Attributes 50 (every stat but Luck, like All Attributes) + per-stat sources
        self.assertEqual(r.flat["Strength"], 56)
        self.assertEqual(r.flat["Intelligence"], 5 + 1 + 50 + 10 + 15 + 25)  # class level x5 = +15
        self.assertEqual(r.flat["Luck"], 5)
        self.assertEqual(r.pct["Intelligence"], 12)
        self.assertEqual(r.pct["Luck"], 2)
        self.assertEqual(r.effect["Luck"], 10)
        self.assertEqual(r.earned, 2 * 30 + 5)  # +1 Free Point per class level
        # INT stops at the cap of 175, the rest goes to WIS
        self.assertEqual(r.point_buy["Intelligence"], 46)
        self.assertEqual(r.point_buy["Wisdom"], 19)
        self.assertEqual(r.free_points, 0)
        self.assertEqual(r.total["Intelligence"], 175)
        self.assertAlmostEqual(r.total["Wisdom"], (5 + 19 + 60) * 1.02)
        self.assertAlmostEqual(r.effective["Intelligence"], 192.5)
        self.assertAlmostEqual(r.total["Luck"], 10.2)
        self.assertEqual(r.cap, 175)
        self.assertEqual(r.lifespan, "75-100")
        self.assertEqual(r.other, ["+5% Cosmic Energy Absorbtion"])

    def test_treasures_default_to_average_quality(self):
        r = S.compute(CATALOG, {"Treasures": "Fruit of Vitality, [Good] Fruit of Vitality, Odd Pebble [Poor], Odd Pebble, Rock",
                                "Point Buy": "STR 0"})
        self.assertEqual(r.flat["Vitality"], 4 + 5)
        self.assertEqual(r.flat["Luck"], 2)  # no Average row: the first row of the treasure
        self.assertEqual(r.not_found, ["Treasure 'Rock' (not listed on Treasures sheet)"])
        self.assertEqual({b.type for b in r.bonuses}, {"Treasure"})

    def test_default_attribute_cap_by_grade(self):
        cat = {**CATALOG, "tabs": {**TABS, "Races": TABS["Races"] + [["Ghoul", "E", "", "", ""]]}}
        self.assertEqual(S.compute(cat, {"Point Buy": "STR 0"}).cap, 175)  # no race: grade F
        self.assertEqual(S.compute(cat, {"Race": "[E] Ghoul", "Point Buy": "STR 0"}).cap, 2500)
        self.assertEqual(S.compute(cat, {"Race": "[D] Nobody", "Point Buy": "STR 0"}).cap, None)  # no default for D
        self.assertEqual(S.compute(cat, {"Race": "[F] Human", "Point Buy": "STR 0"}).cap, 175)

    def test_base_attributes_skip_luck_and_effect_of_base_attributes_is_other(self):
        r = S.compute(CATALOG, {"Titles": "Runebinder", "Point Buy": "STR 0"})
        self.assertEqual(r.flat["Wisdom"], 50)
        self.assertEqual(r.flat["Luck"], 0)
        b = S.Bonus("x", "Title", "Effect of Base Attributes +10%")
        S.classify(b, 0)
        self.assertEqual(b.kind, "Other")  # the sheet's efficacy pattern has no "Base Attributes"

    def test_luck_is_never_capped_and_never_bought(self):
        r = S.compute(CATALOG, self.inputs(Build="LCK 5, STR 1", Base="LCK 500"))
        self.assertEqual(r.point_buy["Luck"], 0)
        self.assertGreater(r.total["Luck"], 175)
        self.assertTrue(any("Luck cannot be bought" in w for w in r.warnings))

    def test_dao_without_proficiency_takes_first_row(self):
        r = S.compute(CATALOG, {"Dao": "Seed of Inscription", "Body Tempering": "Iron Skin [Second]", "Point Buy": "STR 0"})
        self.assertEqual(r.flat["Intelligence"], 10)
        self.assertEqual(r.flat["Endurance"], 9)

    def test_lists_ignore_dashes_and_limited_slots(self):
        r = S.compute(CATALOG, {"Class": "—", "Titles": "-", "Limited Titles": "Chosen, Giantsbane, Adventurer", "Point Buy": "STR 0"})
        self.assertEqual(r.flat["Strength"], 6)  # Chosen + Giantsbane; Adventurer is past the 2 slots
        self.assertTrue(any("only 2 slots" in w for w in r.warnings))

    def test_not_found_and_overspent(self):
        r = S.compute(CATALOG, {"Level": "1", "Titles": "Made Up", "Point Buy": "INT 5"})
        self.assertEqual(r.not_found, ["Title 'Made Up' (not listed on Titles sheet)"])
        self.assertEqual(r.free_points, -3)
        self.assertTrue(any("more free points than earned" in w for w in r.warnings))

    def test_default_weights_follow_base(self):
        r = S.compute(CATALOG, {"Level": "10", "Base": "STR 3, INT 9, WIS 7"})
        self.assertEqual(sum(r.point_buy.values()), 20)
        self.assertGreater(r.point_buy["Intelligence"], r.point_buy["Wisdom"])
        self.assertEqual(r.point_buy["Strength"], 0)


class FileTests(unittest.TestCase):
    def setUp(self):
        self.root = make_workspace()
        (self.root / "external" / "state").mkdir(parents=True)
        (self.root / "external" / "documents.json").write_text(json.dumps(REGISTRY), encoding="utf-8")
        (self.root / "external" / "state" / "lyn-status-catalog.json").write_text(json.dumps(CATALOG), encoding="utf-8")
        (self.root / "ledgers" / "status-changes.md").write_text("# Status changes\n\n## Entries\n\n", encoding="utf-8")
        add_character(self.root, "evelyn-roth", "Evelyn Roth", "[Lyn]")
        self.npc = add_character(self.root, "thea-marshall", "Thea Marshall", "[Thea]")
        with self.npc.open("a", encoding="utf-8") as fh:
            fh.write(INPUTS.format(level=30, titles="Chosen, Adventurer"))

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)

    def text(self) -> str:
        return self.npc.read_text(encoding="utf-8")

    def test_render_is_idempotent_and_check_detects_stale(self):
        code, out = run(self.root, "render")
        self.assertEqual(code, 0, out)
        self.assertIn("RENDERED", out)
        text = self.text()
        self.assertIn("## Status\n\n" + S.MARKER, text)
        self.assertIn("Known by: evelyn-roth: Level, Race (ep-004 s02, Eye of Insight)", text)
        self.assertLess(text.index("## Status inputs"), text.index("## Status\n"))
        self.assertLess(text.index("## Status\n"), text.index("## History"))
        self.assertEqual(run(self.root, "render", "--check")[0], 0)
        run(self.root, "render")
        self.assertEqual(self.text(), text)
        self.npc.write_text(text.replace("| Level | 30 |", "| Level | 31 |"), encoding="utf-8")
        code, out = run(self.root, "render", "--check")
        self.assertEqual(code, 1)
        self.assertIn("STALE", out)
        # the lore check still passes with both sections present
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(lore_tool.main(["--root", str(self.root), "check"]), 0, out.getvalue())

    def test_unknown_known_by_is_flagged(self):
        self.npc.write_text(self.text().replace("evelyn-roth:", "nobody-here:"), encoding="utf-8")
        _, out = run(self.root, "render")
        self.assertIn("unknown character 'nobody-here'", out)

    def test_guard_protects_generated_section(self):
        run(self.root, "render")
        text = self.text()
        total_line = next(l for l in text.splitlines() if l.startswith("| Total"))
        hand = {"tool_name": "Edit", "tool_input": {"file_path": str(self.npc), "old_string": total_line, "new_string": total_line + " x"}}
        self.assertEqual(CG.decide(hand, self.root)["hookSpecificOutput"]["permissionDecision"], "deny")
        inputs = {"tool_name": "Edit", "tool_input": {"file_path": str(self.npc), "old_string": "| Level | 30 |", "new_string": "| Level | 31 |"}}
        self.assertIsNone(CG.decide(inputs, self.root))

    def test_apply_ledger_entries(self):
        with (self.root / "ledgers" / "status-changes.md").open("a", encoding="utf-8") as fh:
            fh.write("- SC-001 | ep-004 s02 | char:thea-marshall | Titles | add Giantsbane | pending\n")
            fh.write("- SC-002 | ep-004 s03 | char:thea-marshall | Level | increase 2 | pending\n")
        code, out = X.validate(self.root), None
        self.assertEqual(code, [])
        code, out = run(self.root, "apply")
        self.assertEqual(code, 0, out)
        text = self.text()
        self.assertIn("| Titles | Chosen, Adventurer, Giantsbane |", text)
        self.assertIn("| Level | 32 |", text)
        self.assertIn("**Level** 32", text)
        ledger = (self.root / "ledgers" / "status-changes.md").read_text(encoding="utf-8")
        self.assertEqual(ledger.count(f"applied {X.today()}"), 2)

    def test_apply_refuses_too_many_limited_titles(self):
        with (self.root / "ledgers" / "status-changes.md").open("a", encoding="utf-8") as fh:
            fh.write("- SC-001 | - | char:thea-marshall | Limited Titles | set Chosen, Giantsbane, Adventurer | pending\n")
        code, out = run(self.root, "apply")
        self.assertEqual(code, 3, out)
        self.assertIn("| Limited Titles | |", self.text())

    def test_ledger_validation(self):
        with (self.root / "ledgers" / "status-changes.md").open("a", encoding="utf-8") as fh:
            fh.write("- SC-001 | - | char:thea-marshall | Strength | set 5 | pending\n")
            fh.write("- SC-002 | - | char:evelyn-roth | Titles | add Chosen | pending\n")
        errors = "\n".join(X.validate(self.root))
        self.assertIn("unknown field 'Strength'", errors)
        self.assertIn("no '## Status inputs' table", errors)

    def lyn_sheet(self):
        lyn = {"Level": "1", "Race": "[F] Vampire(Cainite)", "Titles": "Deliberate Death, Scholar of the Blood",
               "Base": "STR 5, DEX 7, END 5, VIT 5, INT 11, WIS 10, LCK 6", "Point Buy": "STR 0, INT 1"}
        res = S.compute(CATALOG, lyn)
        status = [[""] * 8 for _ in range(30)]
        status[1][1], status[3][1], status[5][1] = "1", "[F] Vampire(Cainite)", "Deliberate Death, Scholar of the Blood"
        for i, s in enumerate(S.STATS):
            status[13 + i][1] = X.format_number(res.base[s])
            status[13 + i][2] = "1" if s == "Intelligence" else ("0" if s != "Luck" else "—")
            status[13 + i][5] = repr(res.total[s])
            status[13 + i][7] = repr(res.effective[s])
        status[21][1] = X.format_number(res.free_points)
        status[24][1], status[25][1] = "200", "Indefinite"
        for i, o in enumerate(res.other):
            status[26 + i][1] = o
        bb = [[""] * 9 for _ in range(16)]
        bb[13][8], bb[15][8] = "25", "2"
        return status, bb

    def test_catalog_and_parity_from_xlsx(self):
        status, bb = self.lyn_sheet()
        xlsx = self.root / "sheet.xlsx"
        write_xlsx(xlsx, {"Status": status, **TABS, "Bonus Breakdown": bb})
        code, out = run(self.root, "catalog", "lyn-status", str(xlsx))
        self.assertEqual(code, 0, out)
        self.assertIn("PARITY OK", out)
        saved = json.loads((self.root / "external" / "state" / "lyn-status-catalog.json").read_text(encoding="utf-8"))
        self.assertEqual(saved["settings"], {"class_level": 25, "limited_slots": 2})
        self.assertEqual(saved["tabs"]["Dao"][2][2], "Middle")
        self.assertIn("UNCHANGED", run(self.root, "catalog", "lyn-status", str(xlsx))[1])
        status[17][5] = "999"
        write_xlsx(xlsx, {"Status": status, **TABS, "Bonus Breakdown": bb})
        code, out = run(self.root, "parity", "lyn-status", str(xlsx))
        self.assertEqual(code, 1)
        self.assertIn("Total Intelligence", out)


    def test_formula_changes_call_for_a_rebuild(self):
        status, bb = self.lyn_sheet()
        xlsx = self.root / "sheet.xlsx"
        formulas = {"Status": {"F14": "(B14+C14)*1", "B22": "SUM(C14:C19)"}, "Bonus Breakdown": {"I16": "1+1"}}
        write_xlsx(xlsx, {"Status": status, **TABS, "Bonus Breakdown": bb}, formulas)
        code, out = run(self.root, "catalog", "lyn-status", str(xlsx))
        self.assertEqual(code, 0, out)
        self.assertIn("FORMULAS BASELINE SAVED", out)
        base = json.loads((self.root / "external" / "state" / "lyn-status-formulas.json").read_text(encoding="utf-8"))
        self.assertEqual(base["formulas"]["Status"]["F14"], "=(B14+C14)*1")
        self.assertIn("FORMULAS UNCHANGED", run(self.root, "catalog", "lyn-status", str(xlsx))[1])

        # Entries (data rows, input values) are not calculation changes.
        tabs = {**TABS, "Titles": TABS["Titles"] + [["Newcomer", "", "", "Luck +1"]]}
        write_xlsx(xlsx, {"Status": status, **tabs, "Bonus Breakdown": bb}, formulas)
        code, out = run(self.root, "catalog", "lyn-status", str(xlsx))
        self.assertEqual(code, 0, out)
        self.assertIn("CATALOGUE UPDATED", out)
        self.assertIn("FORMULAS UNCHANGED", out)

        # A changed formula, a new one and a moved bonus column all call for a rebuild (exit 4).
        changed = {"Status": {"F14": "(B14+C14)*2", "B22": "SUM(C14:C19)", "G14": "F14"}, "Bonus Breakdown": {"I16": "1+1"}}
        tabs["Classes"] = [["Class", "Level", "Bonus"]] + TABS["Classes"][1:]
        write_xlsx(xlsx, {"Status": status, **tabs, "Bonus Breakdown": bb}, changed)
        code, out = run(self.root, "catalog", "lyn-status", str(xlsx))
        self.assertEqual(code, 4, out)
        self.assertIn("FORMULAS CHANGED", out)
        self.assertIn("CHANGED  'Status'!F14: =(B14+C14)*1  ->  =(B14+C14)*2", out)
        self.assertIn("ADDED    'Status'!G14: =F14", out)
        self.assertIn("HEADERS  Classes", out)
        self.assertNotIn("B22", out)
        code, out = run(self.root, "formulas", "lyn-status")
        self.assertEqual(code, 1)
        self.assertIn("'Status'!F14", out)
        self.assertIn("formulas changed", run(self.root, "render")[1])
        self.assertEqual(run(self.root, "catalog", "lyn-status", str(xlsx))[0], 4)  # stays pending until accepted

        # Accepting needs parity; once the script matches, the new formulas become the baseline.
        status[17][5] = "999"
        write_xlsx(xlsx, {"Status": status, **tabs, "Bonus Breakdown": bb}, changed)
        code, out = run(self.root, "accept-formulas", "lyn-status", str(xlsx))
        self.assertEqual(code, 1, out)
        self.assertIn("NOT ACCEPTED", out)
        status, bb = self.lyn_sheet()
        write_xlsx(xlsx, {"Status": status, **tabs, "Bonus Breakdown": bb}, changed)
        code, out = run(self.root, "accept-formulas", "lyn-status", str(xlsx))
        self.assertEqual(code, 0, out)
        self.assertIn("FORMULAS ACCEPTED", out)
        self.assertEqual(run(self.root, "formulas", "lyn-status", "--check")[0], 0)
        self.assertEqual(run(self.root, "catalog", "lyn-status", str(xlsx))[0], 0)

    def test_google_cached_results_are_not_calculation(self):
        wrap = lambda inner, cached: '=IFERROR(__xludf.DUMMYFUNCTION("%s"),%s)' % (inner.replace('"', '""'), cached)
        self.assertEqual(S.normalize_formula(wrap('IF(B7="", 0, 1)', "0.0")), '=IF(B7="", 0, 1)')
        # Google splits long formulas into "..."&"..." pieces.
        split = '=IFERROR(__xludf.DUMMYFUNCTION("FILTER(Races"&"!D2:D10, A2:A10=""x"")"),"Indefinite")'
        self.assertEqual(S.normalize_formula(split), '=FILTER(Races!D2:D10, A2:A10="x")')
        self.assertIsNone(S.normalize_formula(wrap('"COMPUTED_VALUE"', '"Chosen"')))
        self.assertEqual(S.normalize_formula("=SUM(C14:C19)"), "=SUM(C14:C19)")
        self.assertEqual(S.normalize_formula('=IFERROR(__xludf.DUMMYFUNCTION(A1),1)'), '=IFERROR(__xludf.DUMMYFUNCTION(A1),1)')

        # A new cached result (an entry changed) is no change; a changed inner formula still is.
        old = {"formulas": {"Status": {"A7": wrap("COUNTA(B7)", "1.0"), "B30": wrap('"COMPUTED_VALUE"', '"a"')}}}
        same = {"formulas": {"Status": {"A7": wrap("COUNTA(B7)", "2.0"), "B31": wrap('"COMPUTED_VALUE"', '"b"')}}}
        self.assertEqual(S.calculation_diff(old, same), [])
        moved = {"formulas": {"Status": {"A7": wrap("COUNTA(B8)", "1.0")}}}
        self.assertEqual(S.calculation_diff(old, moved), ["CHANGED  'Status'!A7: =COUNTA(B7)  ->  =COUNTA(B8)"])

    def test_no_baseline_without_parity(self):
        status, bb = self.lyn_sheet()
        status[17][5] = "999"
        xlsx = self.root / "sheet.xlsx"
        write_xlsx(xlsx, {"Status": status, **TABS, "Bonus Breakdown": bb}, {"Status": {"F14": "1"}})
        code, out = run(self.root, "catalog", "lyn-status", str(xlsx))
        self.assertEqual(code, 1, out)
        self.assertIn("no baseline saved", out)
        self.assertFalse((self.root / "external" / "state" / "lyn-status-formulas.json").exists())


if __name__ == "__main__":
    unittest.main()
