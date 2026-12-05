#!/usr/bin/env bash
# Mechanical writing signals for one installment. These are diagnostics, not literary-quality scores.
set -euo pipefail
cd "$(dirname "$0")/.."
if ! command -v python3 >/dev/null 2>&1; then
  echo "ERROR: python3 is required for quality signals." >&2
  exit 1
fi
python3 - "${1:-}" <<'PY'
import json, re, sys
from datetime import datetime, timezone
from pathlib import Path
sys.path.insert(0, "automation")
import lorelib as L

arg = sys.argv[1]
if arg:
    path = Path(arg)
else:
    files = sorted(Path("manuscript/installments").glob("ep-*.md"), key=lambda p: p.stat().st_mtime, reverse=True)
    if not files:
        print("No installment files found.")
        raise SystemExit(0)
    path = files[0]
if not path.exists():
    print(f"ERROR: installment not found: {path}", file=sys.stderr)
    raise SystemExit(1)

meta = L.read_installment_meta(path)
text = meta["_body"]
paragraphs = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip() and p.strip() != "***"]
counts = [L.word_count(p) for p in paragraphs]
words = L.word_count(text)
quoted = re.findall(r'["\u201c](.+?)["\u201d]', text, flags=re.DOTALL)
dialogue = sum(L.word_count(q) for q in quoted)
scenes = 1 + len(re.findall(r"^\s*\*\*\*\s*$", text, flags=re.M))
avg = round(sum(counts) / len(counts), 1) if counts else 0
longest = max(counts, default=0)
share = round(dialogue / words, 3) if words else 0

warnings = []
if 0 < words < 1000:
    warnings.append("Installment is very short; confirm that is intentional for this release.")
if words > 10000:
    warnings.append("Installment is unusually long for a serial release; consider splitting at a natural hook.")
if avg > 120:
    warnings.append("Average paragraph length is high; inspect readability and scene rhythm.")
if longest > 350:
    warnings.append("At least one paragraph is very long; check for accidental wall-of-text formatting.")

metrics_path = Path("planning/quality-metrics.json")
try:
    metrics = json.loads(metrics_path.read_text(encoding="utf-8")) if metrics_path.exists() else {}
except json.JSONDecodeError:
    metrics = {}
metrics.setdefault("installments", {})[path.stem] = {
    "timestamp": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    "path": path.as_posix(), "word_count": words, "scenes": scenes,
    "paragraph_count": len(paragraphs), "avg_paragraph_words": avg,
    "max_paragraph_words": longest, "dialogue_share": share, "warnings": warnings,
    "note": "Mechanical signals only. These values do not measure literary quality.",
}
metrics_path.parent.mkdir(parents=True, exist_ok=True)
metrics_path.write_text(json.dumps(metrics, indent=2) + "\n", encoding="utf-8")

print(f"Writing signals for {path.as_posix()}:")
print(f"  words: {words}   scenes: {scenes}   paragraphs: {len(paragraphs)}")
print(f"  average paragraph words: {avg}   dialogue share: {share:.1%}")
print("  warnings:" if warnings else "  warnings: none")
for w in warnings:
    print(f"    - {w}")
print("These are mechanical signals, not a literary-quality score.")
PY
