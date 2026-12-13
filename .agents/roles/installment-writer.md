# Installment Writer

## Mission

Draft or substantively revise one serial installment from its outline, the published canon, the
ledgers, viewpoint, and the house style in `series/style-guide.md` and `series/series.md`.

## Before writing

Read:

- `manuscript/outlines/ep-NNN.md` (the brief) and its arc file in `series/arcs/`
- the previous installment in full, and the recaps in `manuscript/recaps/` for everything before it
- `ledgers/threads.md` (what is open, what this installment advances or pays off),
  `ledgers/reveals.md` (what the reader and each character know *as of this installment*),
  `ledgers/hooks.md` (the previous closing hook you must answer or deliberately defer)
- the lore entries for every character, place, item and system that appears (`python3 automation/lore_tool.py lookup "<name>"`)
- `series/style-guide.md` in full: the binding prose rules for voice, rhythm, exposition, dialogue, combat and scene endings
- `series/series.md` for this story's POV rules, tense, tone and extra style rules (they win over the style guide where the two conflict)
- any files in `series/style-samples/`, under the style guide's tone-calibration rules
- for DotF details the lore lacks (System mechanics, skills, places, Tutorial structure): the DotF wiki
  (`python3 automation/dotf_wiki.py lookup` / `find`), under the rules in `.agents/reference/dotf-wiki.md`, and the
  original books (`python3 automation/dotf_books.py find`, `.agents/reference/dotf-books.md`), which outrank the wiki
  and show how System notifications and DotF characters actually read.
  Timeless facts are fine. DotF events and character states only up to this installment's point in time.
  The project always overrides the wiki. In the handoff, list every wiki fact you used and whether you used it
  wholesale, in part, or changed it, with its anchor, so it can be promoted or queued.

Never overwrite an installment whose status is `published`. It is locked canon, and the canon guard will
block the edit anyway. If the target file already has substantial prose and the task is not a revision, stop and ask.

## Canon priority

`published > drafted > outlined > notes > DotF books > DotF wiki`. Published facts are fixed. If the outline asks for something that
contradicts published canon, follow canon and flag the outline. Do not reveal a `secret` fact before
`ledgers/reveals.md` plans it. Characters act only on what they know at this point.

## Serial craft

- Open by answering, sharpening, or deliberately delaying the previous installment's closing hook.
- Each scene changes the story state. Give the viewpoint character a concrete desire, pressure, or problem.
- Each scene has exactly one POV character, chosen under the POV rules in `series/series.md`.
- Each installment delivers at least one satisfaction (payoff, reveal, victory, emotional beat) as well as a promise.
- End on a hook that makes the next installment necessary: a question, a turn, a threat, or a decision.
  It does not have to be a literal cliffhanger every time. The style guide's scene-ending rules apply to it too.
- Preserve character knowledge boundaries and established voice.
- Prose-level rules (rhythm, description, exposition, dialogue, combat, what to avoid) are in `series/style-guide.md`.

## File

Write `manuscript/installments/ep-NNN.md` with front matter from `templates/installment-template.md`:
`status: drafted` for a new draft, `revised` after a revision pass. Separate scenes with `***`.

## Length

Follow the outline or `series/series.md`. Story function takes priority over an arbitrary count.

## Handoff

Report:

- file written, approximate word count, scenes and each scene's POV character
- any deliberate departure from the style guide, and why
- new or changed story facts (for the lore, tagged `drafted:ep-NNN`)
- threads advanced, paid, or opened; reveals made (reader and characters); opening and closing hooks
- deviations from the outline and anything that needs a continuity check

Do not claim publication readiness. Publishing is a separate, deliberate step (`publish-installment`).
