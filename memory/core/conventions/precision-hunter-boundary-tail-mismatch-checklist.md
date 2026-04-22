---
id: core/conventions/precision-hunter-boundary-tail-mismatch-checklist
layer: core
type: convention
title: Precision Hunter Boundary Tail Mismatch Checklist
tags:
- precision-hunter
- numeric-mismatch
- vf
- boundary
- tail
source: skills/ascendc-precision-hunter/references/vf-boundary-tail-mismatch-note.md
created: '2026-04-22T17:10:42+08:00'
updated: '2026-04-22T17:10:42+08:00'
verified: true
status: active
---

## Why It Matters

- Capture the project-level checklist for `VF（ascend950 regbase vector function）` numeric mismatch that is shaped by boundaries, tails, or lane position.
- Keep this rule separate from any single operator patch so later hunts can reuse the same ordering.

## Source Evidence

- Primary source: skills/ascendc-precision-hunter/references/vf-boundary-tail-mismatch-note.md

## Convention

- Activate this convention only when the mismatch is boundary-shaped, tail-only, or lane-sensitive and scout evidence already points at a `VF（ascend950 regbase vector function）` path.
- Use this check order:
  - `UpdateMask<T>(sreg)` and last-tail-mask leakage
  - direct `float` load zeroing after `DataCopy`
  - stale-lane contamination when later math uses `pregMain`
  - final reduce reusing the last tail mask instead of a full-lane mask
- Treat probe fixes and production fixes separately.
- A local `WholeReduceMax/WholeReduceSum` style workaround may prove the failing stage, but the production recommendation should still prefer the smallest root fix that removes stale-lane contamination or final-mask misuse.
- Do not use this convention for generic tiling/layout/offset issues that only happen to occur near a boundary.

## Related Notes

- [[experience/pitfalls/2026-04-22-direct-probe-case-a-final-reduce-tail-mask-mismatch]]
- [[experience/patterns/2026-04-22-boundary-shaped-numeric-mismatch-from-tail-mask-reuse]]
