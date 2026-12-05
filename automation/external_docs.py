#!/usr/bin/env python3
"""External (Google) documents linked to the project. See .agents/reference/external-documents.md.

The registry `external/documents.json` is authored by the user. Claude reaches the documents only through the
claude.ai Google connectors; this script does the deterministic parts around those calls:

  list                                 show the registered documents and their permissions
  check                                validate the registry and ledgers/status-changes.md
  changed <id> <modifiedTime>          exit 0 if the document changed since it was last pulled, 1 if not
  stage <id> <file> [--modified T]     doc with ingest_as: copy a downloaded export into inbox/ (skipped if identical
                                       to the tracked baseline) and record the pull
  sheet-read <id> <csv> [--save]       sheet: read the registered fields from a CSV export of its first tab; report
                                       changes since the last read. --save stores the read, marks planned pushes as
                                       applied, and records unexplained changes as author edits (the sheet wins)
  plan-push <id> <csv>                 sheet: turn pending status changes into exact cell writes (JSON)
  snapshot <id> <csv> <ep-NNN> start|end
                                       write manuscript/status/ep-NNN-<point>.md (plain values, no formulas)
  pending                              list pending status changes
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import re
import shutil
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import lorelib as L  # noqa: E402

try:
    sys.stdout.reconfigure(encoding="utf-8")
except AttributeError:
    pass

REGISTRY = "external/documents.json"
STATE_DIR = "external/state"
LEDGER = "ledgers/status-changes.md"
ACCESS = {"none", "read", "read-write"}
KINDS = {"doc", "sheet"}
EDIT_MODES = {"suggest", "edit"}
OPS = {"add", "remove", "replace", "set", "increase"}
LIMIT_KINDS = {"budget", "capacity"}
SC_RE = re.compile(
    r"^- (?P<id>SC-\d{3,}) \| (?P<where>[^|]+?) \| (?P<doc>[^|]+?) \| (?P<field>[^|]+?) \| "
    r"(?P<op>add|remove|replace|set|increase) (?P<value>[^|]*?) \| (?P<state>[^|]+?)\s*$"
)
STATE_RE = re.compile(r"^(pending|cancelled|(applied|already-present|from-sheet) \d{4}-\d{2}-\d{2})$")


def now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def today() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


# ---------------------------------------------------------------- A1 ranges

A1_RE = re.compile(r"^(?:(?P<sheet>'(?:[^']|'')+'|[^!]+)!)?(?P<c1>[A-Za-z]*)(?P<r1>\d*)(?::(?P<c2>[A-Za-z]*)(?P<r2>\d*))?$")


def col_number(letters: str) -> int:
    n = 0
    for ch in letters.upper():
        n = n * 26 + (ord(ch) - 64)
    return n


def col_letters(n: int) -> str:
    out = ""
    while n:
        n, rem = divmod(n - 1, 26)
        out = chr(65 + rem) + out
    return out


@dataclass(frozen=True)
class Rect:
    sheet: str | None
    c1: float
    r1: float
    c2: float
    r2: float

    def within(self, other: "Rect") -> bool:
        return (
            self.sheet is not None
            and self.sheet == other.sheet
            and other.c1 <= self.c1 <= self.c2 <= other.c2
            and other.r1 <= self.r1 <= self.r2 <= other.r2
        )


def parse_a1(text: str) -> Rect | None:
    match = A1_RE.match(text.strip())
    if not match or not (match.group("c1") or match.group("r1")):
        return None
    sheet = match.group("sheet")
    if sheet and sheet.startswith("'"):
        sheet = sheet[1:-1].replace("''", "'")
    c1 = col_number(match.group("c1")) if match.group("c1") else 1
    r1 = int(match.group("r1")) if match.group("r1") else 1
    if match.group("c2") is None and match.group("r2") is None:  # single cell
        if not (match.group("c1") and match.group("r1")):
            return None
        return Rect(sheet, c1, r1, c1, r1)
    c2 = col_number(match.group("c2")) if match.group("c2") else float("inf")
    r2 = int(match.group("r2")) if match.group("r2") else float("inf")
    if not match.group("c1"):
        c1 = 1
    if c2 < c1 or r2 < r1:
        return None
    return Rect(sheet, c1, r1, c2, r2)


def range_allowed(target: str, allowed: list[str]) -> bool:
    rect = parse_a1(target)
    if rect is None or rect.sheet is None:
        return False
    return any(rect.within(a) for a in (parse_a1(x) for x in allowed) if a is not None)


# ---------------------------------------------------------------- registry

def load_registry(root: Path) -> list[dict]:
    path = root / REGISTRY
    if not path.is_file():
        return []
    data = json.loads(path.read_text(encoding="utf-8"))
    return data.get("documents", [])


def find_doc(root: Path, key: str) -> dict | None:
    for doc in load_registry(root):
        if key in (doc.get("id"), doc.get("file_id")):
            return doc
    return None


def require_doc(root: Path, key: str, kind: str | None = None) -> dict:
    doc = find_doc(root, key)
    if not doc:
        raise SystemExit(f"ERROR: '{key}' is not in {REGISTRY}")
    if kind and doc.get("kind") != kind:
        raise SystemExit(f"ERROR: {doc['id']} is a {doc.get('kind')}, not a {kind}")
    return doc


def state_path(root: Path, doc_id: str, suffix: str) -> Path:
    return root / STATE_DIR / f"{doc_id}{suffix}"


def load_state(root: Path, doc_id: str) -> dict:
    path = state_path(root, doc_id, ".json")
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}


def save_state(root: Path, doc_id: str, state: dict) -> None:
    path = state_path(root, doc_id, ".json")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(state, indent=2, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")


# ---------------------------------------------------------------- sheets

def read_csv(path: Path) -> list[list[str]]:
    text = path.read_text(encoding="utf-8-sig", errors="replace")
    return [row for row in csv.reader(io.StringIO(text))]


def cell_value(rows: list[list[str]], ref: str) -> str:
    rect = parse_a1(ref)
    r, c = int(rect.r1), int(rect.c1)
    if r - 1 < len(rows) and c - 1 < len(rows[r - 1]):
        return rows[r - 1][c - 1].strip()
    return ""


def read_fields(doc: dict, rows: list[list[str]]) -> dict[str, str]:
    return {name: cell_value(rows, spec["cell"]) for name, spec in doc.get("fields", {}).items()}


def split_list(value: str, sep: str) -> list[str]:
    return [item.strip() for item in value.split(sep.strip() or ",") if item.strip()] if value.strip() not in ("", "—", "-") else []


NUMBER_RE = re.compile(r"^-?\d+(\.\d+)?$")


def to_number(text: str) -> float:
    text = str(text).strip().replace(",", "")
    if text in ("", "—", "-"):
        return 0.0
    if not NUMBER_RE.match(text):
        raise ValueError(f"not a number: {text!r}")
    return float(text)


def format_number(value: float) -> str:
    return str(int(value)) if float(value).is_integer() else str(value)


def cell_json(value: str):
    """Numbers go to the sheet as numbers (a text '2' would break the sheet's sums)."""
    return (int(float(value)) if float(value).is_integer() else float(value)) if NUMBER_RE.match(value.strip()) else value


def limit_value(doc: dict, rows: list[list[str]], limit: dict) -> float | None:
    raw = cell_value(rows, limit["read_from"])
    if limit.get("regex"):
        match = re.search(limit["regex"], raw)
        if not match:
            return None
        raw = match.group(1)
    try:
        return to_number(raw)
    except ValueError:
        return None


def check_limits(doc: dict, rows: list[list[str]], current: dict, values: dict) -> list[str]:
    """Problems with a planned set of field values against the sheet's limits (see external-documents.md > Limits)."""
    problems = []
    for limit in doc.get("limits", []):
        available = limit_value(doc, rows, limit)
        if available is None:
            problems.append(f"cannot read {limit['name']} from {limit['read_from']} (authoritative: {limit.get('authoritative', limit['read_from'])})")
            continue
        if limit["kind"] == "budget":
            spent = sum(to_number(values[f]) - to_number(current[f]) for f in limit["fields"])
            if available - spent < limit.get("min", 0):
                problems.append(f"{limit['name']}: the plan spends {format_number(spent)} but only {format_number(available)} available "
                                f"(would leave {format_number(available - spent)}, minimum {limit.get('min', 0)})")
        elif limit["kind"] == "capacity":
            field = limit["field"]
            count = len(split_list(values[field], doc["fields"][field]["list"]))
            if count > available:
                problems.append(f"{limit['name']}: {count} entries in {field} but only {format_number(available)} slot(s)")
    return problems


def apply_op(value: str, spec: dict, op: str, arg: str) -> str:
    sep = spec.get("list")
    if sep is None:
        if op == "increase":
            return format_number(to_number(value) + to_number(arg))
        if op != "set":
            raise ValueError(f"'{op}' needs a list field")
        return arg.strip()
    items = split_list(value, sep)
    if op == "add":
        if arg.strip() not in items:
            items.append(arg.strip())
    elif op == "remove":
        items = [i for i in items if i != arg.strip()]
    elif op == "replace":
        old, _, new = arg.partition("->")
        items = [new.strip() if i == old.strip() else i for i in items]
        if new.strip() not in items:
            items.append(new.strip())
    elif op == "set":
        return arg.strip()
    return sep.join(items)


@dataclass
class Change:
    id: str
    where: str
    doc: str
    field: str
    op: str
    value: str
    state: str
    line: int


def load_changes(root: Path) -> tuple[list[Change], list[str]]:
    path = root / LEDGER
    changes, errors = [], []
    if not path.is_file():
        return changes, [f"missing {LEDGER}"]
    for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not re.match(r"^- SC-\d", line):
            continue
        m = SC_RE.match(line)
        if not m:
            errors.append(f"{LEDGER}:{n}: malformed status change line")
            continue
        changes.append(Change(m["id"], m["where"].strip(), m["doc"].strip(), m["field"].strip(), m["op"], m["value"].strip(), m["state"].strip(), n))
    return changes, errors


def set_states(root: Path, updates: dict[str, str]) -> None:
    path = root / LEDGER
    lines = path.read_text(encoding="utf-8").splitlines()
    for i, line in enumerate(lines):
        m = SC_RE.match(line)
        if m and m["id"] in updates:
            lines[i] = line[: m.start("state")] + updates[m["id"]]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")


def next_sc(changes: list[Change]) -> int:
    return max((int(c.id[3:]) for c in changes), default=0) + 1


# ---------------------------------------------------------------- commands

def cmd_list(root: Path, args) -> int:
    docs = load_registry(root)
    if not docs:
        print(f"No documents registered in {REGISTRY}.")
    for d in docs:
        extra = []
        if d.get("kind") == "sheet" and d.get("write_ranges"):
            extra.append("writes: " + ", ".join(d["write_ranges"]))
        if d.get("kind") == "doc" and d.get("access") == "read-write":
            extra.append(f"edits: {d.get('edit_mode', 'suggest')}")
        if d.get("ingest_as"):
            extra.append(f"ingested as inbox/{d['ingest_as']}")
        print(f"{d['id']:<14} {d['kind']:<5} {d['access']:<10} auto_update={str(d.get('auto_update', False)).lower():<5} {d.get('title', '')}")
        for e in extra:
            print(f"{'':<16}{e}")
    return 0


def validate(root: Path) -> list[str]:
    errors = []
    try:
        docs = load_registry(root)
    except json.JSONDecodeError as exc:
        return [f"{REGISTRY} is not valid JSON: {exc}"]
    seen = set()
    for d in docs:
        did = d.get("id", "?")
        if not re.match(r"^[a-z0-9]+(-[a-z0-9]+)*$", str(did)):
            errors.append(f"{did}: id must be a lowercase slug")
        if did in seen:
            errors.append(f"{did}: duplicate id")
        seen.add(did)
        for key in ("kind", "file_id", "access", "title"):
            if not d.get(key):
                errors.append(f"{did}: missing '{key}'")
        if d.get("kind") not in KINDS:
            errors.append(f"{did}: kind must be one of {sorted(KINDS)}")
        if d.get("access") not in ACCESS:
            errors.append(f"{did}: access must be one of {sorted(ACCESS)}")
        if d.get("auto_update") and d.get("access") != "read-write":
            errors.append(f"{did}: auto_update needs access read-write")
        if d.get("kind") == "doc" and d.get("edit_mode", "suggest") not in EDIT_MODES:
            errors.append(f"{did}: edit_mode must be one of {sorted(EDIT_MODES)}")
        if d.get("kind") == "sheet":
            ranges = d.get("write_ranges", [])
            for r in ranges:
                rect = parse_a1(r)
                if rect is None or rect.sheet is None:
                    errors.append(f"{did}: write range '{r}' is not A1 notation with a tab name")
            tab = d.get("csv_tab")
            for name, spec in d.get("fields", {}).items():
                rect = parse_a1(spec.get("cell", ""))
                if rect is None or rect.sheet is None or (rect.c1, rect.r1) != (rect.c2, rect.r2):
                    errors.append(f"{did}: field '{name}' needs a single cell with a tab name")
                    continue
                if not range_allowed(spec["cell"], ranges):
                    errors.append(f"{did}: field '{name}' ({spec['cell']}) is outside write_ranges")
                if tab and rect.sheet != tab:
                    errors.append(f"{did}: field '{name}' is not on csv_tab '{tab}' (the CSV export only covers the first tab)")
            fields = d.get("fields", {})
            for lim in d.get("limits", []):
                lname = lim.get("name", "?")
                if lim.get("kind") not in LIMIT_KINDS:
                    errors.append(f"{did}: limit '{lname}' kind must be one of {sorted(LIMIT_KINDS)}")
                rect = parse_a1(lim.get("read_from", ""))
                if rect is None or rect.sheet is None or (tab and rect.sheet != tab):
                    errors.append(f"{did}: limit '{lname}' read_from must be a single cell on csv_tab '{tab}'")
                names = lim.get("fields", []) if lim.get("kind") == "budget" else [lim.get("field")]
                for f in names:
                    if f not in fields:
                        errors.append(f"{did}: limit '{lname}' names unknown field '{f}'")
                    elif lim.get("kind") == "capacity" and fields[f].get("list") is None:
                        errors.append(f"{did}: limit '{lname}' needs a list field, '{f}' is single-value")
    changes, ledger_errors = load_changes(root)
    errors.extend(ledger_errors)
    by_id = {d.get("id"): d for d in docs}
    ids = set()
    for c in changes:
        where = f"{LEDGER}:{c.line}"
        if c.id in ids:
            errors.append(f"{where}: duplicate {c.id}")
        ids.add(c.id)
        if not STATE_RE.match(c.state):
            errors.append(f"{where}: {c.id} has invalid state '{c.state}'")
        if c.doc.startswith("char:"):
            import status_calc  # character status inputs in lore/characters (status_calc imports this module)
            errors.extend(f"{where}: {e}" for e in status_calc.ledger_errors(root, c))
            continue
        doc = by_id.get(c.doc)
        if not doc:
            errors.append(f"{where}: {c.id} names unknown document '{c.doc}'")
            continue
        spec = doc.get("fields", {}).get(c.field)
        if spec is None:
            errors.append(f"{where}: {c.id} names unknown field '{c.field}' of {c.doc}")
        elif spec.get("list") is None and c.op not in ("set", "increase"):
            errors.append(f"{where}: {c.id} uses '{c.op}' on single-value field '{c.field}' (use set or increase)")
        elif spec.get("list") is not None and c.op == "increase":
            errors.append(f"{where}: {c.id} uses 'increase' on list field '{c.field}'")
        elif c.op == "increase" and not NUMBER_RE.match(c.value):
            errors.append(f"{where}: {c.id} increase needs a number (negative to refund)")
        elif c.op == "replace" and "->" not in c.value:
            errors.append(f"{where}: {c.id} replace needs 'old -> new'")
    return errors


def cmd_check(root: Path, args) -> int:
    errors = validate(root)
    for e in errors:
        print(f"ERROR: {e}")
    if not args.quiet or errors:
        print(f"external docs check: {len(load_registry(root))} document(s), {len(errors)} error(s)")
    return 1 if errors else 0


def cmd_changed(root: Path, args) -> int:
    doc = require_doc(root, args.id)
    last = load_state(root, doc["id"]).get("modified")
    if last == args.modified:
        print(f"UNCHANGED {doc['id']} (modified {last})")
        return 1
    print(f"CHANGED {doc['id']} (last pulled: {last or 'never'}; now: {args.modified})")
    return 0


def cmd_stage(root: Path, args) -> int:
    doc = require_doc(root, args.id, "doc")
    if doc.get("access") == "none":
        raise SystemExit(f"ERROR: {doc['id']} has access none")
    name = doc.get("ingest_as")
    if not name:
        raise SystemExit(f"ERROR: {doc['id']} has no ingest_as")
    src = Path(args.file)
    state = load_state(root, doc["id"])
    baseline = root / "inbox" / "baselines" / name
    same = baseline.is_file() and [l.rstrip() for l in baseline.read_text(encoding="utf-8").splitlines()] == [
        l.rstrip() for l in src.read_text(encoding="utf-8", errors="replace").splitlines()
    ]
    if args.modified:
        state["modified"] = args.modified
    state["pulled_at"] = now()
    save_state(root, doc["id"], state)
    if same:
        print(f"UNCHANGED {doc['id']}: identical to the tracked baseline; nothing staged")
        return 1
    dest = root / "inbox" / name
    shutil.copyfile(src, dest)
    print(f"STAGED inbox/{name} from {doc['id']}; run the ingest workflow")
    return 0


def cmd_sheet_read(root: Path, args) -> int:
    doc = require_doc(root, args.id, "sheet")
    rows = read_csv(Path(args.csv))
    fields = read_fields(doc, rows)
    state = load_state(root, doc["id"])
    previous = state.get("fields")
    plan = state.get("plan", {})
    changes, _ = load_changes(root)
    if previous is None:
        print(f"FIRST READ of {doc['id']}: {len(fields)} field(s)")
        for k, v in fields.items():
            print(f"  {k}: {v}")
        if args.save:
            state["fields"] = fields
            state["read_at"] = now()
            save_state(root, doc["id"], state)
        return 0
    expected = plan.get("expected", {})
    author: list[tuple[str, str, str]] = []
    for k, v in fields.items():
        if k not in previous:
            print(f"NEW FIELD  {k}: {v!r} (newly registered; baseline only)")
            continue
        old = previous[k]
        if v == old:
            continue
        if k in expected and v == expected[k]:
            print(f"PUSHED  {k}: {old!r} -> {v!r}")
        else:
            author.append((k, old, v))
            print(f"AUTHOR EDIT  {k}: {old!r} -> {v!r}")
    missing = [k for k, v in expected.items() if fields.get(k) != v]
    for k in missing:
        print(f"NOT APPLIED  {k}: expected {expected[k]!r}, sheet has {fields.get(k)!r}")
    if not author and not expected:
        print(f"NO CHANGES in {doc['id']} since the last read")
    if args.save:
        updates = {}
        if plan and not missing:
            for sc, outcome in plan.get("entries", {}).items():
                updates[sc] = f"{outcome} {today()}"
        if updates:
            set_states(root, updates)
            print(f"marked {', '.join(sorted(updates))}")
        if author:
            n = next_sc(changes)
            with (root / LEDGER).open("a", encoding="utf-8", newline="\n") as fh:
                for k, old, new in author:
                    spec = doc["fields"][k]
                    if spec.get("list") is not None:
                        before, after = split_list(old, spec["list"]), split_list(new, spec["list"])
                        ops = [("add", i) for i in after if i not in before] + [("remove", i) for i in before if i not in after]
                    else:
                        ops = [("set", new)]
                    for op, value in ops:
                        fh.write(f"- SC-{n:03d} | - | {doc['id']} | {k} | {op} {value} | from-sheet {today()}\n")
                        print(f"recorded SC-{n:03d} {k} {op} {value} (author edit; the sheet wins)")
                        n += 1
        state["fields"] = fields
        state["read_at"] = now()
        if not missing:
            state.pop("plan", None)
        save_state(root, doc["id"], state)
    return 1 if missing else 0


def cmd_plan_push(root: Path, args) -> int:
    doc = require_doc(root, args.id, "sheet")
    if doc.get("access") != "read-write":
        raise SystemExit(f"ERROR: {doc['id']} is {doc.get('access')}; the project may not write it")
    rows = read_csv(Path(args.csv))
    current = read_fields(doc, rows)
    state = load_state(root, doc["id"])
    if state.get("fields") is None:
        print("ERROR: no previous read of this sheet. Run sheet-read --save first.")
        return 2
    if state["fields"] != current:
        print("ERROR: the sheet changed since the last read. Run sheet-read --save first so author edits are recorded (the sheet wins).")
        return 2
    changes, errors = load_changes(root)
    if errors:
        print("\n".join(f"ERROR: {e}" for e in errors))
        return 2
    pending = [c for c in changes if c.doc == doc["id"] and c.state == "pending"]
    # Limited fields (point buy, limited titles) depend on values the sheet computes from the other fields
    # (level, titles, class...). Push the other fields first, re-read, then the limited ones.
    limited = {f for lim in doc.get("limits", []) for f in (lim.get("fields") or [lim.get("field")]) if f}
    others = [c for c in pending if c.field not in limited]
    deferred = [c for c in pending if c.field in limited] if others else []
    values = dict(current)
    entries = {}
    for c in pending:
        if c in deferred:
            continue
        spec = doc["fields"][c.field]
        before = values[c.field]
        try:
            values[c.field] = apply_op(before, spec, c.op, c.value)
        except ValueError as exc:
            print(f"ERROR: {c.id}: {exc}")
            return 2
        entries[c.id] = "applied" if values[c.field] != before else "already-present"
    problems = check_limits(doc, rows, current, values)
    if problems:
        for p in problems:
            print(f"LIMIT: {p}")
        print("Nothing planned. Fix the pending changes in ledgers/status-changes.md (or ask the author) and plan again.")
        return 3
    writes = [{"range": doc["fields"][k]["cell"], "values": [[cell_json(v)]]} for k, v in values.items() if v != current[k]]
    expected = {k: v for k, v in values.items() if v != current[k]}
    for w in writes:
        if not range_allowed(w["range"], doc.get("write_ranges", [])):
            print(f"ERROR: {w['range']} is outside write_ranges")
            return 2
    state["plan"] = {"entries": entries, "expected": expected, "planned_at": now()}
    save_state(root, doc["id"], state)
    result = {"spreadsheetId": doc["file_id"], "writes": writes, "entries": entries}
    if deferred:
        result["deferred"] = [c.id for c in deferred]
        result["note"] = "Limited fields wait for this push: after it, re-read the sheet (sheet-read --save) and run plan-push again."
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


def md_cell(value: str) -> str:
    return value.replace("|", "\\|").replace("\n", " ").strip()


def cmd_snapshot(root: Path, args) -> int:
    doc = require_doc(root, args.id, "sheet")
    if not re.match(r"^ep-\d{3,}$", args.ep):
        raise SystemExit("ERROR: installment must look like ep-NNN")
    out_dir = root / doc.get("snapshots", "manuscript/status")
    out = out_dir / f"{args.ep}-{args.point}.md"
    prose = root / "manuscript" / "installments" / f"{args.ep}.md"
    if out.is_file() and prose.is_file() and L.read_installment_meta(prose).get("status") == "published":
        raise SystemExit(f"ERROR: {args.ep} is published; its snapshot is locked")
    rows = read_csv(Path(args.csv))
    while rows and not any(c.strip() for c in rows[-1]):
        rows.pop()
    width = max((max((i + 1 for i, c in enumerate(r) if c.strip()), default=0) for r in rows), default=0)
    tab = doc.get("csv_tab", "first tab")
    lines = [
        "---",
        f"installment: {args.ep}",
        f"point: {args.point}",
        f"document: {doc['id']}",
        f"source: \"{doc.get('title', '')}\" > {tab}",
        f"taken_at: {now()}",
        "---",
        "",
        f"# Status at the {args.point} of {args.ep}",
        "",
        "Plain values from the sheet (formulas resolved). Generated by `external_docs.py snapshot`; do not edit.",
        "",
        "| Row | " + " | ".join(col_letters(i) for i in range(1, width + 1)) + " |",
        "| --- |" + " --- |" * width,
    ]
    for n, row in enumerate(rows, 1):
        cells = [md_cell(row[i]) if i < len(row) else "" for i in range(width)]
        if any(cells):
            lines.append(f"| {n} | " + " | ".join(cells) + " |")
    out_dir.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    print(f"SNAPSHOT {out.relative_to(root).as_posix()}")
    return 0


def cmd_pending(root: Path, args) -> int:
    changes, errors = load_changes(root)
    pending = [c for c in changes if c.state == "pending"]
    for c in pending:
        print(f"{c.id} {c.where} {c.doc} {c.field}: {c.op} {c.value}")
    if not pending and not args.quiet:
        print("No pending status changes.")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--root", default=None)
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("list")
    p = sub.add_parser("check"); p.add_argument("--quiet", action="store_true")
    p = sub.add_parser("changed"); p.add_argument("id"); p.add_argument("modified")
    p = sub.add_parser("stage"); p.add_argument("id"); p.add_argument("file"); p.add_argument("--modified")
    p = sub.add_parser("sheet-read"); p.add_argument("id"); p.add_argument("csv"); p.add_argument("--save", action="store_true")
    p = sub.add_parser("plan-push"); p.add_argument("id"); p.add_argument("csv")
    p = sub.add_parser("snapshot"); p.add_argument("id"); p.add_argument("csv"); p.add_argument("ep"); p.add_argument("point", choices=["start", "end"])
    p = sub.add_parser("pending"); p.add_argument("--quiet", action="store_true")
    args = parser.parse_args(argv)
    root = Path(args.root).resolve() if args.root else L.find_root()
    return {
        "list": cmd_list,
        "check": cmd_check,
        "changed": cmd_changed,
        "stage": cmd_stage,
        "sheet-read": cmd_sheet_read,
        "plan-push": cmd_plan_push,
        "snapshot": cmd_snapshot,
        "pending": cmd_pending,
    }[args.cmd](root, args)


if __name__ == "__main__":
    raise SystemExit(main())
