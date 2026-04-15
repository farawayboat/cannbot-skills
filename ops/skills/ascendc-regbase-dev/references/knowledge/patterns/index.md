# Patterns Index

This subtree captures the reusable implementation patterns that shape regbase-first kernel design, tiling, reduction routing, broadcast handling, and design-to-implementation decisions.

## Document List

- [Regbase Operator Patterns](./regbase_operator_patterns.md)
- [Tiling Patterns](./tiling_patterns.md)
- [Reduction Patterns](./reduction_patterns.md)
- [Broadcast Patterns](./broadcast_patterns.md)
- [Kernel Design Patterns](./kernel_design_patterns.md)

## When To Read This

- Read this when you already know the task is in the `regbase` branch and need to choose a workable kernel shape.
- Read this when the question is about dataflow, tiling, branch routing, reduction form, or broadcast strategy rather than raw API existence.
- Read this when a fusion task has no verified reusable reference and still needs a clean regbase-first greenfield design path.
- Read this when walkthrough, implementation, or repair work needs a compact pattern-level entry instead of full narrative docs.

## Retrieval Paths

- Regbase-first kernel shape and fusion boundaries: [[regbase_operator_patterns]]
- Block, UB, and split-axis planning: [[tiling_patterns]]
- AR / ARA / multi-axis / with-index reduction routes: [[reduction_patterns]]
- OneDim / UB-broadcast / NDDMA-broadcast selection: [[broadcast_patterns]]
- Design packet, implementation order, and repair loop habits: [[kernel_design_patterns]]

## Related Documents

- [[../index]]
- [[../api/index]]
- [Precision Guide](../pitfalls/precision_guide.md)
- [[../../reference-ops/index]]
- [[../../review/index]]
