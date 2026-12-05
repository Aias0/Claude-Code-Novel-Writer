#!/usr/bin/env bash
# SubagentStop hook for installment-writer: sync state and record writing signals
# for the most recently modified installment.
set -euo pipefail
cd "$(dirname "$0")/.."
cat >/dev/null || true

latest="$(ls -t manuscript/installments/ep-*.md 2>/dev/null | head -n 1 || true)"
./sync-state.sh --quiet
if [[ -n "$latest" ]]; then
  automation/quality-check.sh "$latest" >/dev/null 2>&1 || true
  mkdir -p automation
  printf '%s installment=%s words=%s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" \
    "$(basename "$latest" .md)" "$(wc -w < "$latest" | tr -d ' ')" >> automation/completions.log
fi
