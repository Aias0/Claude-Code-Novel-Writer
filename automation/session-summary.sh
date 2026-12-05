#!/usr/bin/env bash
# SessionEnd hook: log the change in drafted words for this session.
set -euo pipefail
cd "$(dirname "$0")/.."
hook_input="$(cat || true)"
session_id="$(python3 -c 'import json,sys; d=json.loads(sys.stdin.read() or "{}"); print(d.get("session_id","unknown"))' <<<"$hook_input" 2>/dev/null || echo unknown)"
mkdir -p automation
python3 - "$session_id" <<'PY' >> automation/sessions.log
import sys, tempfile, re
from datetime import datetime, timezone
from pathlib import Path
files = sorted(Path("manuscript/installments").glob("ep-*.md"))
total = sum(len(re.findall(r"\b[\w'\u2019-]+\b", p.read_text(encoding="utf-8", errors="replace"))) for p in files)
start_file = Path(tempfile.gettempdir(), f"serial-writer-{sys.argv[1]}-start-words")
start = int(start_file.read_text()) if start_file.is_file() else total
start_file.unlink(missing_ok=True)
print(f"{datetime.now(timezone.utc):%Y-%m-%dT%H:%M:%SZ} session={sys.argv[1]} words_delta={total - start} total_words={total} installments={len(files)}")
PY
