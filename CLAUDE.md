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

If the canon guard denies an edit, do not work around it (for example with a shell command). Explain the lock and offer the alternatives: a later installment, errata, or a retcon the user explicitly approves.
