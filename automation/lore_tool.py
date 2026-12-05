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


def cmd_find(root: Path, args) -> int:
    needle = args.text.lower()
    words = set(re.findall(r"\w+", needle))
    hits = []
    for ent in L.load_entities(root):
        for fact in ent.facts:
            hay = fact.text.lower()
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
    args = parser.parse_args(argv)
    root = Path(args.root).resolve() if args.root else L.find_root()
    handler = {
        "index": cmd_index,
        "lookup": cmd_lookup,
        "find": cmd_find,
        "next-id": cmd_next_id,
        "check": cmd_check,
        "manifest": cmd_manifest,
    }[args.cmd]
    return handler(root, args)


if __name__ == "__main__":
    raise SystemExit(main())
