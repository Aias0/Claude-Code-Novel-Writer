#!/usr/bin/env python3
"""Synchronise derived series state from source files.

Writes:
  planning/series-status.json   arcs, installments, statuses, word counts, next action, ledger counts
  planning/lore-index.json      via lore_tool index
  ledgers/canon-lock.json       append-only lock of published installments and their published facts
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import lore_tool  # noqa: E402
import lorelib as L  # noqa: E402

try:
    sys.stdout.reconfigure(encoding="utf-8")
except AttributeError:
    pass

EP_RE = re.compile(r"^ep-(\d{3,})$")


def now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def count_status(path: Path, status: str) -> int:
    if not path.is_file():
        return 0
    return len(re.findall(rf"^\s*-\s*status:\s*{status}\b", path.read_text(encoding="utf-8"), flags=re.M))


def collect(root: Path) -> tuple[dict, list[str]]:
    warnings: list[str] = []
    eps: dict[str, dict] = {}
    for kind in ("outlines", "installments"):
        for path in sorted((root / "manuscript" / kind).glob("ep-*.md")):
            if not EP_RE.match(path.stem):
                warnings.append(f"ignored file with non-standard name: {path.relative_to(root).as_posix()}")
                continue
            meta = L.read_installment_meta(path)
            row = eps.setdefault(path.stem, {"id": path.stem, "arc": "", "title": "", "status": "idea", "words": 0})
            row["arc"] = meta.get("arc") or row["arc"]
            row["title"] = meta.get("title") or row["title"]
            row[kind[:-1] + "_file"] = path.relative_to(root).as_posix()
            status = meta.get("status", "")
            if status not in L.INSTALLMENT_STATUSES:
                warnings.append(f"{path.relative_to(root).as_posix()}: unknown status '{status}'")
                continue
            if kind == "outlines" and status not in ("idea", "outlined"):
                warnings.append(f"{path.relative_to(root).as_posix()}: outlines may only be idea/outlined (found '{status}')")
            if kind == "installments":
                if status in ("idea", "outlined"):
                    warnings.append(f"{path.relative_to(root).as_posix()}: prose file has status '{status}'; use drafted or later")
                row["words"] = L.word_count(meta.get("_body", ""))
                for key in ("scheduled_for", "published_at", "url"):
                    if meta.get(key):
                        row[key] = meta[key]
                row["status"] = status
            elif "installment_file" not in row:
                row["status"] = status
            if (root / "manuscript" / "recaps" / f"{path.stem}.md").is_file():
                row["recap_file"] = f"manuscript/recaps/{path.stem}.md"
    for row in eps.values():
        if row["status"] == "published" and "recap_file" not in row:
            warnings.append(f"{row['id']} is published but has no recap in manuscript/recaps/")

    arcs = {}
    for path in sorted((root / "series" / "arcs").glob("arc-*.md")):
        meta = L.read_installment_meta(path)
        arc_id = meta.get("id") or path.stem.split("-")[0] + "-" + path.stem.split("-")[1]
        arcs[arc_id] = {"id": arc_id, "title": meta.get("title", ""), "status": meta.get("status", ""), "file": path.relative_to(root).as_posix(), "installments": []}
    ordered = sorted(eps.values(), key=lambda r: int(EP_RE.match(r["id"]).group(1)))
    for row in ordered:
        if row["arc"]:
            arcs.setdefault(row["arc"], {"id": row["arc"], "title": "", "status": "", "file": "", "installments": []})["installments"].append(row["id"])

    next_action = "plan the series (/plan-series) or an arc (/plan-arc)"
    for row in ordered:
        if row["status"] == "published":
            continue
        verb = {
            "idea": "outline",
            "outlined": "draft (/write-installment)",
            "drafted": "revise or publish",
            "revised": "publish (/publish-installment)",
            "scheduled": f"publish on {row.get('scheduled_for', 'its scheduled date')}",
        }[row["status"]]
        next_action = f"{row['id']}: {verb}"
        break
    else:
        if ordered:
            next_action = "all planned installments are published; plan the next arc (/plan-arc)"

    inbox = [p.name for p in (root / "inbox").glob("*") if p.is_file() and not p.name.startswith(".")]
    status = {
        "generated_at": now(),
        "totals": {
            "installments": len(ordered),
            "published": sum(1 for r in ordered if r["status"] == "published"),
            "words_drafted": sum(r["words"] for r in ordered),
            "words_published": sum(r["words"] for r in ordered if r["status"] == "published"),
        },
        "next_action": next_action,
        "arcs": list(arcs.values()),
        "installments": ordered,
        "open_threads": count_status(root / "ledgers" / "threads.md", "open"),
        "open_questions": count_status(root / "questions.md", "open"),
        "inbox_pending": inbox,
        "warnings": warnings,
    }
    return status, warnings


def update_canon_lock(root: Path, status: dict) -> list[str]:
    """Append-only: lock newly published installments and newly published facts.
    Locked hashes/lines change only for IDs listed in ledgers/retcons.md."""
    notes: list[str] = []
    path = root / "ledgers" / "canon-lock.json"
    try:
        lock = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    except json.JSONDecodeError:
        raise SystemExit("ERROR: ledgers/canon-lock.json is not valid JSON; repair it before syncing.")
    retcons = L.load_retcons(root)
    published_facts: dict[str, dict[str, str]] = {}
    for ent in L.load_entities(root):
        lines = ent.path.read_text(encoding="utf-8").splitlines()
        for fact in ent.facts:
            if fact.prov.status.startswith("published:"):
                ep = fact.prov.status.split(":", 1)[1]
                body_line = next((l.rstrip() for l in lines if f"[{fact.id}]" in l), fact.raw.rstrip())
                published_facts.setdefault(ep, {})[fact.id] = body_line
    changed = False
    for row in status["installments"]:
        if row["status"] != "published" or "installment_file" not in row:
            continue
        ep = row["id"]
        digest = L.sha256_file(root / row["installment_file"])
        entry = lock.get(ep)
        if entry is None:
            lock[ep] = {"sha256": digest, "locked_at": now(), "facts": published_facts.get(ep, {})}
            notes.append(f"locked {ep}")
            changed = True
            continue
        if entry.get("sha256") != digest and ep in retcons:
            entry["sha256"] = digest
            entry.setdefault("retcons", []).append(now())
            notes.append(f"re-locked {ep} after approved retcon")
            changed = True
        facts = entry.setdefault("facts", {})
        for fid, line in published_facts.get(ep, {}).items():
            if fid not in facts:
                facts[fid] = line
                notes.append(f"locked fact {fid}")
                changed = True
            elif facts[fid] != line and fid in retcons:
                facts[fid] = line
                notes.append(f"re-locked fact {fid} after approved retcon")
                changed = True
    if changed or not path.is_file():
        path.write_text(json.dumps(lock, indent=2, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    return notes


def main() -> int:
    parser = argparse.ArgumentParser(description="Synchronise derived series state")
    parser.add_argument("--quiet", action="store_true")
    args = parser.parse_args()
    root = L.find_root()
    (root / "planning").mkdir(exist_ok=True)
    status, warnings = collect(root)
    lock_notes = update_canon_lock(root, status)
    index, index_errors = lore_tool.build_index(root)
    lore_tool.write_index(root, index)
    status["lore"] = {"entities": len(index["entities"]), "facts": len(index["facts"]), "errors": index_errors}
    (root / "planning" / "series-status.json").write_text(json.dumps(status, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    if not args.quiet:
        t = status["totals"]
        print("Series state synchronised.")
        print(f"  installments: {t['installments']} ({t['published']} published), words drafted: {t['words_drafted']}")
        print(f"  lore: {len(index['entities'])} entities, {len(index['facts'])} facts")
        print(f"  open threads: {status['open_threads']}, open questions: {status['open_questions']}, inbox: {len(status['inbox_pending'])}")
        print(f"  next: {status['next_action']}")
        for note in lock_notes:
            print(f"  canon lock: {note}")
        for warning in warnings:
            print(f"  WARN: {warning}")
        for err in index_errors:
            print(f"  LORE ERROR: {err}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
