"""Single list of the roles, skills, and required files that health and verification checks enforce."""

ROLES = [
    "installment-writer",
    "plot-architect",
    "character-developer",
    "worldbuilder",
    "continuity-editor",
    "smart-planner",
    "error-recovery",
    "lore-keeper",
]

SKILLS = [
    "plan-series",
    "plan-arc",
    "write-installment",
    "revise-installment",
    "continuity-pass",
    "publish-installment",
    "ingest",
    "sync-docs",
]

REQUIRED_FILES = [
    "AGENTS.md",
    "CLAUDE.md",
    ".claude/settings.json",
    ".claude/output-styles/serial-novelist.md",
    ".agents/reference/lore-format.md",
    ".agents/reference/external-documents.md",
    "external/documents.json",
    "ledgers/status-changes.md",
    "automation/external_docs.py",
    "automation/google_guard.py",
    "automation/status_calc.py",
    ".agents/reference/character-status.md",
    "sync-state.sh",
    "series/series.md",
    "series/style-guide.md",
    "questions.md",
    "ingest-log.md",
    "ledgers/threads.md",
    "ledgers/reveals.md",
    "ledgers/hooks.md",
    "ledgers/retcons.md",
    "ledgers/canon-lock.json",
    "lore/timeline.md",
    "lore/ideas.md",
    "lore/references.md",
    "inbox/.manifest.json",
    "automation/lorelib.py",
    "automation/lore_tool.py",
    "automation/canon_guard.py",
    "automation/series_state.py",
    "automation/quality-check.sh",
    "automation/session-init.sh",
    "automation/session-summary.sh",
    "automation/installment-completed.sh",
    "automation/lore-keeper-completed.sh",
    "automation/pre-compact-backup.sh",
    "automation/system-health-check.sh",
    "automation/dashboard.py",
    "automation/dotf_wiki.py",
    ".agents/reference/dotf-wiki.md",
    "automation/dotf_books.py",
    "automation/ref_links.py",
    ".agents/reference/dotf-books.md",
]

REQUIRED_DIRS = [
    "series/arcs",
    "manuscript/outlines",
    "manuscript/installments",
    "manuscript/recaps",
    "lore/characters",
    "lore/locations",
    "lore/factions",
    "lore/items",
    "lore/systems",
    "lore/world",
    "inbox/processed",
    "inbox/baselines",
    "templates",
]


if __name__ == "__main__":
    import sys

    for kind, items in (("FILE", REQUIRED_FILES), ("DIR", REQUIRED_DIRS), ("ROLE", ROLES), ("SKILL", SKILLS)):
        for item in items:
            sys.stdout.buffer.write(f"{kind} {item}\n".encode())
