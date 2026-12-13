"""Shared parsing for the serial-fiction workspace.

Implements the format in .agents/reference/lore-format.md. Standard library only.
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from pathlib import Path

ENTITY_DIRS = {
    "characters": "character",
    "locations": "location",
    "factions": "faction",
    "items": "item",
    "systems": "system",
    "world": "world",
}
SPECIAL_FILES = {
    "timeline.md": "timeline",
    "ideas.md": "ideas",
    "references.md": "references",
}
STATUS_RE = re.compile(r"^(published|drafted|outlined):ep-\d{3,}$|^notes$|^idea$")
CANON_ORDER = ["idea", "notes", "outlined", "drafted", "published"]
INSTALLMENT_STATUSES = ["idea", "outlined", "drafted", "revised", "scheduled", "published"]
KNOWN_FLAGS = {"secret", "known_by", "conflict", "supersedes", "superseded_by", "ref"}  # ref: DotF reference anchors (ref_links.py)

FACT_ID = r"[a-z0-9]+(?:-[a-z0-9]+)*#\d{3,}"
LINE_FACT_RE = re.compile(r"^\s*[-*] \[(?P<id>" + FACT_ID + r")\]\s+(?P<text>.*?)\s*\{(?P<prov>[^{}]*)\}\s*$")
BLOCK_FACT_RE = re.compile(r"^(?P<hashes>#{2,6}) \[(?P<id>" + FACT_ID + r")\]\s+(?P<text>.*?)\s*\{(?P<prov>[^{}]*)\}\s*$")
ID_ONLY_RE = re.compile(r"^\s*(?:[-*]|#{2,6}) \[(?P<id>" + FACT_ID + r")\]")
HEADING_RE = re.compile(r"^(?P<hashes>#{1,6})\s")
BULLET_RE = re.compile(r"^[-*] ")
RETCON_RE = re.compile(r"^\s*[-*] (?P<id>ep-\d{3,}|" + FACT_ID + r")\s*:")


def find_root(start: Path | None = None) -> Path:
    here = (start or Path.cwd()).resolve()
    for candidate in [here, *here.parents]:
        if (candidate / "AGENTS.md").is_file() and (candidate / "lore").is_dir():
            return candidate
    return here


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    return sha256_bytes(path.read_bytes())


def normalize_alias(alias: str) -> str:
    text = alias.strip().strip('"').strip("'").lower()
    text = re.sub(r"[‘’]", "'", text)
    text = re.sub(r"^the\s+", "", text)
    text = re.sub(r"[^\w\s'-]", " ", text)
    text = re.sub(r"[-'\s]+", " ", text)
    return text.strip()


def split_inline_list(value: str) -> list[str]:
    value = value.strip()
    if value.startswith("[") and value.endswith("]"):
        value = value[1:-1]
    items, buf, quoted = [], [], False
    for ch in value:
        if ch == '"':
            quoted = not quoted
            continue
        if ch == "," and not quoted:
            items.append("".join(buf).strip())
            buf = []
            continue
        buf.append(ch)
    if "".join(buf).strip():
        items.append("".join(buf).strip())
    return [item for item in items if item]


def parse_front_matter(text: str) -> tuple[dict, str, int]:
    """Return (data, body, body_start_line_index). Supports the YAML subset used by this workspace."""
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return {}, text, 0
    data: dict = {}
    current_list_key = None
    for index in range(1, len(lines)):
        line = lines[index]
        if line.strip() == "---":
            return data, "\n".join(lines[index + 1:]), index + 1
        if current_list_key and re.match(r"^\s+-\s+", line):
            data[current_list_key].append(re.sub(r"^\s+-\s+", "", line).strip().strip('"'))
            continue
        current_list_key = None
        match = re.match(r"^([A-Za-z_][\w-]*):\s*(.*)$", line)
        if not match:
            continue
        key, value = match.group(1), match.group(2)
        value = re.sub(r"\s+#.*$", "", value).strip()
        if value.startswith("["):
            data[key] = split_inline_list(value)
        elif value == "":
            data[key] = []
            current_list_key = key
        else:
            data[key] = value.strip('"').strip("'")
    return {}, text, 0


def scalar(value) -> str:
    if isinstance(value, list):
        return "" if not value else str(value[0])
    return "" if value is None else str(value)


@dataclass
class Provenance:
    status: str = ""
    sources: list[str] = field(default_factory=list)
    flags: dict = field(default_factory=dict)
    raw: str = ""

    @property
    def secret(self) -> bool:
        return "secret" in self.flags

    @property
    def rank(self) -> int:
        base = self.status.split(":")[0]
        return CANON_ORDER.index(base) if base in CANON_ORDER else -1


def parse_provenance(raw: str) -> Provenance:
    parts = [part.strip() for part in raw.split("|")]
    prov = Provenance(raw=raw)
    if parts:
        prov.status = parts[0]
    if len(parts) > 1:
        prov.sources = [s.strip() for s in parts[1].split(";") if s.strip()]
    for part in parts[2:]:
        if ":" in part:
            key, value = part.split(":", 1)
            prov.flags[key.strip()] = value.strip()
        elif part:
            prov.flags[part] = True
    return prov


@dataclass
class Fact:
    id: str
    text: str
    prov: Provenance
    line: int
    kind: str  # "line" or "block"
    raw: str


@dataclass
class Entity:
    path: Path
    id: str
    type: str
    slug: str
    name: str
    aliases: list[str]
    facts: list[Fact]
    errors: list[str]


def expected_type(root: Path, path: Path) -> tuple[str, str]:
    rel = path.relative_to(root / "lore")
    if len(rel.parts) == 1:
        kind = SPECIAL_FILES.get(rel.name, "")
        return kind, path.stem
    return ENTITY_DIRS.get(rel.parts[0], ""), path.stem


def parse_entity(root: Path, path: Path) -> Entity:
    text = path.read_text(encoding="utf-8")
    data, body, offset = parse_front_matter(text)
    errors: list[str] = []
    rel = path.relative_to(root).as_posix()
    exp_type, slug = expected_type(root, path)
    entity_id = scalar(data.get("id"))
    entity_type = scalar(data.get("type"))
    name = scalar(data.get("name"))
    aliases = data.get("aliases") or []
    if isinstance(aliases, str):
        aliases = split_inline_list(aliases)
    if not data:
        errors.append(f"{rel}: missing front matter")
    if exp_type and entity_type != exp_type:
        errors.append(f"{rel}: type '{entity_type}' does not match folder (expected '{exp_type}')")
    if entity_id != f"{exp_type}.{slug}":
        errors.append(f"{rel}: id '{entity_id}' should be '{exp_type}.{slug}'")
    if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", slug):
        errors.append(f"{rel}: slug '{slug}' must be lowercase words joined by hyphens")

    facts: list[Fact] = []
    block_level = None  # heading depth of the open block fact
    in_code = False
    for index, line in enumerate(body.splitlines()):
        lineno = index + offset + 1
        if line.strip().startswith("```"):
            in_code = not in_code
            continue
        if in_code:
            continue
        heading = HEADING_RE.match(line)
        if heading:
            depth = len(heading.group("hashes"))
            if block_level is not None and depth <= block_level:
                block_level = None
            block = BLOCK_FACT_RE.match(line)
            if block:
                facts.append(Fact(block.group("id"), block.group("text"), parse_provenance(block.group("prov")), lineno, "block", line))
                block_level = depth
            elif ID_ONLY_RE.match(line):
                errors.append(f"{rel}:{lineno}: fact heading without provenance {{...}}")
            continue
        if block_level is not None:
            if ID_ONLY_RE.match(line):
                errors.append(f"{rel}:{lineno}: fact line inside block fact (it would be swallowed); add a heading before it")
            continue
        fact = LINE_FACT_RE.match(line)
        if fact:
            facts.append(Fact(fact.group("id"), fact.group("text"), parse_provenance(fact.group("prov")), lineno, "line", line))
        elif ID_ONLY_RE.match(line):
            errors.append(f"{rel}:{lineno}: fact without provenance {{...}} at end of line")
        elif BULLET_RE.match(line):
            errors.append(f"{rel}:{lineno}: bullet outside a block fact has no fact ID")
    return Entity(path, entity_id, entity_type, slug, name, list(aliases), facts, errors)


def iter_lore_files(root: Path):
    lore = root / "lore"
    for name in SPECIAL_FILES:
        if (lore / name).is_file():
            yield lore / name
    for folder in ENTITY_DIRS:
        for path in sorted((lore / folder).glob("*.md")):
            yield path


def load_entities(root: Path) -> list[Entity]:
    return [parse_entity(root, path) for path in iter_lore_files(root)]


def load_retcons(root: Path) -> set[str]:
    path = root / "ledgers" / "retcons.md"
    if not path.is_file():
        return set()
    ids = set()
    for line in path.read_text(encoding="utf-8").splitlines():
        match = RETCON_RE.match(line)
        if match:
            ids.add(match.group("id"))
    return ids


def published_fact_lines(text: str) -> dict[str, str]:
    """Map fact id -> exact line for every fact tagged published in a markdown text."""
    found = {}
    for line in text.splitlines():
        match = LINE_FACT_RE.match(line) or BLOCK_FACT_RE.match(line)
        if match and parse_provenance(match.group("prov")).status.startswith("published:"):
            found[match.group("id")] = line.rstrip()
    return found


def read_installment_meta(path: Path) -> dict:
    data, body, _ = parse_front_matter(path.read_text(encoding="utf-8", errors="replace"))
    meta = {key: scalar(value) for key, value in data.items()}
    meta["_body"] = body
    return meta


def word_count(text: str) -> int:
    return len(re.findall(r"\b[\w'’-]+\b", text))


SOURCE_HEADING_RE = re.compile(r"^(#{1,6})\s+(.*?)\s*#*\s*$")


def heading_title(raw: str) -> str:
    """Normalise a source-document heading for use in a source anchor (see lore-format.md > Source anchors).
    Markdown emphasis and escapes are dropped, a trailing colon is removed, '|' becomes '/' because '|' separates
    provenance fields, and the braces of placeholders ('{BLOODLINE}') are dropped because braces delimit provenance."""
    title = raw.replace("\\", "").replace("{", "").replace("}", "")
    title = re.sub(r"[*_`]+", "", title)
    title = re.sub(r"\s*\|\s*", " / ", title)
    title = re.sub(r"\s+", " ", title).strip().rstrip(":").strip()
    return title


def section_paths(lines: list[str]) -> list[str]:
    """Section path ('A > B > C') in effect at each line of a markdown document."""
    stack: list[tuple[int, str]] = []
    out = []
    in_fence = False
    for line in lines:
        if line.lstrip().startswith("```"):
            in_fence = not in_fence
        match = None if in_fence else SOURCE_HEADING_RE.match(line)
        if match:
            level = len(match.group(1))
            stack = [item for item in stack if item[0] < level] + [(level, heading_title(match.group(2)))]
        out.append(" > ".join(title for _, title in stack if title))
    return out



STATUS_MARKER = "<!-- status_calc.py:"


def generated_status(text: str) -> str | None:
    """The generated '## Status' section of a character file (written by status_calc.py), or None."""
    lines = text.splitlines()
    for i, line in enumerate(lines):
        if line.rstrip() == "## Status":
            end = next((j for j in range(i + 1, len(lines)) if lines[j].startswith(("## ", "# "))), len(lines))
            block = lines[i:end]
            if any(l.startswith(STATUS_MARKER) for l in block):
                return "\n".join(l.rstrip() for l in block).strip()
    return None
