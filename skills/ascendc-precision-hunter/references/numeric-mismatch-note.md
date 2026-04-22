# Numeric Mismatch Note

## Symptom Signature

- The operator completes and produces values, but they differ from the reference.
- The output usually has the right shape and nonzero signal, but one or more elements drift.
- Partial-zero outputs or partially correct regions belong here once you can prove the run is not globally all-zero.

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

## Pre-Dispatch Scout

Before multi-agent dispatch, identify one first wrong region and one last-correct anchor that proves where the divergence begins.
Do not dispatch hounds on a numeric mismatch theory until you can point to the first wrong region instead of only saying "the output is wrong."
If whole-op assembly is not ready and the only evidence is final-output drift, escalate to `decomposition-first precision hunt` so the hunt can identify the `first failing unit` and propagate the same target case across the unit graph before returning to whole-op assembly work.
When the mismatch is boundary-shaped, tail-only, shifted, or scale-dependent, activate the `addressing-offset overlay` before finalizing hypotheses.
When the mismatch is simultaneously boundary-shaped, tail-only, or lane-sensitive and scout already shows the implementation is on a `VF（ascend950 regbase vector function）` path, route the hunt to [VF Boundary Tail Mismatch Note](vf-boundary-tail-mismatch-note.md) instead of inflating this generic note with case-specific checks.

## Reclassification Triggers

- If no live region exists and the output is globally zero or missing, reclassify to `no_output` or `mixed`.
- If the run now crashes instead of completing, reclassify to `aic_error`.
- If the run stops completing and the dominant symptom becomes a stall, reclassify to `hang_timeout`.

## Typical Attempt Shapes

- Try the smallest tiling, tail-handling, offset, precision, or cast patch that can move the first wrong region.
- In `attempt + verify`, keep the edit narrow enough that a clean rerun can show whether the last correct anchor moved.

## Typical Verify Expectations

- Verify should confirm the first wrong region, the last correct intermediate tensor, and whether the mismatch narrowed or expanded.
- If the run becomes globally zero, missing, crashing, or stalled, reclassify before the next attempt.

## Decomposition-First Escalation

Use `decomposition-first precision hunt` when the mismatch is visible only at the final output and the assembly boundary is not ready for a credible whole-op pass.
The first task in that path is to locate the `first failing unit`, then record the target case and decomposition coverage for the units that matter.

## When to Use Observation Note

Use it when the mismatch is small, intermittent, or hidden inside a long pipeline and you need intermediate evidence instead of final-output comparison alone.
