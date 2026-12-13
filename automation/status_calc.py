#!/usr/bin/env python3
"""System status for characters other than the one a linked sheet tracks. See .agents/reference/character-status.md.

The calculation copies the formulas of the linked character sheet (the registry document with a `catalog` key):
the Status tab and its 'Bonus Breakdown' tab. The bonus tables (Titles, Classes, Races, Dao, Cultivation, Treasures)
are read from that sheet and cached; the sheet stays the only copy of them.

  catalog <doc-id> <xlsx> [--no-parity]  cache the bonus tables from an .xlsx export of the sheet, check this script
                                        against the sheet's own Status tab (parity, exit 1), and compare the sheet's
                                        formulas with the ones this script was verified against (exit 4 if they
                                        changed: rebuild the script, see character-status.md)
  parity <doc-id> <xlsx>                only the parity check (exit 1 on any difference)
  formulas [doc-id] [--check]           list calculation changes from the last export not yet reflected in this
                                        script (exit 1 if any)
  accept-formulas <doc-id> <xlsx>       after a rebuild: record the export's formulas as verified (needs parity OK;
                                        --force only with the author's approval)
  render [slug ...] [--check]           write the generated "## Status" section of every opted-in character
                                        (a "## Status inputs" table in lore/characters/<slug>.md); --check only
                                        reports stale sections (exit 1)
  show <slug>                           print the full calculation for one character
  apply [--dry-run]                     apply pending ledger entries whose document is char:<slug> to the inputs,
                                        mark them applied, and render (exit 3 if a limit would be broken)
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import sys
import zipfile
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import lorelib as L  # noqa: E402
import external_docs as X  # noqa: E402

try:
    sys.stdout.reconfigure(encoding="utf-8")
except AttributeError:
    pass

STATS = ["Strength", "Dexterity", "Endurance", "Vitality", "Intelligence", "Wisdom", "Luck"]
ABBR = {"STR": "Strength", "DEX": "Dexterity", "END": "Endurance", "VIT": "Vitality", "INT": "Intelligence", "WIS": "Wisdom", "LCK": "Luck", "LUK": "Luck"}
SHORT = {v: k for k, v in ABBR.items() if k != "LUK"}
BUYABLE = STATS[:6]  # point buy never applies to Luck

INPUTS_HEADING = "## Status inputs"
STATUS_HEADING = "## Status"
MARKER = "<!-- status_calc.py: generated from Status inputs and the cached sheet catalogue. Do not edit; change the inputs and run ./sync-state.sh. -->"
LIST_SEP = ", "
LIST_FIELDS = ["Titles", "Limited Titles", "Dao", "Cultivation Manual", "Body Tempering", "Soul Strengthening", "Heart Cultivation",
               "Treasures"]
SINGLE_FIELDS = ["Level", "Class", "Race", "Alignment", "Nexus Coins", "Base", "Point Buy", "Build"]
INPUT_FIELDS = ["Level", "Class", "Race", "Alignment", "Titles", "Limited Titles", "Dao", "Cultivation Manual",
                "Body Tempering", "Soul Strengthening", "Heart Cultivation", "Treasures", "Base", "Point Buy", "Build",
                "Nexus Coins"]
LEDGER_PREFIX = "char:"

STAT_ALT = "|".join(STATS)
EFFICACY_RE = re.compile(
    r"^([+-]?\s*\d+(\.\d+)?\s*%?\s+)?((effect|efficacy|efficiency|effectiveness)\s+(of|for|to)\s+(the\s+)?"
    r"(" + STAT_ALT + r"|All Stats|All Attributes|Attributes|Stats)|(" + STAT_ALT + r"|All Stats|All Attributes|Attributes|Stats)"
    r"\s+(effect|efficacy|efficiency|effectiveness))\s*([+-]?\s*\d+(\.\d+)?\s*%?)?$",
    re.I,
)
EFFICACY_STAT_RE = re.compile(r"(All Stats|All Attributes|Attributes|Stats|" + STAT_ALT + r")", re.I)
STAT_PAT = STAT_ALT + "|All Stats|All Attributes|Base Attributes|Effect of Attributes"  # 'Bonus Breakdown'!I12
STAT_ONLY_RE = re.compile(r"^([+-]?\s*\d+(\.\d+)?\s*%?\s+)?(" + STAT_PAT + r")\s*([+-]?\s*\d+(\.\d+)?\s*%?)?$", re.I)
STAT_EXTRACT_RE = re.compile(r"(" + STAT_PAT + r")", re.I)
NUMBER_IN_RE = re.compile(r"[+-]?\s*\d+(?:\.\d+)?")
NUMBER_STRIP_RE = re.compile(r"[+-]?\s*\d+(?:\.\d+)?\s*%?")
EMPTY_RE = re.compile(r"^([—–-]+|none|n/a)?$", re.I)
CANON = {s.lower(): s for s in STATS + ["All Stats", "All Attributes", "Base Attributes"]}
GRADES = ["F", "E", "D", "C", "B", "A", "S", "SS", "SSS"]  # order of the default attribute caps


# --------------------------------------------------------------------------- xlsx

NS = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
REL_NS = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"


def _ref_to_rc(ref: str) -> tuple[int, int]:
    m = re.match(r"([A-Z]+)(\d+)", ref)
    return int(m.group(2)), X.col_number(m.group(1))


def _number_text(raw: str) -> str:
    try:
        value = float(raw)
    except ValueError:
        return raw
    return X.format_number(value) if math.isfinite(value) else raw


def read_xlsx(path: Path) -> dict[str, list[list[str]]]:
    """Every tab of an .xlsx export as rows of display-neutral strings (cached formula values)."""
    with zipfile.ZipFile(path) as z:
        shared: list[str] = []
        if "xl/sharedStrings.xml" in z.namelist():
            for si in ET.fromstring(z.read("xl/sharedStrings.xml")).findall("m:si", NS):
                shared.append("".join(t.text or "" for t in si.iter("{%s}t" % NS["m"])))
        rels = {r.get("Id"): r.get("Target") for r in ET.fromstring(z.read("xl/_rels/workbook.xml.rels"))}
        tabs: dict[str, list[list[str]]] = {}
        for sheet in ET.fromstring(z.read("xl/workbook.xml")).find("m:sheets", NS):
            target = rels[sheet.get(REL_NS)].lstrip("/")
            target = target if target.startswith("xl/") else "xl/" + target
            cells: dict[tuple[int, int], str] = {}
            for c in ET.fromstring(z.read(target)).iter("{%s}c" % NS["m"]):
                kind = c.get("t", "n")
                v = c.find("m:v", NS)
                if kind == "inlineStr":
                    text = "".join(t.text or "" for t in c.iter("{%s}t" % NS["m"]))
                elif v is None or v.text is None:
                    continue
                elif kind == "s":
                    text = shared[int(v.text)]
                elif kind == "b":
                    text = "TRUE" if v.text == "1" else "FALSE"
                elif kind in ("str", "e"):
                    text = v.text
                else:
                    text = _number_text(v.text)
                cells[_ref_to_rc(c.get("r"))] = text
            rows: list[list[str]] = []
            if cells:
                height = max(r for r, _ in cells)
                width = max(c for _, c in cells)
                rows = [[cells.get((r, c), "") for c in range(1, width + 1)] for r in range(1, height + 1)]
            tabs[sheet.get("name")] = rows
    return tabs


DUMMY_PREFIX = "=IFERROR(__xludf.DUMMYFUNCTION("


def normalize_formula(text: str) -> str | None:
    """Google's .xlsx export wraps formulas Excel lacks as =IFERROR(__xludf.DUMMYFUNCTION("<formula>"),<cached value>).
    The cached value is a result, not calculation, so keep only the inner formula. The cells an array formula spills
    into export as DUMMYFUNCTION(<"COMPUTED_VALUE" as a string literal>) and hold nothing but a result: None drops them."""
    if not text.startswith(DUMMY_PREFIX):
        return text
    s, i, parts = text, len(DUMMY_PREFIX), []
    while i < len(s) and s[i] == '"':
        j, buf = i + 1, []
        while j < len(s):
            if s[j] == '"':
                if s.startswith('""', j):
                    buf.append('"')
                    j += 2
                    continue
                break
            buf.append(s[j])
            j += 1
        parts.append("".join(buf))
        i = j + 1
        if s.startswith("&", i):
            i += 1
            continue
        break
    if not parts or not s.startswith("),", i):
        return text  # not the shape Google exports: compare it verbatim
    inner = "".join(parts)
    return None if inner == '"COMPUTED_VALUE"' else "=" + inner


def normalize_formulas(formulas: dict[str, dict[str, str]]) -> dict[str, dict[str, str]]:
    out: dict[str, dict[str, str]] = {}
    for tab, cells in formulas.items():
        kept = {}
        for cell, text in cells.items():
            norm = normalize_formula(text)
            if norm is not None:
                kept[cell] = norm
        if kept:
            out[tab] = kept
    return out


def read_formulas(path: Path) -> dict[str, dict[str, str]]:
    """Every formula of an .xlsx export: {tab: {cell: '=formula'}}. Shared and array formulas keep their group.
    Google's cached results are stripped (normalize_formula)."""
    with zipfile.ZipFile(path) as z:
        rels = {r.get("Id"): r.get("Target") for r in ET.fromstring(z.read("xl/_rels/workbook.xml.rels"))}
        out: dict[str, dict[str, str]] = {}
        for sheet in ET.fromstring(z.read("xl/workbook.xml")).find("m:sheets", NS):
            target = rels[sheet.get(REL_NS)].lstrip("/")
            target = target if target.startswith("xl/") else "xl/" + target
            cells: dict[str, str] = {}
            for c in ET.fromstring(z.read(target)).iter("{%s}c" % NS["m"]):
                f = c.find("m:f", NS)
                if f is None:
                    continue
                text = "=" + (f.text or "").strip() if (f.text or "").strip() else ""
                kind = f.get("t", "")
                if kind == "shared":
                    text = f"{text} (shared #{f.get('si')}{' over ' + f.get('ref') if f.get('ref') else ''})".strip()
                elif kind == "array":
                    text = f"{text} (array {f.get('ref', '')})"
                cells[c.get("r")] = text
            if cells:
                out[sheet.get("name")] = cells
    return normalize_formulas(out)


