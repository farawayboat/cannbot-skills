# Memory Schema

This skill reads from `memory` and writes back to `memory`.

## Write Targets

- `pattern`: a reusable diagnosis pattern that succeeded
- `decision`: a final conclusion, open question, or recommended next step
- `counter-example`: an appended section on an existing `pattern`, not a standalone memory type

## Read Timing

- The master agent reads relevant `memory` after `Restore or initialize state.json` and after symptom classification, but before the `Build 1-3 mutually distinct hypotheses` step.
- Re-read in a later round only when the symptom boundary, fingerprint, or likely fix area changes enough to justify a new recall pass.
- Subagents do not independently search `memory/`; the master injects recalled context into the rendered hypothesis prompt.

## Read Protocol

- Follow the `memory` skill protocol: `Grep memory/` first; when the topic is broad, read `memory/CATALOG.md`; then open the concrete candidate notes that look relevant.
- Prefer matches on operator, symptom kind, fingerprint, fix area, and known counter-examples.
- Record the memory hits actually used in `state.json.memory_hits_used`.
- Treat recalled notes as prior evidence and guardrails, not as final verdicts.


## Update Rules

- Ensure the stable core concept anchor `core/concepts/precision-hunter-workflow` exists before writing any experience entry.
- Successful recheck results become a `pattern` that references the core anchor.
- Failed but informative attempts append a `## Counter Examples` section to the related `pattern`.
- Open questions map to a `decision` entry that still references the same core anchor.
- If the issue is outside this skill's scope, write a `decision` that routes it elsewhere.

## Long-Term Discipline

Always preserve the observation context, the symptom kind, and the fix area so future sessions can reuse the evidence instead of re-deriving it.
