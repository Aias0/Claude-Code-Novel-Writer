#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
echo "Serial Fiction Writer v5"
echo "========================"
if ! command -v python3 >/dev/null 2>&1; then
  echo "ERROR: Python 3 is required by the state and lore tooling."
  exit 1
fi
mkdir -p series/arcs manuscript/{outlines,installments,recaps} lore/{characters,locations,factions,items,systems,world} ledgers inbox/processed planning automation backups
chmod +x launch-novel.sh sync-state.sh verify-system.sh automation/*.sh 2>/dev/null || true
echo
./sync-state.sh
echo
./verify-system.sh
echo
echo "Start Claude Code in this folder, then use:"
echo "  /ingest               file notes dropped in inbox/ into lore"
echo "  /plan-series          series bible and arc roadmap"
echo "  /plan-arc 1           arc plan and installment outlines"
echo "  /write-installment    draft the next installment"
echo "  /publish-installment  lock an installment as canon"