def tab_cell(tabs: dict, ref: str) -> str:
    rect = X.parse_a1(ref)
    rows = tabs.get(rect.sheet, [])
    return X.cell_value(rows, f"{X.col_letters(int(rect.c1))}{int(rect.r1)}")


def tab_column(tabs: dict, ref: str) -> list[str]:
    """Values of a one-column range such as Status!B14:B20."""
    rect = X.parse_a1(ref)
    rows = tabs.get(rect.sheet, [])
    col = X.col_letters(int(rect.c1))
    return [X.cell_value(rows, f"{col}{r}") for r in range(int(rect.r1), int(rect.r2) + 1)]


# --------------------------------------------------------------------------- catalogue

def catalog_doc(root: Path, doc_id: str | None = None) -> dict | None:
    for d in X.load_registry(root):
        if d.get("catalog") and (doc_id is None or d.get("id") == doc_id):
            return d
    return None


def catalog_path(root: Path, doc_id: str) -> Path:
    return root / X.STATE_DIR / f"{doc_id}-catalog.json"


def load_catalog(root: Path) -> dict | None:
    doc = catalog_doc(root)
    if not doc:
        return None
    path = catalog_path(root, doc["id"])
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None


def build_catalog(doc: dict, tabs: dict, source: Path) -> dict:
    spec = doc["catalog"]
    missing = [t for t in spec.get("tabs", []) if t not in tabs]
    if missing:
        raise SystemExit(f"ERROR: the export lacks tab(s) {missing}; found {sorted(tabs)}")
    settings = {}
    for key, ref in spec.get("settings", {}).items():
        raw = tab_cell(tabs, ref)
        if X.NUMBER_RE.match(raw):
            num = X.to_number(raw)
            settings[key] = int(num) if num == int(num) else num
        else:
            settings[key] = raw
    return {
        "doc": doc["id"],
        "saved_at": X.now(),
        "source_sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
        "tabs": {t: tabs[t] for t in spec.get("tabs", [])},
        "settings": settings,
        "calculation": calculation_of(doc, tabs, read_formulas(source)),
    }


# --------------------------------------------------------------------------- calculation fingerprint
# What on the sheet decides how stats are calculated, as opposed to the entries the calculation reads: every formula
# in the workbook, plus the header row of each bonus tab (this script reads those tabs by column position). Data rows
# and input cells are not part of it. When it differs from the baseline this script was last verified against, the
# script has to be rebuilt (.agents/reference/character-status.md > Rebuilding the script).

def calculation_of(doc: dict, tabs: dict, formulas: dict) -> dict:
    layout = {t: (tabs[t][0] if tabs.get(t) else []) for t in doc["catalog"].get("tabs", [])}
    return {"formulas": formulas, "layout": layout}


def baseline_path(root: Path, doc_id: str) -> Path:
    return root / X.STATE_DIR / f"{doc_id}-formulas.json"


def load_baseline(root: Path, doc_id: str) -> dict | None:
    path = baseline_path(root, doc_id)
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None


