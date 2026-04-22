# Experience Capture Note

## When To Update Skill

Update `skill/reference` only for reusable routing rules, stable checklists, or ordering that should apply across multiple operators or hunts.
Do not move a one-off case narrative into the skill.

## When To Write Memory

Write `memory/experience` when the finding comes from a real debug or verification session and the evidence is worth keeping.
That includes concrete symptoms, reproduction entry points, root-cause evidence, and follow-up guidance.

## Core First, Experience Second

If the new experience has no suitable L1 anchor yet, add the smallest valid `core` note first.
Only then add the L2 pitfall or pattern note that references it.

## Case Note vs Pattern Note

- use one case note for the exact incident, inputs, evidence, and conclusion
- use one pattern note when the same signal should be reused outside the exact case

Do not collapse the two into a single hybrid note.

## Required Evidence

Experience notes should cite concrete evidence such as:

- repo-relative file paths
- commands or scripts used to reproduce
- observed output or verification result
- logs or reports produced during the run

## After-Action Checklist

1. decide whether the lesson is reusable enough for `skill/reference`
2. locate or create the correct `core` anchor
3. write the concrete case note
4. write the reusable pattern note only if it truly generalizes
5. run `memory_lint.py`
6. run `memory_rebuild_catalog.py`
