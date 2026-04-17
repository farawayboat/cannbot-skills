# All Zero Output Note

## Symptom Signature

- The operator finishes but the result tensor is all zero, empty, or otherwise missing expected signal.
- This is different from a numeric mismatch because the write path may not be running at all.

## Common Buckets

- early return before the write or commit path
- output buffer not selected or not written
- initialization or overwrite path clears the result after compute
- copy-out or mask path drops the live values

## Default Localization Order

1. Confirm the input is nonzero and the expected output should not be all zero.
2. Find the first stage where signal disappears.
3. Check the write, commit, and copy-out paths before deeper math debugging.
4. Use [Observation Note](observation-note.md) when you need a print or tensor dump to verify whether values exist before the final store.

## When to Use Observation Note

Use it when you need to distinguish "compute produced zero" from "compute produced data but the write path lost it."
