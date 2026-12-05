---
name: plan-arc
description: Plan one arc/season: the arc file plus installment outlines (ep-NNN) with scenes, hooks, thread setups/payoffs and planned reveals. Use before drafting a new arc or to replan the unpublished part of an arc.
---

# Plan Arc

Use the arc number and any constraints supplied with the invocation. Default: the first arc that is not complete.

1. Run `./sync-state.sh`. Read `series/series.md`, the arc file, every published recap, the outlines in this arc, and `ledgers/threads.md`, `ledgers/reveals.md` and `ledgers/hooks.md`.
2. Read `.agents/roles/plot-architect.md`. Delegate to `plot-architect` or perform the role directly.
3. Published installments in this arc are fixed. Plan only the unpublished part, and build on what is published.
4. Write the arc file: the arc question, goal, opposition, stakes, beats, and the installment table.
5. For each planned installment, write or update `manuscript/outlines/ep-NNN.md` from `templates/outline-template.md`:
   purpose, opening hook, scenes `s01…` (POV, place and time, goal and obstacle, beats, state change), closing hook, threads touched, reveals.
   Numbering is global across the series. Do not renumber existing installments.
6. Register new setups in `ledgers/threads.md` with planned payoff windows. Add planned reveals to `ledgers/reveals.md`.
7. Check the plan against lore with `lore_tool.py lookup`. Conflicts with existing facts go into `questions.md`; do not silently change lore.
8. Run `./sync-state.sh`. Summarise the arc shape, installments, threads opened and closed, and open decisions.
