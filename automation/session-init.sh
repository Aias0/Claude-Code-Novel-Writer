#!/usr/bin/env bash
# SessionStart hook: synchronise state and print a short series summary as context.
set -euo pipefail
cd "$(dirname "$0")/.."
hook_input="$(cat || true)"
session_id="$(python3 -c 'import json,sys; d=json.loads(sys.stdin.read() or "{}"); print(d.get("session_id","unknown"))' <<<"$hook_input" 2>/dev/null || echo unknown)"

mkdir -p planning automation
./sync-state.sh --quiet
automation/system-health-check.sh --quiet >/dev/null 2>&1 || true

python3 - "$session_id" <<'PY'
import json, sys, tempfile
from pathlib import Path
status = json.loads(Path("planning/series-status.json").read_text(encoding="utf-8"))
Path(tempfile.gettempdir(), f"serial-writer-{sys.argv[1]}-start-words").write_text(str(status["totals"]["words_drafted"]))
t = status["totals"]
print("Serial workspace state:")
print(f"- installments: {t['installments']} ({t['published']} published); words drafted: {t['words_drafted']}")
for arc in status["arcs"]:
    print(f"- {arc['id']} {arc['title']} [{arc['status'] or '?'}]: {', '.join(arc['installments']) or 'no installments yet'}")
print(f"- next action: {status['next_action']}")
print(f"- lore: {status['lore']['entities']} entities, {status['lore']['facts']} facts" + (f", {len(status['lore']['errors'])} ERRORS (run lore_tool.py check)" if status['lore']['errors'] else ""))
print(f"- open threads: {status['open_threads']}; open questions: {status['open_questions']}")
if status["inbox_pending"]:
    print(f"- inbox has {len(status['inbox_pending'])} unprocessed file(s): run /ingest")
for w in status["warnings"][:5]:
    print(f"- warning: {w}")
import subprocess
reg = Path("external/documents.json")
if reg.is_file():
    docs = json.loads(reg.read_text(encoding="utf-8")).get("documents", [])
    if docs:
        print("- linked Google documents: " + "; ".join(f"{d['id']} ({d['access']}{', auto-update' if d.get('auto_update') else ''})" for d in docs))
    pending = subprocess.run([sys.executable, "automation/external_docs.py", "pending", "--quiet"], capture_output=True, text=True).stdout.strip()
    if pending:
        print(f"- {len(pending.splitlines())} status change(s) not yet on the linked sheet: run /sync-docs")
print("Published installments are locked canon. Priority: published > drafted > outlined > notes.")
PY
