#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
cat >/dev/null || true
backup_dir="backups/compact-$(date -u +%Y%m%dT%H%M%SZ)"
mkdir -p "$backup_dir" automation
for path in series manuscript lore ledgers inbox questions.md ingest-log.md; do
  if [[ -e "$path" ]]; then
    cp -R "$path" "$backup_dir/"
  fi
done
printf '%s pre_compact_backup=%s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$backup_dir" >> automation/backup.log
