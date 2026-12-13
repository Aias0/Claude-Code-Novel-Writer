#!/usr/bin/env python3
"""Deterministic helper for the lore store. See .agents/reference/lore-format.md.

Commands:
  index                  rebuild planning/lore-index.json (fails on alias collisions / duplicate IDs)
  lookup <name>          resolve a name or alias and print the entity with its facts
  find <text> [--min R]  fuzzy-search fact text across all lore (dedupe aid)
  next-id <slug>         print the next unused fact ID for an entity (or 'ideas', 'timeline', ...)
  check                  validate the whole store, ledgers, and the canon lock
  manifest has <file>    exit 0 if the file's content was already ingested, else 1
  manifest add <file>    record the file's content hash as ingested
  baseline diff <file>   tracked document: show only what changed since the last ingested copy,
                         by section, with the facts that cite each changed section
  baseline save <file>   store this copy as the tracked document's new baseline (--aka OLDNAME for a former name);
                         an archive suffix -YYYYMMDD-HHMM in the file name is ignored
  baseline list          list tracked documents
"""

from __future__ import annotations

import argparse
import difflib
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import lorelib as L  # noqa: E402

try:
    sys.stdout.reconfigure(encoding="utf-8")
except AttributeError:
    pass


def now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def build_index(root: Path) -> tuple[dict, list[str]]:
    entities = L.load_entities(root)
    errors: list[str] = []
    index = {"generated_at": now(), "entities": {}, "aliases": {}, "facts": {}}
    for ent in entities:
        errors.extend(ent.errors)
        rel = ent.path.relative_to(root).as_posix()
        index["entities"][ent.id] = {"file": rel, "type": ent.type, "name": ent.name, "aliases": ent.aliases}
        names = [ent.name, *ent.aliases] if ent.type not in L.SPECIAL_FILES.values() else []
        seen_here = set()
        for alias in names:
            key = L.normalize_alias(alias)
            if not key or key in seen_here:
                continue
            seen_here.add(key)
            owner = index["aliases"].get(key)
            if owner and owner != ent.id:
                errors.append(f"alias collision: '{alias}' is used by {owner} and {ent.id}")
            else:
                index["aliases"][key] = ent.id
        for fact in ent.facts:
            prefix = fact.id.split("#")[0]
            if prefix != ent.slug:
                errors.append(f"{rel}:{fact.line}: fact {fact.id} does not belong to slug '{ent.slug}'")
            if fact.id in index["facts"]:
                errors.append(f"duplicate fact ID {fact.id} in {rel}:{fact.line} and {index['facts'][fact.id]['file']}")
                continue
            index["facts"][fact.id] = {
                "file": rel,
                "line": fact.line,
                "status": fact.prov.status,
                "sources": fact.prov.sources,
                "secret": fact.prov.secret,
                "flags": sorted(fact.prov.flags),
            }
    return index, errors


def write_index(root: Path, index: dict) -> Path:
    out = root / "planning" / "lore-index.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(index, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return out


def cmd_index(root: Path, args) -> int:
    index, errors = build_index(root)
    out = write_index(root, index)
    if not args.quiet:
        print(f"Indexed {len(index['entities'])} entities, {len(index['facts'])} facts, {len(index['aliases'])} aliases -> {out.relative_to(root).as_posix()}")
    for err in errors:
        print(f"ERROR: {err}", file=sys.stderr)
    return 1 if errors else 0


def resolve(root: Path, name: str) -> list[str]:
    index, _ = build_index(root)
    key = L.normalize_alias(name)
    if key in index["aliases"]:
        return [index["aliases"][key]]
    if name in index["entities"]:
        return [name]
    candidates = difflib.get_close_matches(key, list(index["aliases"]), n=5, cutoff=0.75)
    partial = [a for a in index["aliases"] if key and (key in a.split() or (len(key) > 3 and key in a))]
    ids = []
    for alias in candidates + partial:
        ent = index["aliases"][alias]
        if ent not in ids:
            ids.append(ent)
    return ids


def cmd_lookup(root: Path, args) -> int:
    key = L.normalize_alias(args.name)
    index, _ = build_index(root)
    exact = index["aliases"].get(key) or (args.name if args.name in index["entities"] else None)
    if not exact:
        maybe = resolve(root, args.name)
        if maybe:
            print(f"NO EXACT MATCH for '{args.name}'. Possible entities: {', '.join(maybe)}")
        else:
            print(f"NOT FOUND: '{args.name}'")
        return 1
    meta = index["entities"][exact]
    print(f"{exact}  ({meta['file']})")
    print(f"name: {meta['name']}")
    print(f"aliases: {', '.join(meta['aliases']) or '-'}")
    if not args.brief:
        ent = L.parse_entity(root, root / meta["file"])
        for fact in ent.facts:
            print(f"  [{fact.id}] {fact.text}  {{{fact.prov.raw}}}")
    return 0


