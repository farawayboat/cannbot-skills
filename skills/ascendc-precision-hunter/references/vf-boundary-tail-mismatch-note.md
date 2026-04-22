# VF Boundary Tail Mismatch Note

## Scope

Use this note only when the mismatch is strongly tied to `VF（ascend950 regbase vector function）` code paths.
Do not activate it for generic tiling/layout/offset issues that happen to occur near a boundary.

## Trigger Signals

- the result is wrong only near a boundary or tail
- changing the data length changes the wrong region or wrong value
- the mismatch is lane-sensitive rather than globally noisy
- `reference/observed` shows "mostly right, locally wrong"
- scout already shows the implementation is on a `VF（ascend950 regbase vector function）` path

## VF Declaration

This note is for `VF（ascend950 regbase vector function）`-strongly-related numeric mismatch only.
If scout evidence points somewhere else, go back to the generic [Numeric Mismatch Note](numeric-mismatch-note.md).

## Code Recognition

Do not enter this note just because a comment says `VF`.
Prefer code evidence such as:

- `__VEC_SCOPE__`
- `RegTensor`
- `MaskReg`
- `MicroAPI` or `AscendC::Reg::*`
- mask-driven chunk or tail handling
- register-level accumulation or reduction
- clear signs that the path is not membase / DAG

`LocalTensor + DataCopy` alone is not enough to classify the path as this topic.

## Checklist

1. Check whether `UpdateMask<T>(sreg)` uses POST_UPDATE semantics and whether the last tail mask leaks past the loop.
2. Check whether direct `float` load paths explicitly zero masked-off lanes after `DataCopy`.
3. Check whether a tail loop feeds later `pregMain` math with stale lanes outside the valid mask.
4. Check whether final `ReduceMax/ReduceSum` reuses the last tail mask instead of a full-lane mask.

## Scout Input Hints

These are conditional scout hints, not built-in verification cases:

- if the mismatch is boundary-shaped, try `VL-1 / VL / VL+tail`
- if the mismatch is lane-sensitive, look at `15 / 16 / 63 / 79` first

## Closeout Guidance

Separate the proof-of-bug probe fix from the production recommendation.
Probe fixes may use a local workaround to expose the faulty stage.
Production recommendations should prefer the smallest change that removes stale-lane contamination and final-mask misuse at the real root.
