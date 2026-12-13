#!/usr/bin/env bash
# Regenerate derived state (planning/) and extend the canon lock from source files.
set -euo pipefail
cd "$(dirname "$0")"
if ! command -v python3 >/dev/null 2>&1; then
  echo "ERROR: python3 is required for state synchronization." >&2
  exit 1
fi
mkdir -p planning
# DotF reference links in lore/ (header link to the wiki page, fact links from ref: anchors) are derived.
python3 automation/ref_links.py apply --quiet || echo "WARNING: reference links failed (python3 automation/ref_links.py check)." >&2
python3 automation/series_state.py "$@"
# Character status sections (lore/characters/*.md with a "## Status inputs" table) are derived from the cached sheet catalogue.
python3 automation/status_calc.py render --quiet || echo "WARNING: character status rendering failed (python3 automation/status_calc.py render)." >&2