def save_baseline(root: Path, doc_id: str, calculation: dict, source_sha256: str) -> Path:
    path = baseline_path(root, doc_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    data = {"doc": doc_id, "accepted_at": X.now(), "source_sha256": source_sha256, **calculation}
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    return path


def calculation_diff(old: dict, new: dict) -> list[str]:
    """Readable differences between two calculation fingerprints (formulas cell by cell, then bonus tab headers)."""
    lines = []
    # Baselines saved before normalize_formula existed still hold Google's cached results.
    of, nf = normalize_formulas(old.get("formulas", {})), normalize_formulas(new.get("formulas", {}))
    for tab in sorted(set(of) | set(nf), key=lambda t: (t not in nf, t)):
        a, b = of.get(tab, {}), nf.get(tab, {})
        if tab not in of:
            lines.append(f"NEW TAB  '{tab}' ({len(b)} formulas)")
        elif tab not in nf:
            lines.append(f"GONE TAB '{tab}' (had {len(a)} formulas)")
        cells = sorted(set(a) | set(b), key=lambda r: _ref_to_rc(r))
        for cell in cells:
            if a.get(cell) == b.get(cell):
                continue
            where = f"'{tab}'!{cell}"
            if cell not in a:
                lines.append(f"ADDED    {where}: {b[cell]}")
            elif cell not in b:
                lines.append(f"REMOVED  {where}: {a[cell]}")
            else:
                lines.append(f"CHANGED  {where}: {a[cell]}  ->  {b[cell]}")
    ol, nl = old.get("layout", {}), new.get("layout", {})
    for tab in sorted(set(ol) | set(nl)):
        if ol.get(tab) != nl.get(tab):
            lines.append(f"HEADERS  {tab}: {ol.get(tab)}  ->  {nl.get(tab)}")
    return lines


# --------------------------------------------------------------------------- calculation

def clean(value: str) -> str:
    text = " ".join(str(value or "").split())
    return "" if EMPTY_RE.match(text) else text


def as_list(value: str) -> list[str]:
    if not str(value or "").strip():
        return []
    return [c for c in (clean(p) for p in str(value).split(",")) if c]


def ffill(column: list[str], lower: bool = True) -> list[str]:
    out, last = [], ""
    for x in column:
        t = " ".join(x.split())
        if t:
            last = t.lower() if lower else t
        out.append(last)
    return out


def col(rows: list[list[str]], index: int) -> list[str]:
    """Column `index` (0-based) of the data rows (header row skipped)."""
    return [(r[index] if index < len(r) else "") for r in rows[1:]]


@dataclass
class Bonus:
    source: str
    type: str
    text: str
    stat: str = ""
    kind: str = ""
    amount: float | None = None
    other: str = ""


@dataclass
class Result:
    inputs: dict
    bonuses: list[Bonus]
    base: dict
    point_buy: dict
    flat: dict
    pct: dict
    effect: dict
    total: dict
    effective: dict
    cap: float | None
    lifespan: str
    earned: float
    free_points: float
    other: list[str]
    not_found: list[str]
    warnings: list[str] = field(default_factory=list)
    auto: bool = False
    weights: dict = field(default_factory=dict)


def lookup_race(cat: dict, race: str) -> tuple[str, str, str]:
    """(bonus, cap, lifespan) for '[F] Vampire(Cainite)'."""
    rows = cat["tabs"]["Races"]
    m = re.match(r"^\[([^\]]*)\]", race)
    grade = m.group(1).strip().lower() if m else ""
    name = re.sub(r"^\[[^\]]*\]", "", race).strip().lower()
    names, grades = ffill(col(rows, 0)), [" ".join(g.split()).lower() for g in col(rows, 1)]
    hits = [i for i in range(len(names)) if names[i] == name and grades[i] == grade]
    if not hits:
        return "(not listed on Races sheet)", "", ""
    bonus = ", ".join(b for b in (col(rows, 4)[i].strip() for i in hits) if b)
    return bonus, col(rows, 2)[hits[0]].strip(), col(rows, 3)[hits[0]].strip()


def lookup_exact(rows: list[list[str]], key: str, value_index: int, missing: str | None) -> str:
    for r in rows[1:]:
        if r and r[0].strip().lower() == key.lower():
            return r[value_index].strip() if value_index < len(r) else ""
    return missing if missing is not None else ""


def lookup_dao(cat: dict, entry: str) -> str:
    rows = cat["tabs"]["Dao"]
    nm = re.sub(r"\s*\([^)]*\)\s*$", "", entry).strip()
    pm = re.search(r"\(([^)]*)\)", entry)
    prof = pm.group(1).strip().lower() if pm else ""
    sm = re.match(r"^(.*?)\s+of\s+", nm, re.I)
    stage = sm.group(1).strip().lower() if sm else ""
    dm = re.match(r"^.*?\s+of\s+(.*)$", nm, re.I)
    dao = (dm.group(1).strip() if dm else nm).lower()
    names, stages = ffill(col(rows, 0)), ffill(col(rows, 1))
    profs = [p.strip().lower() for p in col(rows, 2)]
    bonuses = col(rows, 3)
    hits = [bonuses[i].strip() for i in range(len(names))
            if names[i] == dao and stages[i] == stage and (prof == "" or profs[i] == prof)]
    if not hits:
        return "(not listed on Dao sheet)"
    return hits[0] if prof == "" else ", ".join(h for h in hits if h)


def lookup_manual(cat: dict, entry: str) -> str:
    rows = cat["tabs"]["Cultivation"]
    gm = re.match(r"^\[([^\]]*)\]", entry)
    grade = gm.group(1).strip().lower() if gm else ""
    name = re.sub(r"^\[[^\]]*\]", "", entry).strip().lower()
    names = ffill(col(rows, 0))
    grades = [g.strip().lower() for g in col(rows, 1)]
    bonuses = col(rows, 2)
    hits = [bonuses[i].strip() for i in range(len(names)) if names[i] == name and (grade == "" or grades[i] == grade)]
    return hits[0] if hits else "(not listed on Cultivation sheet)"


def lookup_staged(cat: dict, entry: str, name_col: int) -> str:
    rows = cat["tabs"]["Cultivation"]
    name = re.sub(r"\s*\[[^\]]*\]\s*$", "", entry).strip().lower()
    sm = re.search(r"\[([^\]]*)\]\s*$", entry)
    stage = sm.group(1).strip().lower() if sm else ""
    names = ffill(col(rows, name_col))
    stages = [s.strip().lower() for s in col(rows, name_col + 1)]
    bonuses = col(rows, name_col + 2)
    hits = [bonuses[i].strip() for i in range(len(names)) if names[i] == name and (stage == "" or stages[i] == stage)]
    return hits[0] if hits else "(not listed on Cultivation sheet)"


def lookup_treasure(cat: dict, entry: str) -> str:
    """'[Good] Fruit of Vitality' or 'Fruit of Vitality [Good]'; no quality means Average (else the first row)."""
    rows = cat["tabs"].get("Treasures") or [[]]
    qm = re.match(r"^\[([^\]]*)\]", entry) or re.search(r"\[([^\]]*)\]\s*$", entry)
    quality = qm.group(1).strip().lower() if qm else ""
    name = re.sub(r"\[[^\]]*\]\s*$", "", re.sub(r"^\[[^\]]*\]", "", entry)).strip().lower()
    names = ffill(col(rows, 0))
    quals = [q.strip().lower() for q in col(rows, 1)]
    bonuses = col(rows, 2)
    hits = [i for i in range(len(names)) if names[i] == name and quals[i] == (quality or "average")]
    if not hits and not quality:
        hits = [i for i in range(len(names)) if names[i] == name]
    return bonuses[hits[0]].strip() if hits else "(not listed on Treasures sheet)"


def default_cap(cat: dict, race: str) -> float | None:
    """The attribute cap for a race whose row gives none (or no race): 'Bonus Breakdown'!I17 by grade, F first."""
    raw = cat["settings"].get("default_attribute_cap")
    if raw is None or raw == "":
        return None
    caps = []
    for part in str(raw).split(","):
        part = part.strip()
        if X.NUMBER_RE.match(part):
            caps.append(X.to_number(part))
    m = re.match(r"^\[([^\]]*)\]", race)
    grade = m.group(1).strip().upper() if m else ""
    index = GRADES.index(grade) if grade in GRADES else 0
    return caps[index] if index < len(caps) else None


def classify(b: Bonus, class_levels: float) -> None:
    """The 'Bonus Breakdown' columns D (stat), F (kind), E (amount) and G (other name) for one bonus piece."""
    text = b.text
    if EFFICACY_RE.match(text):
        m = EFFICACY_STAT_RE.search(text)
        s = m.group(1) if m else ""
        b.stat = "All Stats" if re.search(r"attributes|stats", s, re.I) else s.title()
    elif STAT_ONLY_RE.match(text):
        b.stat = CANON.get(STAT_EXTRACT_RE.search(text).group(1).lower(), STAT_EXTRACT_RE.search(text).group(1))
    if text.startswith("("):
        b.kind = "Not found"
    elif re.search(r"free points?", text, re.I):
        b.kind = "Free Points"
    elif EFFICACY_RE.match(text):
        b.kind = "Effect"
    elif not b.stat:
        b.kind = "Other"
    elif "%" in text:
        b.kind = "Percent"
    else:
        b.kind = "Flat"
    if b.kind != "Not found":
        m = NUMBER_IN_RE.search(text)
        if m:
            b.amount = float(re.sub(r"[\s+]", "", m.group(0)))
            if b.source.endswith(" (per level)"):
                b.amount *= class_levels
    if b.kind == "Other":
        b.other = " ".join(NUMBER_STRIP_RE.sub("", text).split())


def parse_stats(value: str, default: float | None) -> tuple[dict, list[str]]:
    """'STR 3, DEX 5, INT 9' -> {Strength: 3, ...}; unknown names are reported."""
    out = {s: default for s in STATS} if default is not None else {}
    errors = []
    for part in [p.strip() for p in str(value or "").split(",") if p.strip()]:
        m = re.match(r"^([A-Za-z]+)\s*:?\s*(-?\d+(?:\.\d+)?)$", part)
        name = (m.group(1) if m else "").strip()
        stat = ABBR.get(name.upper()) or CANON.get(name.lower())
        if not m or stat not in STATS:
            errors.append(f"cannot read '{part}' (use e.g. 'INT 9')")
            continue
        out[stat] = float(m.group(2))
    return out, errors


def collect_bonuses(cat: dict, inputs: dict, class_levels: float) -> list[Bonus]:
    slots = cat["settings"].get("limited_slots")
    race, klass = clean(inputs.get("Race", "")), clean(inputs.get("Class", ""))
    limited = as_list(inputs.get("Limited Titles", ""))
    if isinstance(slots, (int, float)):
        limited = limited[: max(0, int(slots))]
    groups: list[tuple[str, str, str]] = []
    if race:
        groups.append((race, "Race", lookup_race(cat, race)[0]))
    if klass:
        groups.append((klass, "Class", lookup_exact(cat["tabs"]["Classes"], klass, 3, "(not listed on Classes sheet)")))
        groups.append((klass + " (per level)", "Class", lookup_exact(cat["tabs"]["Classes"], klass, 4, None)))
    titles = cat["tabs"]["Titles"]
    for t in as_list(inputs.get("Titles", "")):
        groups.append((t, "Title", lookup_exact(titles, t, 3, "(not listed on Titles sheet)")))
    for t in limited:
        groups.append((t, "Limited Title", lookup_exact(titles, t, 3, "(not listed on Titles sheet)")))
    for d in as_list(inputs.get("Dao", "")):
        groups.append((d, "Dao", lookup_dao(cat, d)))
    for m in as_list(inputs.get("Cultivation Manual", "")):
        groups.append((m, "Cultivation Manual", lookup_manual(cat, m)))
    for label, name_col in (("Body Tempering", 4), ("Soul Strengthening", 8), ("Heart Cultivation", 12)):
        for x in as_list(inputs.get(label, "")):
            groups.append((x, label, lookup_staged(cat, x, name_col)))
    for x in as_list(inputs.get("Treasures", "")):
        groups.append((x, "Treasure", lookup_treasure(cat, x)))
    bonuses = []
    for source, typ, text in groups:
        if not source or not text:
            continue
        for piece in (p.strip() for p in text.split(",")):
            if piece:
                b = Bonus(source, typ, piece)
                classify(b, class_levels)
                bonuses.append(b)
    return bonuses


def stat_sum(bonuses: list[Bonus], kind: str, stat: str) -> float:
    names = {stat, "All Stats"} if stat == "Luck" else {stat, "All Stats", "All Attributes", "Base Attributes"}
    return sum(b.amount or 0 for b in bonuses if b.kind == kind and b.stat in names)


def earned_points(level: float, bonuses: list[Bonus]) -> float:
    lvl = level
    earned = 2 * min(lvl, 75) + (18 if lvl >= 75 else 0) + 3 * max(0, min(lvl, 150) - 75) + (18 if lvl >= 150 else 0)
    return earned + sum(b.amount or 0 for b in bonuses if b.kind == "Free Points")


def raw_total(base, pb, flat, pct) -> float:
    return (base + pb + flat) * (1 + pct / 100)


def allocate(points: int, weights: dict, base: dict, flat: dict, pct: dict, cap: float | None) -> dict:
    """Spend free points by build weight (D'Hondt: each point goes to the stat furthest below its share).
    A stat already at the attribute cap gets no more points."""
    pb = {s: 0 for s in BUYABLE}
    active = [s for s in BUYABLE if weights.get(s, 0) > 0] or list(BUYABLE)
    for _ in range(max(0, points)):
        open_stats = [s for s in active if cap is None or raw_total(base[s], pb[s], flat[s], pct[s]) < cap]
        if not open_stats:
            break
        best = max(open_stats, key=lambda s: (weights.get(s, 1) / (pb[s] + 1), -BUYABLE.index(s)))
        pb[best] += 1
    return pb


def default_weights(base: dict) -> dict:
    weights = {s: max(base[s] - 4, 0) for s in BUYABLE}
    return weights if any(weights.values()) else {s: 1 for s in BUYABLE}


def compute(cat: dict, inputs: dict) -> Result:
    warnings: list[str] = []
    level_text = clean(inputs.get("Level", ""))
    level = X.to_number(level_text) if X.NUMBER_RE.match(level_text) else 0
    if level_text and not X.NUMBER_RE.match(level_text):
        warnings.append(f"Level '{level_text}' is not a number; using 0")
    class_level = cat["settings"].get("class_level", 25)
    class_levels = max(0, level - class_level) if isinstance(class_level, (int, float)) else 0
    bonuses = collect_bonuses(cat, inputs, class_levels)

    base, errs = parse_stats(inputs.get("Base", ""), 5)
    warnings += [f"Base: {e}" for e in errs]
    flat = {s: stat_sum(bonuses, "Flat", s) for s in STATS}
    pct = {s: stat_sum(bonuses, "Percent", s) for s in STATS}
    effect_all = sum(b.amount or 0 for b in bonuses if b.kind == "Effect" and b.stat == "All Stats")
    effect = {s: sum(b.amount or 0 for b in bonuses if b.kind == "Effect" and b.stat == s) + effect_all for s in STATS}

    race = clean(inputs.get("Race", ""))
    _, cap_text, lifespan = lookup_race(cat, race) if race else ("", "", "")
    cap = X.to_number(cap_text) if X.NUMBER_RE.match(cap_text or "") else default_cap(cat, race)

    earned = earned_points(level, bonuses)
    pb_text = clean(inputs.get("Point Buy", "")) or "auto"
    auto = pb_text.lower() == "auto"
    weights = {}
    if auto:
        build = clean(inputs.get("Build", ""))
        if build:
            weights, errs = parse_stats(build, None)
            warnings += [f"Build: {e}" for e in errs]
            if weights.pop("Luck", None):
                warnings.append("Build: Luck cannot be bought with free points; ignored")
        if not any(weights.values()):
            weights = default_weights(base)
        pb = allocate(int(math.floor(earned)), weights, base, flat, pct, cap)
    else:
        given, errs = parse_stats(pb_text, None)
        warnings += [f"Point Buy: {e}" for e in errs]
        if given.pop("Luck", None):
            warnings.append("Point Buy: Luck cannot be bought with free points; ignored")
        pb = {s: given.get(s, 0) for s in BUYABLE}
    pb["Luck"] = 0
    free = earned - sum(pb.values())
    if free < 0:
        warnings.append(f"Point Buy spends {X.format_number(-free)} more free points than earned")

    total, effective = {}, {}
    for s in STATS:
        raw = raw_total(base[s], pb[s], flat[s], pct[s])
        total[s] = min(raw, cap) if (cap is not None and s != "Luck") else raw
        effective[s] = total[s] * (100 + effect[s]) / 100

    other, seen = [], {}
    for b in bonuses:
        if b.kind == "Other":
            seen.setdefault(b.other, []).append(b)
    for name, group in seen.items():
        first = group[0].text
        amount = sum(b.amount or 0 for b in group)
        if re.search(r"\d", first):
            other.append(f"{'+' if amount >= 0 else ''}{X.format_number(amount)}{'%' if '%' in first else ''} {name}")
        else:
            other.append(name)
    not_found = [f"{b.type} '{b.source}' {b.text}" for b in bonuses if b.kind == "Not found"]
    limited = as_list(inputs.get("Limited Titles", ""))
    slots = cat["settings"].get("limited_slots")
    if isinstance(slots, (int, float)) and len(limited) > slots:
        warnings.append(f"{len(limited)} limited titles but only {X.format_number(slots)} slots; the extra ones give nothing")
    return Result(inputs, bonuses, base, pb, flat, pct, effect, total, effective, cap, lifespan or "", earned, free,
                  other, not_found, warnings, auto, weights)


# --------------------------------------------------------------------------- character files

def section_bounds(lines: list[str], heading: str) -> tuple[int, int] | None:
    for i, line in enumerate(lines):
        if line.rstrip() == heading:
            end = next((j for j in range(i + 1, len(lines)) if lines[j].startswith("## ") or lines[j].startswith("# ")), len(lines))
            return i, end
    return None


def parse_inputs(text: str) -> tuple[dict, list[str]] | None:
    lines = text.splitlines()
    bounds = section_bounds(lines, INPUTS_HEADING)
    if not bounds:
        return None
    inputs: dict = {}
    known: list[str] = []
    for line in lines[bounds[0] + 1: bounds[1]]:
        cells = [c.strip() for c in line.strip().strip("|").split("|")] if line.strip().startswith("|") else []
        if len(cells) < 2 or cells[0] in ("Field", "") or set(cells[0]) <= set("-: "):
            continue
        key, value = cells[0], "|".join(cells[1:]).strip()
        if key == "Known by":
            if value:
                known.append(value)
        else:
            inputs[key] = value
    return inputs, known


def set_inputs(text: str, updates: dict) -> str:
    lines = text.splitlines()
    start, end = section_bounds(lines, INPUTS_HEADING)
    last_row = start
    done = set()
    for i in range(start + 1, end):
        cells = [c.strip() for c in lines[i].strip().strip("|").split("|")] if lines[i].strip().startswith("|") else []
        if not cells:
            continue
        last_row = i
        if cells[0] in updates:
            lines[i] = f"| {cells[0]} | {updates[cells[0]]} |"
            done.add(cells[0])
    extra = [f"| {k} | {v} |" for k, v in updates.items() if k not in done]
    lines[last_row + 1: last_row + 1] = extra
    return "\n".join(lines) + ("\n" if text.endswith("\n") else "")


def fmt(value: float) -> str:
    return X.format_number(round(value, 2))


def render_section(res: Result, known: list[str], catalog: dict) -> list[str]:
    i = res.inputs
    out = [STATUS_HEADING, "", MARKER, ""]
    if known:
        out.append("Author-side truth. Known by: " + "; ".join(known) + ".")
    else:
        out.append("Author-side truth. No character has read this status.")
    out.append("")
    head = [f"**Level** {clean(i.get('Level', '')) or '0'}", f"**Class** {clean(i.get('Class', '')) or '—'}",
            f"**Race** {clean(i.get('Race', '')) or '—'}"]
    if clean(i.get("Alignment", "")):
        head.append(f"**Alignment** {clean(i['Alignment'])}")
    out.append(" · ".join(head) + "  ")
    titles = as_list(i.get("Titles", ""))
    line = f"**Titles** {LIST_SEP.join(titles) or '—'}"
    limited = as_list(i.get("Limited Titles", ""))
    if limited:
        line += f" · **Limited Titles** {LIST_SEP.join(limited)}"
    extras = [f"**{k}** {LIST_SEP.join(as_list(i.get(k, '')))}" for k in LIST_FIELDS[2:] if as_list(i.get(k, ""))]
    out.append(" · ".join([line] + extras))
    out.append("")
    out.append("| | " + " | ".join(SHORT[s] for s in STATS) + " |")
    out.append("| --- " * (len(STATS) + 1) + "|")
    out.append("| Total | " + " | ".join(fmt(res.total[s]) for s in STATS) + " |")
    if any(res.effect[s] for s in STATS):
        label = "Effective"
        out.append(f"| {label} | " + " | ".join(fmt(res.effective[s]) for s in STATS) + " |")
    out.append("")
    spent = ", ".join(f"{SHORT[s]} +{fmt(res.point_buy[s])}" for s in BUYABLE if res.point_buy[s])
    how = "auto" if res.auto else "assigned"
    facts = [f"**Free Points** {fmt(res.earned)} earned, {fmt(res.earned - res.free_points)} spent ({how}{': ' + spent if spent else ''}), {fmt(res.free_points)} left"]
    if clean(i.get("Nexus Coins", "")):
        facts.append(f"**Nexus Coins** {clean(i['Nexus Coins'])}")
    facts.append(f"**Attribute Cap** {fmt(res.cap) if res.cap is not None else '—'}")
    facts.append(f"**Lifespan** {res.lifespan or '—'}")
    out.append(" · ".join(facts) + "  ")
    out.append(f"**Other** {'; '.join(res.other) if res.other else '—'}")
    problems = [f"not on the sheet: {n}" for n in res.not_found] + res.warnings
    if problems:
        out.append("")
        out.append("**Check:** " + "; ".join(problems) + ".")
    out.append("")
    return out


def character_files(root: Path, slugs: list[str] | None) -> list[Path]:
    folder = root / "lore" / "characters"
    if slugs:
        return [folder / f"{s}.md" for s in slugs]
    return sorted(p for p in folder.glob("*.md") if INPUTS_HEADING in p.read_text(encoding="utf-8"))


def known_by_errors(root: Path, known: list[str]) -> list[str]:
    errors = []
    for entry in known:
        slug = entry.split(":", 1)[0].strip()
        if not (root / "lore" / "characters" / f"{slug}.md").is_file():
            errors.append(f"Known by names unknown character '{slug}' (use the slug, e.g. 'evelyn-roth: Level, Race (ep-004 s02, Eye of Insight)')")
    return errors


def rendered_text(root: Path, path: Path, catalog: dict) -> tuple[str, Result, list[str]]:
    text = path.read_text(encoding="utf-8")
    inputs, known = parse_inputs(text)
    res = compute(catalog, inputs)
    res.warnings += known_by_errors(root, known)
    section = render_section(res, known, catalog)
    lines = text.splitlines()
    current = section_bounds(lines, STATUS_HEADING)
    if current:
        lines[current[0]: current[1]] = section
    else:
        _, end = section_bounds(lines, INPUTS_HEADING)
        if end > 0 and lines[end - 1].strip():
            section = [""] + section
        lines[end:end] = section
    while lines and not lines[-1].strip():
        lines.pop()
    return "\n".join(lines) + "\n", res, known


def cmd_render(root: Path, args) -> int:
    files = character_files(root, args.slugs)
    for p in files:
        if not p.is_file() or INPUTS_HEADING not in p.read_text(encoding="utf-8"):
            print(f"ERROR: {p.relative_to(root).as_posix()} has no '{INPUTS_HEADING}' table")
            return 2
    if not files:
        if not args.quiet:
            print("No characters have a Status inputs table.")
        return 0
    catalog = load_catalog(root)
    if catalog is None:
        print("WARNING: no cached sheet catalogue; run /sync-docs (status_calc.py catalog) before rendering status.")
        return 1 if args.check else 0
    baseline = load_baseline(root, catalog.get("doc", ""))
    if baseline and "calculation" in catalog and calculation_diff(baseline, catalog["calculation"]):
        print("WARNING: the sheet's formulas changed since status_calc.py was last verified; NPC status may be wrong "
              "until the script is rebuilt (status_calc.py formulas; .agents/reference/character-status.md).")
    stale = 0
    for p in files:
        new, res, _ = rendered_text(root, p, catalog)
        rel = p.relative_to(root).as_posix()
        if new != p.read_text(encoding="utf-8"):
            stale += 1
            if args.check:
                print(f"STALE    {rel}")
            else:
                p.write_text(new, encoding="utf-8", newline="\n")
                print(f"RENDERED {rel}")
        elif not args.quiet:
            print(f"OK       {rel}")
        for w in [f"not on the sheet: {n}" for n in res.not_found] + res.warnings:
            print(f"  WARNING {rel}: {w}")
    return 1 if (args.check and stale) else 0


def cmd_show(root: Path, args) -> int:
    catalog = load_catalog(root)
    if catalog is None:
        print("ERROR: no cached sheet catalogue; run status_calc.py catalog first.")
        return 2
    path = root / "lore" / "characters" / f"{args.slug}.md"
    parsed = parse_inputs(path.read_text(encoding="utf-8")) if path.is_file() else None
    if not parsed:
        print(f"ERROR: lore/characters/{args.slug}.md has no '{INPUTS_HEADING}' table")
        return 2
    res = compute(catalog, parsed[0])
    print(f"{'Source':32} {'Type':18} {'Kind':12} {'Stat':15} {'Amount':>8}  Bonus")
    for b in res.bonuses:
        amount = "" if b.amount is None else fmt(b.amount)
        print(f"{b.source[:32]:32} {b.type:18} {b.kind:12} {b.stat:15} {amount:>8}  {b.text}")
    print()
    print(f"{'Stat':13} {'Base':>6} {'Buy':>6} {'Flat':>6} {'Pct':>6} {'Total':>9} {'Eff%':>6} {'Effective':>10}")
    for s in STATS:
        print(f"{s:13} {fmt(res.base[s]):>6} {fmt(res.point_buy[s]):>6} {fmt(res.flat[s]):>6} {fmt(res.pct[s]):>6} "
              f"{fmt(res.total[s]):>9} {fmt(100 + res.effect[s]):>6} {fmt(res.effective[s]):>10}")
    print(f"\nFree points: earned {fmt(res.earned)}, left {fmt(res.free_points)}"
          + (f" (auto, weights {', '.join(f'{SHORT[k]} {fmt(v)}' for k, v in res.weights.items() if v)})" if res.auto else ""))
    print(f"Attribute cap: {fmt(res.cap) if res.cap is not None else '—'}   Lifespan: {res.lifespan or '—'}")
    for w in [f"not on the sheet: {n}" for n in res.not_found] + res.warnings:
        print(f"WARNING: {w}")
    return 0


# --------------------------------------------------------------------------- catalogue and parity commands

def parity_report(doc: dict, catalog: dict, tabs: dict) -> list[str]:
    spec = doc["catalog"].get("parity")
    if not spec:
        return []
    fields = doc.get("fields", {})
    inputs = {name: tab_cell(tabs, f["cell"]) for name, f in fields.items() if name in INPUT_FIELDS}
    base = tab_column(tabs, spec["base"])
    inputs["Base"] = ", ".join(f"{SHORT[s]} {v or 0}" for s, v in zip(STATS, base))
    pb = tab_column(tabs, spec["point_buy"])
    inputs["Point Buy"] = ", ".join(f"{SHORT[s]} {v or 0}" for s, v in zip(BUYABLE, pb))
    res = compute(catalog, inputs)
    diffs = []

    def compare(label, mine, sheet_text):
        try:
            sheet = float(sheet_text)
        except ValueError:
            if str(mine) != sheet_text:
                diffs.append(f"{label}: script {mine!r}, sheet {sheet_text!r}")
            return
        if abs(float(mine) - sheet) > 1e-6:
            diffs.append(f"{label}: script {fmt(float(mine))}, sheet {fmt(sheet)}")

    for s, v in zip(STATS, tab_column(tabs, spec["total"])):
        compare(f"Total {s}", res.total[s], v)
    for s, v in zip(STATS, tab_column(tabs, spec["effective"])):
        compare(f"Effective {s}", res.effective[s], v)
    compare("Free Points", res.free_points, tab_cell(tabs, spec["free_points"]))
    compare("Attribute Cap", res.cap if res.cap is not None else "", tab_cell(tabs, spec["attribute_cap"]))
    compare("Lifespan", res.lifespan, tab_cell(tabs, spec["lifespan"]))
    sheet_other = [v for v in tab_column(tabs, spec["other"]) if v]
    if sheet_other != res.other:
        diffs.append(f"Other bonuses: script {res.other}, sheet {sheet_other}")
    return diffs


def cmd_catalog(root: Path, args) -> int:
    doc = catalog_doc(root, args.id)
    if not doc:
        print(f"ERROR: '{args.id}' is not a registered sheet with a 'catalog' key in {X.REGISTRY}")
        return 2
    if doc.get("access") == "none":
        print(f"ERROR: {args.id} has access none")
        return 2
    source = Path(args.xlsx)
    tabs = read_xlsx(source)
    catalog = build_catalog(doc, tabs, source)
    if args.cmd == "catalog":
        path = catalog_path(root, doc["id"])
        path.parent.mkdir(parents=True, exist_ok=True)
        old = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
        changed = any(old.get(k) != catalog[k] for k in ("tabs", "settings", "calculation"))
        if changed or not old:
            path.write_text(json.dumps(catalog, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
            print(f"CATALOGUE {'UPDATED' if old else 'SAVED'} {path.relative_to(root).as_posix()} "
                  f"({', '.join(f'{t} {max(0, len(r) - 1)}' for t, r in catalog['tabs'].items())}; settings {catalog['settings']})")
        else:
            print(f"CATALOGUE UNCHANGED {path.relative_to(root).as_posix()}")
    parity_ok = None
    if args.cmd == "parity" or not args.no_parity:
        parity_ok = print_parity(doc, catalog, tabs)
    if args.cmd == "parity":
        return 0 if parity_ok is not False else 1
    formulas_changed = print_formula_status(root, doc, catalog, parity_ok)
    if formulas_changed:
        return 4
    return 1 if parity_ok is False else 0


def print_parity(doc: dict, catalog: dict, tabs: dict) -> bool | None:
    """Print the parity result: True (match), False (mismatch), None (no parity cells registered)."""
    if not doc["catalog"].get("parity"):
        print("PARITY skipped (no parity cells in the registry)")
        return None
    diffs = parity_report(doc, catalog, tabs)
    if diffs:
        print("PARITY MISMATCH: this script no longer matches the sheet's Status tab. Tell the author; do not trust NPC status until fixed.")
        for d in diffs:
            print(f"  {d}")
        return False
    print("PARITY OK: the script reproduces the sheet's Status tab.")
    return True


FORMULA_DIFF_LIMIT = 40


def print_formula_status(root: Path, doc: dict, catalog: dict, parity_ok: bool | None) -> bool:
    """Compare the export's calculation with the baseline the script was verified against. True if it changed."""
    baseline = load_baseline(root, doc["id"])
    rel = baseline_path(root, doc["id"]).relative_to(root).as_posix()
    if baseline is None:
        if parity_ok is False or (parity_ok is None and doc["catalog"].get("parity")):
            print(f"FORMULAS no baseline saved: parity {'failed' if parity_ok is False else 'was not checked'}, so the "
                  f"script is not verified against this sheet (run status_calc.py accept-formulas {doc['id']} <xlsx>).")
        else:
            save_baseline(root, doc["id"], catalog["calculation"], catalog["source_sha256"])
            print(f"FORMULAS BASELINE SAVED {rel} (the calculation status_calc.py is verified against).")
        return False
    diff = calculation_diff(baseline, catalog["calculation"])
    if not diff:
        print(f"FORMULAS UNCHANGED since status_calc.py was last verified ({baseline.get('accepted_at', '?')}).")
        return False
    print(f"FORMULAS CHANGED: {len(diff)} change(s) to the sheet's calculation since status_calc.py was last verified "
          f"({baseline.get('accepted_at', '?')}). Rebuild the script: .agents/reference/character-status.md > Rebuilding the script.")
    for line in diff[:FORMULA_DIFF_LIMIT]:
        print(f"  {line}")
    if len(diff) > FORMULA_DIFF_LIMIT:
        print(f"  ... {len(diff) - FORMULA_DIFF_LIMIT} more (status_calc.py formulas {doc['id']} lists them all)")
    return True


def cmd_formulas(root: Path, args) -> int:
    """Pending calculation changes: the cached catalogue (last export) against the verified baseline."""
    doc = catalog_doc(root, args.id)
    if not doc:
        if args.id:
            print(f"ERROR: '{args.id}' is not a registered sheet with a 'catalog' key in {X.REGISTRY}")
            return 2
        return 0
    catalog = load_catalog(root)
    baseline = load_baseline(root, doc["id"])
    if catalog is None or "calculation" not in catalog or baseline is None:
        if not args.quiet:
            print("No formula baseline yet; the next /sync-docs catalogue refresh records it.")
        return 0
    diff = calculation_diff(baseline, catalog["calculation"])
    if not diff:
        if not args.quiet:
            print(f"FORMULAS UNCHANGED: status_calc.py is verified against the last export ({baseline.get('accepted_at', '?')}).")
        return 0
    print(f"FORMULAS CHANGED: {len(diff)} change(s) to the sheet's calculation are not reflected in status_calc.py yet "
          f"(.agents/reference/character-status.md > Rebuilding the script).")
    if not args.check:
        for line in diff:
            print(f"  {line}")
    return 1


def cmd_accept(root: Path, args) -> int:
    """Record the export's calculation as the baseline, once the (rebuilt) script reproduces the sheet."""
    doc = catalog_doc(root, args.id)
    if not doc:
        print(f"ERROR: '{args.id}' is not a registered sheet with a 'catalog' key in {X.REGISTRY}")
        return 2
    source = Path(args.xlsx)
    tabs = read_xlsx(source)
    catalog = build_catalog(doc, tabs, source)
    parity_ok = print_parity(doc, catalog, tabs)
    if parity_ok is False and not args.force:
        print("NOT ACCEPTED: the script must reproduce the sheet first (or, with the author's approval for a known, "
              "documented difference, re-run with --force).")
        return 1
    old = load_baseline(root, doc["id"])
    diff = calculation_diff(old, catalog["calculation"]) if old else []
    path = save_baseline(root, doc["id"], catalog["calculation"], catalog["source_sha256"])
    print(f"FORMULAS ACCEPTED {path.relative_to(root).as_posix()}"
          + (f" ({len(diff)} change(s) since the previous baseline)" if old else " (first baseline)"))
    return 0


# --------------------------------------------------------------------------- ledger

def ledger_errors(root: Path, change) -> list[str]:
    """Validation for status-change lines whose document is char:<slug> (called from external_docs check)."""
    slug = change.doc[len(LEDGER_PREFIX):]
    path = root / "lore" / "characters" / f"{slug}.md"
    if not path.is_file() or INPUTS_HEADING not in path.read_text(encoding="utf-8"):
        return [f"{change.id} names {change.doc}, but lore/characters/{slug}.md has no '{INPUTS_HEADING}' table"]
    if change.field not in LIST_FIELDS + SINGLE_FIELDS:
        return [f"{change.id} names unknown field '{change.field}' (status inputs: {', '.join(INPUT_FIELDS)})"]
    if change.field in LIST_FIELDS and change.op == "increase":
        return [f"{change.id} uses 'increase' on list field '{change.field}'"]
    if change.field in SINGLE_FIELDS and change.op not in ("set", "increase"):
        return [f"{change.id} uses '{change.op}' on single-value field '{change.field}' (use set or increase)"]
    if change.op == "increase" and change.field not in ("Level", "Nexus Coins"):
        return [f"{change.id} 'increase' only works on Level and Nexus Coins"]
    return []


def cmd_apply(root: Path, args) -> int:
    changes, errors = X.load_changes(root)
    if errors:
        for e in errors:
            print(f"ERROR: {e}")
        return 2
    pending = [c for c in changes if c.state == "pending" and c.doc.startswith(LEDGER_PREFIX)]
    if not pending:
        print("No pending character status changes.")
        return 0
    catalog = load_catalog(root)
    slots = catalog["settings"].get("limited_slots") if catalog else None
    by_slug: dict[str, list] = {}
    for c in pending:
        by_slug.setdefault(c.doc[len(LEDGER_PREFIX):], []).append(c)
    updates, blocked = {}, False
    for slug, items in by_slug.items():
        path = root / "lore" / "characters" / f"{slug}.md"
        bad = [e for c in items for e in ledger_errors(root, c)]
        if bad:
            for e in bad:
                print(f"ERROR: {e}")
            return 2
        inputs, _ = parse_inputs(path.read_text(encoding="utf-8"))
        values = dict(inputs)
        for c in items:
            spec = {"list": LIST_SEP} if c.field in LIST_FIELDS else {}
            values[c.field] = X.apply_op(values.get(c.field, ""), spec, c.op, c.value)
            print(f"{c.id} {slug} {c.field}: {inputs.get(c.field, '') or '—'} -> {values[c.field] or '—'}")
        if isinstance(slots, (int, float)) and len(as_list(values.get("Limited Titles", ""))) > slots:
            print(f"LIMIT {slug}: Limited Titles would hold {len(as_list(values['Limited Titles']))} of {X.format_number(slots)} slots. "
                  "Ask the author which limited title to drop; nothing applied.")
            blocked = True
        changed = {k: v for k, v in values.items() if inputs.get(k) != v}
        if changed:
            updates[slug] = (path, changed, items)
    if blocked:
        return 3
    if args.dry_run:
        return 0
    stamp = f"applied {X.today()}"
    states = {}
    for slug, (path, changed, items) in updates.items():
        path.write_text(set_inputs(path.read_text(encoding="utf-8"), changed), encoding="utf-8", newline="\n")
    for items in by_slug.values():
        for c in items:
            states[c.id] = stamp
    X.set_states(root, states)
    if catalog is not None:
        return cmd_render(root, argparse.Namespace(slugs=list(by_slug), check=False, quiet=True))
    print("WARNING: no cached sheet catalogue; the Status sections were not re-rendered.")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--root", default=None)
    sub = parser.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("catalog"); p.add_argument("id"); p.add_argument("xlsx"); p.add_argument("--no-parity", action="store_true")
    p = sub.add_parser("parity"); p.add_argument("id"); p.add_argument("xlsx"); p.set_defaults(no_parity=False)
    p = sub.add_parser("formulas"); p.add_argument("id", nargs="?"); p.add_argument("--check", action="store_true"); p.add_argument("--quiet", action="store_true")
    p = sub.add_parser("accept-formulas"); p.add_argument("id"); p.add_argument("xlsx"); p.add_argument("--force", action="store_true")
    p = sub.add_parser("render"); p.add_argument("slugs", nargs="*"); p.add_argument("--check", action="store_true"); p.add_argument("--quiet", action="store_true")
    p = sub.add_parser("show"); p.add_argument("slug")
    p = sub.add_parser("apply"); p.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)
    root = Path(args.root).resolve() if args.root else L.find_root()
    return {"catalog": cmd_catalog, "parity": cmd_catalog, "formulas": cmd_formulas, "accept-formulas": cmd_accept,
            "render": cmd_render, "show": cmd_show, "apply": cmd_apply}[args.cmd](root, args)


if __name__ == "__main__":
    raise SystemExit(main())
