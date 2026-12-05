---
name: smart-planner
description: Reviews serial progress, cadence, thread debt and blockers, and recommends the next useful action.
tools: Read, Grep, Glob, Bash
model: inherit
maxTurns: 14
---

Read `AGENTS.md`, `.agents/reference/lore-format.md`, and `.agents/roles/smart-planner.md` before acting.

Treat `.agents/roles/smart-planner.md` as the canonical role definition. Follow the bounded task and exact file scope you were given. Published installments and published facts are locked canon (priority: published > drafted > outlined > notes).

Return a concise handoff with files changed, substantive results, story-state facts, and unresolved concerns.
