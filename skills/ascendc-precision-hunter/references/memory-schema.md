# Memory Schema

This skill reads from `memory` and writes back to `memory`.

## Write Targets

- `pattern`: a reusable diagnosis pattern that succeeded
- `decision`: a final conclusion or recommended next step
- `counter-example`: a failed hypothesis or trap worth remembering

## Update Rules

- Successful recheck results become a `pattern`.
- Failed but informative attempts become a `counter-example`.
- If the issue is outside this skill's scope, write a `decision` that routes it elsewhere.

## Long-Term Discipline

Always preserve the observation context, the symptom kind, and the fix area so future sessions can reuse the evidence instead of re-deriving it.
