# Hypothesis Catalog

Use this as the symptom-to-note index before building hypotheses.

Do not build hypotheses until the active note's pre-dispatch `Scout Burst` is complete.
After that burst, build 3-5 mutually distinct hypotheses and keep them in the `two-wave pursuit` workflow.
If scout evidence contradicts the current symptom kind, reclassify before building hypotheses, because the catalog gate only opens after the symptom is stable enough to route into the right note.
If the symptom is a black-box whole-op numeric mismatch and target-case localization needs ordered units before assembly is ready, route into `decomposition-first precision hunt` and build a `unit graph` before returning to hypothesis dispatch.

## Symptom Index

- `aic_error` -> [AIC Error Note](aic-error-note.md)
- `hang_timeout` -> [Hang Timeout Note](hang-timeout-note.md)
- `no_output` or all-zero output -> [All Zero Output Note](all-zero-output-note.md)
- `numeric_mismatch` -> [Numeric Mismatch Note](numeric-mismatch-note.md)
- `mixed` -> start with the note for the dominant symptom, then use the next matching note if the first path is refuted

## Cross-Cutting Root-Cause Overlays

- `addressing-offset overlay` -> [Addressing-Offset Note](addressing-offset-note.md)
- `addressing-offset overlay` template family
  - `ADDR-1` base / slot mismatch
  - `ADDR-2` bytes-vs-elements mismatch
  - `ADDR-3` block / tile / loop offset mismatch
  - `ADDR-4` tail valid-count mismatch
  - `ADDR-5` copy-out destination offset mismatch
  - `ADDR-6` alias / overlap corruption

## Decomposition-First Route

Use `decomposition-first precision hunt` when the operator needs natural unit boundaries, a `first failing unit`, or `decomposition_coverage` before the assembly path is credible.
Start with the note in [Decomposition-First Note](decomposition-first-note.md), then return to the matching symptom note after the boundary is clear enough for normal hypothesis work.

## Using Observation Note

Use [Observation Note](observation-note.md) when a hypothesis needs a concrete `PRINTF`, `DumpTensor`, or `GetValue/SetValue` plan.
