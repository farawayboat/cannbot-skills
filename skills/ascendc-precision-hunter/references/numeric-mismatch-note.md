# Numeric Mismatch Note

## Symptom Signature

- The operator completes and produces values, but they differ from the reference.
- The output usually has the right shape and nonzero signal, but one or more elements drift.

## Common Buckets

- tiling parameter mismatch
- layout or tail-handling bug
- copy-in or copy-out offset error
- precision loss in a critical intermediate value
- cast, rounding, or accumulation-order issue

## Default Localization Order

1. Find the first element or region that diverges from the reference.
2. Compare the last correct intermediate tensor against the first wrong one.
3. Narrow to tiling, tail, offset, or precision-sensitive math.
4. Use [Observation Note](observation-note.md) when you need targeted dumps or scalar prints to isolate the divergence.

## When to Use Observation Note

Use it when the mismatch is small, intermittent, or hidden inside a long pipeline and you need intermediate evidence instead of final-output comparison alone.
