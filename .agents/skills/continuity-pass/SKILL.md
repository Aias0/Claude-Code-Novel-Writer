---
name: continuity-pass
description: Audit installments, outlines and lore (an installment range, an arc, or the latest work) for contradictions with published canon, timeline errors, knowledge leaks, rule violations, and broken threads or hooks.
---

# Continuity Pass

Use any installment range (`ep-004..ep-009`), arc (`arc-02`), or priorities supplied with the invocation.

1. Run `./sync-state.sh --quiet` and `python3 automation/lore_tool.py check`. Lore check errors are findings too.
2. Resolve the scope. Default: the unpublished installments plus the last three published ones they depend on.
3. Read `.agents/roles/continuity-editor.md`. Delegate the bounded audit to `continuity-editor`, or perform it directly.
4. Check, in order: published canon (prose and `published:` facts), the timeline, the knowledge and reveal state per installment,
   physical state, names and aliases, system rules and numbers, threads and hooks, and Defiance of the Fall material
   against the DotF wiki rules (`.agents/reference/dotf-wiki.md` > Continuity checks: divergence is allowed, using events too early is not).
5. Group findings: **critical** (contradicts published canon), **likely inconsistency**, **possible concern**, **intentional or ambiguous**.
   Every finding needs an exact file and line or fact-ID reference.
6. Do not edit unless the user asked for fixes. When fixing, change only unpublished material, with the smallest change that restores consistency, then recheck.
   Conflicts that need a creative decision go to `questions.md`.
7. Report what was checked, the findings, fixes made, and remaining uncertainty.