REF_LINKS_RE = re.compile(r"\s*\(see \[DotF (?:wiki|Book \d+)[^\]]*\]\([^)]*\)(?:, \[DotF (?:wiki|Book \d+)[^\]]*\]\([^)]*\))*\)")


def cmd_find(root: Path, args) -> int:
    needle = args.text.lower()
    words = set(re.findall(r"\w+", needle))
    hits = []
    for ent in L.load_entities(root):
        for fact in ent.facts:
            hay = REF_LINKS_RE.sub("", fact.text).lower()  # generated reference links are not fact content
            ratio = difflib.SequenceMatcher(None, needle, hay).ratio()
            overlap = len(words & set(re.findall(r"\w+", hay))) / max(1, len(words))
            score = max(ratio, overlap)
            if needle in hay:
                score = 1.0
            if score >= args.min:
                hits.append((score, fact.id, ent.path.relative_to(root).as_posix(), fact.text))
    for score, fid, rel, text in sorted(hits, reverse=True)[: args.limit]:
        print(f"{score:.2f}  [{fid}] {text}  ({rel})")
    return 0 if hits else 1


def cmd_next_id(root: Path, args) -> int:
    slug = args.slug.split(".")[-1]
    highest = 0
    pattern = re.compile(r"\[" + re.escape(slug) + r"#(\d{3,})\]")
    for path in L.iter_lore_files(root):
        for match in pattern.finditer(path.read_text(encoding="utf-8")):
            highest = max(highest, int(match.group(1)))
    # Also consider IDs recorded in the ingest log, so deleted/superseded IDs are never reused.
    log = root / "ingest-log.md"
    if log.is_file():
        for match in re.finditer(re.escape(slug) + r"#(\d{3,})", log.read_text(encoding="utf-8")):
            highest = max(highest, int(match.group(1)))
    print(f"{slug}#{highest + 1:03d}")
    return 0


def load_published(root: Path) -> dict[str, Path]:
    found = {}
    for path in sorted((root / "manuscript" / "installments").glob("ep-*.md")):
        meta = L.read_installment_meta(path)
        if meta.get("status") == "published":
            found[path.stem] = path
    return found


def cmd_check(root: Path, args) -> int:
    index, errors = build_index(root)
    warnings: list[str] = []
    for fid, fact in index["facts"].items():
        status = fact["status"]
        where = f"{fact['file']}:{fact['line']}"
        if not L.STATUS_RE.match(status):
            errors.append(f"{where}: {fid} has invalid status '{status}'")
        if not fact["sources"]:
            errors.append(f"{where}: {fid} has no source")
        is_ideas = fact["file"] == "lore/ideas.md"
        if is_ideas and status != "idea":
            errors.append(f"{where}: {fid} is in ideas.md but tagged '{status}' (ideas are never canon)")
        if not is_ideas and status == "idea":
            errors.append(f"{where}: {fid} is tagged 'idea' outside lore/ideas.md")
        for flag in fact["flags"]:
            if flag not in L.KNOWN_FLAGS:
                errors.append(f"{where}: {fid} has unknown provenance field '{flag}' (a '|' inside a source? write it as '/')")

    published = load_published(root)
    for fid, fact in index["facts"].items():
        if fact["status"].startswith("published:"):
            ep = fact["status"].split(":", 1)[1]
            if ep not in published:
                warnings.append(f"{fid} is tagged {fact['status']} but {ep} is not a published installment")

    lock_path = root / "ledgers" / "canon-lock.json"
    try:
        lock = json.loads(lock_path.read_text(encoding="utf-8")) if lock_path.is_file() else {}
    except json.JSONDecodeError as exc:
        errors.append(f"ledgers/canon-lock.json is not valid JSON: {exc}")
        lock = {}
    retcons = L.load_retcons(root)
    for ep, entry in lock.items():
        path = root / "manuscript" / "installments" / f"{ep}.md"
        if not path.is_file():
            errors.append(f"canon lock: published installment {ep} is missing")
        elif L.sha256_file(path) != entry.get("sha256") and ep not in retcons:
            errors.append(f"canon lock: published installment {ep} changed since it was locked (no approved retcon)")
        locked_facts = entry.get("facts", {})
        for fid, line in locked_facts.items():
            meta = index["facts"].get(fid)
            if not meta and fid not in retcons:
                errors.append(f"canon lock: published fact {fid} was removed")
            elif meta and fid not in retcons:
                current = (root / meta["file"]).read_text(encoding="utf-8").splitlines()[meta["line"] - 1].rstrip()
                if current != line:
                    errors.append(f"canon lock: published fact {fid} was altered")
    for ep in published:
        if ep not in lock:
            warnings.append(f"{ep} is published but not yet locked; run ./sync-state.sh")

    for name in ("threads.md", "reveals.md", "hooks.md", "retcons.md"):
        if not (root / "ledgers" / name).is_file():
            errors.append(f"missing ledger: ledgers/{name}")
    for name in ("questions.md", "ingest-log.md"):
        if not (root / name).is_file():
            errors.append(f"missing file: {name}")

    for item in errors:
        print(f"ERROR: {item}")
    for item in warnings:
        print(f"WARN: {item}")
    if not args.quiet or errors:
        print(f"lore check: {len(index['entities'])} entities, {len(index['facts'])} facts, {len(errors)} error(s), {len(warnings)} warning(s)")
    return 1 if errors else 0


