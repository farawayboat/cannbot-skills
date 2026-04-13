# Memory Schema

This skill reads from `memory` and writes back to `memory`.

## Write Targets

- `pattern`: a reusable diagnosis pattern that succeeded
- `decision`: a final conclusion, open question, or recommended next step
- `counter-example`: an appended section on an existing `pattern`, not a standalone memory type

## Update Rules

- Ensure the stable core concept anchor `core/concepts/precision-hunter-workflow` exists before writing any experience entry.
- Successful recheck results become a `pattern` that references the core anchor.
- Failed but informative attempts append a `## Counter Examples` section to the related `pattern`.
- Open questions map to a `decision` entry that still references the same core anchor.
- If the issue is outside this skill's scope, write a `decision` that routes it elsewhere.

## Long-Term Discipline

Always preserve the observation context, the symptom kind, and the fix area so future sessions can reuse the evidence instead of re-deriving it.
