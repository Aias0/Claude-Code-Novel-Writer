#!/usr/bin/env bash
# Regenerate derived state (planning/) and extend the canon lock from source files.
set -euo pipefail
cd "$(dirname "$0")"
if ! command -v python3 >/dev/null 2>&1; then
  echo "ERROR: python3 is required for state synchronization." >&2
  exit 1
fi
mkdir -p planning
python3 automation/series_state.py "$@"
# Character status sections (lore/characters/*.md with a "## Status inputs" table) are derived from the cached sheet catalogue.
python3 automation/status_calc.py render --quiet || echo "WARNING: character status rendering failed (python3 automation/status_calc.py render)." >&2