def manifest_path(root: Path) -> Path:
    return root / "inbox" / ".manifest.json"


def load_manifest(root: Path) -> dict:
    path = manifest_path(root)
    try:
        return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    except json.JSONDecodeError:
        return {}


def cmd_manifest(root: Path, args) -> int:
    target = Path(args.file)
    if not target.is_file():
        print(f"ERROR: no such file: {target}", file=sys.stderr)
        return 2
    digest = L.sha256_file(target)
    manifest = load_manifest(root)
    if args.action == "has":
        if digest in manifest:
            print(f"ALREADY INGESTED sha256:{digest[:12]} ({manifest[digest].get('name')} at {manifest[digest].get('ingested_at')})")
            return 0
        print(f"NEW sha256:{digest[:12]}")
        return 1
    manifest[digest] = {"name": target.name, "ingested_at": now()}
    manifest_path(root).write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    print(f"RECORDED sha256:{digest[:12]} {target.name}")
    return 0


def baseline_dir(root: Path) -> Path:
    return root / "inbox" / "baselines"


def load_baselines(root: Path) -> dict:
    path = baseline_dir(root) / "index.json"
    try:
        return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    except json.JSONDecodeError:
        return {}


ARCHIVE_SUFFIX = re.compile(r"-\d{8}-\d{4}(?=\.[^.]+$|$)")


def document_name(file_name: str) -> str:
    """The tracked document name of a file: drops the -YYYYMMDD-HHMM suffix the ingest workflow adds when it
    archives a copy into inbox/processed/ next to an older copy of the same name."""
    return ARCHIVE_SUFFIX.sub("", file_name)


def find_baseline(root: Path, name: str) -> tuple[str, dict] | None:
    """Return (tracked document name, index entry) for a file name or any of its former names."""
    index = load_baselines(root)
    if name in index:
        return name, index[name]
    for doc, entry in index.items():
        if name in entry.get("aka", []):
            return doc, entry
    return None


def read_lines(path: Path) -> list[str]:
    return [line.rstrip() for line in path.read_text(encoding="utf-8", errors="replace").replace("\r\n", "\n").split("\n")]


def facts_by_section(root: Path, doc_names: list[str]) -> dict[str, list[str]]:
    """Map section path -> fact IDs whose sources cite that section of the tracked document (under any of its names)."""
    found: dict[str, list[str]] = {}
    for ent in L.load_entities(root):
        for fact in ent.facts:
            for src in fact.prov.sources:
                for name in doc_names:
                    if src == name or src.startswith(name + " > "):
                        section = src[len(name) + 3:] if src != name else ""
                        found.setdefault(section, []).append(fact.id)
    return found


def citing(sections: dict[str, list[str]], path: str, headings: set[str]) -> list[str]:
    """Facts citing a section, including anchors that go deeper than its headings (bold labels and the like),
    but not facts that belong to one of its sub-headings."""
    ids: list[str] = []
    for section, fact_ids in sections.items():
        if section != path and not (path and section.startswith(path + " > ")):
            continue
        owner = max((h for h in headings if h == section or (h and section.startswith(h + " > "))), key=len, default="")
        if section == path or owner == path:
            ids.extend(fid for fid in fact_ids if fid not in ids)
    return ids


