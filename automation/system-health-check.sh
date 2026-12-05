#!/usr/bin/env bash
# Quick structural health check. Writes planning/system-health.json.
set -euo pipefail
cd "$(dirname "$0")/.."
quiet=0
[[ "${1:-}" == "--quiet" ]] && quiet=1
if ! command -v python3 >/dev/null 2>&1; then
  echo "ERROR: python3 is required." >&2
  exit 1
fi
mkdir -p planning
python3 - "$quiet" <<'PY'
import json, sys
from datetime import datetime, timezone
from pathlib import Path
sys.path.insert(0, "automation")
import manifest_lists as M

quiet = sys.argv[1] == "1"
issues, warnings = [], []
for rel in M.REQUIRED_FILES:
    if not Path(rel).is_file():
        issues.append(f"missing required file: {rel}")
for rel in M.REQUIRED_DIRS:
    if not Path(rel).is_dir():
        issues.append(f"missing directory: {rel}")
for role in M.ROLES:
    for rel in (f".agents/roles/{role}.md", f".claude/agents/{role}.md"):
        if not Path(rel).is_file():
            issues.append(f"missing role file: {rel}")
for skill in M.SKILLS:
    for rel in (f".agents/skills/{skill}/SKILL.md", f".claude/skills/{skill}/SKILL.md"):
        if not Path(rel).is_file():
            issues.append(f"missing skill file: {rel}")
for rel in (".claude/settings.json", "ledgers/canon-lock.json", "inbox/.manifest.json"):
    try:
        json.loads(Path(rel).read_text(encoding="utf-8"))
    except Exception as exc:
        issues.append(f"invalid or missing JSON {rel}: {exc}")
try:
    hooks = json.loads(Path(".claude/settings.json").read_text(encoding="utf-8")).get("hooks", {})
    for event in ("SessionStart", "PreToolUse", "SubagentStop", "PreCompact", "SessionEnd"):
        if event not in hooks:
            issues.append(f"Claude settings missing {event} hook")
except Exception:
    pass
status_path = Path("planning/series-status.json")
if status_path.is_file():
    status = json.loads(status_path.read_text(encoding="utf-8"))
    warnings.extend(status.get("warnings", []))
    issues.extend(f"lore: {e}" for e in status.get("lore", {}).get("errors", []))
else:
    warnings.append("planning/series-status.json missing; run ./sync-state.sh")

score = max(0, 100 - len(issues) * 12 - len(warnings) * 4)
state = "healthy" if not issues and score >= 90 else "warning" if not issues else "critical"
report = {"timestamp": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "health_score": score, "status": state, "issues": issues, "warnings": warnings}
Path("planning/system-health.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
if not quiet:
    print(f"System health: {state} ({score}/100)")
    for item in issues:
        print(f"ERROR: {item}")
    for item in warnings:
        print(f"WARNING: {item}")
raise SystemExit(1 if issues else 0)
PY
