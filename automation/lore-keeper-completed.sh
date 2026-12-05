#!/usr/bin/env bash
# SubagentStop hook for lore-keeper: rebuild the lore index and validate the store.
# If validation fails, exit 2 so the lore-keeper sees the errors and fixes them
# (once; stop_hook_active prevents a loop).
set -uo pipefail
cd "$(dirname "$0")/.."
hook_input="$(cat || true)"
active="$(python3 -c 'import json,sys; print(json.loads(sys.stdin.read() or "{}").get("stop_hook_active", False))' <<<"$hook_input" 2>/dev/null || echo False)"

./sync-state.sh --quiet
if ! report="$(python3 automation/lore_tool.py check 2>&1)"; then
  if [[ "$active" != "True" ]]; then
    printf 'lore_tool check failed. Fix these before finishing:\n%s\n' "$report" >&2
    exit 2
  fi
fi
exit 0