def line_range(a: int, b: int) -> str:
    return f"{a + 1}-{b}" if b > a else f"after {a}"


def cmd_baseline(root: Path, args) -> int:
    if args.action == "list":
        index = load_baselines(root)
        if not index:
            print("No tracked documents.")
        for doc, entry in sorted(index.items()):
            aka = f" (formerly: {', '.join(entry['aka'])})" if entry.get("aka") else ""
            print(f"{doc}{aka}  sha256:{entry.get('sha256', '')[:12]}  saved {entry.get('saved_at', '?')}")
        return 0

    target = Path(args.file)
    if not target.is_file():
        print(f"ERROR: no such file: {target}", file=sys.stderr)
        return 2

    if args.action == "save":
        bdir = baseline_dir(root)
        bdir.mkdir(parents=True, exist_ok=True)
        index = load_baselines(root)
        doc = document_name(target.name)
        found = find_baseline(root, doc)
        entry = index.pop(found[0], {}) if found else {}
        # archived copies (Name-YYYYMMDD-HHMM.md) are the same document, never a former name
        aka = [name for name in entry.get("aka", []) if document_name(name) != doc]
        stray = index.pop(target.name, None) if target.name != doc else None  # tracked by mistake under the archive name
        if stray is not None and (bdir / target.name).is_file():
            (bdir / target.name).unlink()
        if found and found[0] != doc:
            aka.append(found[0])
            old_copy = bdir / found[0]
            if old_copy.is_file():
                old_copy.unlink()
        for name in args.aka or []:
            if document_name(name) == doc:
                continue
            aka.append(name)
            if name in index:  # the former name was tracked on its own: fold it into this document
                aka.extend(index.pop(name).get("aka", []))
                if (bdir / name).is_file():
                    (bdir / name).unlink()
        digest = L.sha256_file(target)
        (bdir / doc).write_bytes(target.read_bytes())
        index[doc] = {"sha256": digest, "saved_at": now(), "aka": sorted(set(aka))}
        (bdir / "index.json").write_text(json.dumps(index, indent=2, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
        print(f"BASELINE SAVED {doc} sha256:{digest[:12]}" + (f" (formerly: {', '.join(index[doc]['aka'])})" if index[doc]["aka"] else ""))
        return 0

    # diff
    if args.against:
        base_path = Path(args.against)
        doc_names = [target.name, base_path.name]
    else:
        found = find_baseline(root, target.name) or find_baseline(root, document_name(target.name))
        if not found:
            print(f"NO BASELINE for {target.name}: this is not a tracked document. Ingest the whole file.")
            return 3
        doc, entry = found
        base_path = baseline_dir(root) / doc
        doc_names = [doc, *entry.get("aka", [])]
        if target.name not in doc_names:
            doc_names.insert(0, target.name)
    if not base_path.is_file():
        print(f"ERROR: baseline copy missing: {base_path}", file=sys.stderr)
        return 2
    old, new = read_lines(base_path), read_lines(target)
    print(f"BASELINE {base_path.as_posix()}  ->  {target.as_posix()}")
    if old == new:
        print("UNCHANGED: no differences (line endings and trailing spaces ignored). Nothing to ingest.")
        return 0

    old_paths, new_paths = L.section_paths(old), L.section_paths(new)
    sections = facts_by_section(root, doc_names)
    headings = set(old_paths) | set(new_paths)
    matcher = difflib.SequenceMatcher(None, old, new, autojunk=False)
    opcodes = matcher.get_opcodes()

    renamed: dict[str, str] = {}
    for tag, i1, i2, j1, j2 in opcodes:
        if tag == "equal":
            for i, j in zip(range(i1, i2), range(j1, j2)):
                if old[i].strip() and old_paths[i] != new_paths[j]:
                    renamed.setdefault(old_paths[i], new_paths[j])

    removed = {}
    added = {}
    for tag, i1, i2, j1, j2 in opcodes:
        if tag in ("delete", "replace"):
            for i in range(i1, i2):
                if old[i].strip():
                    removed.setdefault(old[i].strip(), []).append(i)
        if tag in ("insert", "replace"):
            for j in range(j1, j2):
                if new[j].strip():
                    added.setdefault(new[j].strip(), []).append(j)
    moved_old, moved_new, moves = set(), set(), []
    for text, olds in removed.items():
        news = added.get(text, [])
        for i, j in zip(olds, news):
            moved_old.add(i)
            moved_new.add(j)
            moves.append((i, j))

    hunks = []
    for tag, i1, i2, j1, j2 in opcodes:
        if tag == "equal":
            continue
        minus = [i for i in range(i1, i2) if old[i].strip() and i not in moved_old]
        plus = [j for j in range(j1, j2) if new[j].strip() and j not in moved_new]
        if not minus and not plus:
            continue
        kind = "CHANGED" if minus and plus else ("REMOVED" if minus else "ADDED")
        hunks.append((kind, minus, plus, i1, i2, j1, j2))

    n_minus = sum(len(h[1]) for h in hunks)
    n_plus = sum(len(h[2]) for h in hunks)
    print(f"CHANGES: {len(hunks)} hunk(s), +{n_plus} / -{n_minus} line(s), {len(moves)} moved line(s), {len(renamed)} renamed/moved section(s)")
    print(f"Document names for source anchors: {', '.join(doc_names)} (cite new facts as '{target.name} > <section>')")
    content_lines = sum(1 for line in new if line.strip()) or 1
    if (n_plus + n_minus) > content_lines:
        print("NOTE: most of the document changed; a full ingest may be simpler than working hunk by hunk.")

    for old_path, new_path in renamed.items():
        print(f"\n@@ SECTION RENAMED/MOVED  {old_path or '(top)'}  ->  {new_path or '(top)'}")
        ids = citing(sections, old_path, headings)
        print(f"   facts citing the old path: {', '.join(ids) if ids else 'none'}")

    for number, (kind, minus, plus, i1, i2, j1, j2) in enumerate(hunks, 1):
        paths = []
        for i in minus:
            path = old_paths[i]
            if renamed.get(path) in [new_paths[j] for j in plus]:
                path = renamed[path]  # the rename is reported separately
            if path not in paths:
                paths.append(path)
        for j in plus:
            if new_paths[j] not in paths:
                paths.append(new_paths[j])
        print(f"\n@@ H{number} {kind}  {' | '.join(p or '(top)' for p in paths)}  (old lines {line_range(i1, i2)}, new lines {line_range(j1, j2)})")
        for i in minus:
            print(f"- {old[i]}")
        for j in plus:
            print(f"+ {new[j]}")
        for path in paths:
            ids = citing(sections, path, headings)
            former = [o for o, n in renamed.items() if n == path]
            for name in former:
                ids += [fid for fid in citing(sections, name, headings) if fid not in ids]
            label = f"{path or '(top)'}" + (f" (formerly '{former[0]}')" if former else "")
            print(f"   facts citing '{label}': {', '.join(ids) if ids else 'none'}")

    if moves:
        print("\n@@ MOVED LINES (identical text, new position)")
        for i, j in moves:
            where = "same section" if old_paths[i] == new_paths[j] else f"{old_paths[i] or '(top)'} -> {new_paths[j] or '(top)'}"
            print(f"   old {i + 1} -> new {j + 1} ({where}): {old[i].strip()[:100]}")
    return 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--root", default=None, help="workspace root (default: auto-detect)")
    sub = parser.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("index"); p.add_argument("--quiet", action="store_true")
    p = sub.add_parser("lookup"); p.add_argument("name"); p.add_argument("--brief", action="store_true")
    p = sub.add_parser("find"); p.add_argument("text"); p.add_argument("--min", type=float, default=0.6); p.add_argument("--limit", type=int, default=15)
    p = sub.add_parser("next-id"); p.add_argument("slug")
    p = sub.add_parser("check"); p.add_argument("--quiet", action="store_true")
    p = sub.add_parser("manifest"); p.add_argument("action", choices=["has", "add"]); p.add_argument("file")
    p = sub.add_parser("baseline", help="tracked documents: diff a new copy against the last ingested one, or save it")
    p.add_argument("action", choices=["diff", "save", "list"])
    p.add_argument("file", nargs="?")
    p.add_argument("--against", help="diff: compare with this file instead of the saved baseline")
    p.add_argument("--aka", action="append", help="save: a former name of this document (repeatable)")
    args = parser.parse_args(argv)
    if args.cmd == "baseline" and args.action != "list" and not args.file:
        parser.error("baseline diff/save needs a file")
    root = Path(args.root).resolve() if args.root else L.find_root()
    handler = {
        "index": cmd_index,
        "lookup": cmd_lookup,
        "find": cmd_find,
        "next-id": cmd_next_id,
        "check": cmd_check,
        "manifest": cmd_manifest,
        "baseline": cmd_baseline,
    }[args.cmd]
    return handler(root, args)


if __name__ == "__main__":
    raise SystemExit(main())
