@AGENTS.md

# Claude Code adapter

The imported `AGENTS.md` is the canonical project guidance; `.agents/reference/lore-format.md` is the canonical file format.

Claude Code-specific resources:

- `.claude/agents/` holds native subagent adapters for the canonical roles in `.agents/roles/`.
- `.claude/skills/` holds slash-command adapters for the canonical skills in `.agents/skills/`.
- `.claude/output-styles/serial-novelist.md` provides the project writing style.
- `.claude/settings.json` selects that style and configures the lifecycle hooks, including the `PreToolUse` canon guard.

Use the `Agent` tool with the exact specialist names in `AGENTS.md`. When a skill is invoked, read and follow its canonical `.agents/skills/` workflow.
Ask the author batched multiple-choice questions with `AskUserQuestion`.

For any Defiance of the Fall question, check `lore/` first, then search `reference/books/` (the original novels,
Books 1-9) and `reference/dotf-wiki/` with the `Grep` tool or the scripts in `AGENTS.md`. Don't stop at `lore/`.

Linked Google documents are reached with the claude.ai Google Drive, Docs and Sheets connector tools. If the Google
guard denies a call, do not look for another route: report it, and the author can change the permissions in
`external/documents.json`. The hooks (canon guard, Google guard) only load when Claude Code is opened in this folder.

If the canon guard denies an edit, do not work around it (for example with a shell command). Explain the lock and offer the alternatives: a later installment, errata, or a retcon the user explicitly approves.
