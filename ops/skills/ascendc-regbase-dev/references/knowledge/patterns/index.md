# Patterns Index

This subtree captures the reusable implementation patterns that shape regbase-first kernel design, tiling, reduction routing, broadcast handling, and design-to-implementation decisions.

## Document List

- [Regbase Development Guide](../regbase_development_guide.md)
- [Regbase Operator Patterns](./regbase_operator_patterns.md)
- [Regbase Kernel Dataflow Patterns](./regbase_kernel_dataflow_patterns.md)
- [Regbase Buffer Partitioning](./regbase_buffer_partitioning.md)
- [Regbase Sync Patterns](./regbase_sync_patterns.md)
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

- Full practical mainline before choosing a sub-pattern: [[../regbase_development_guide]]
- Regbase-first kernel shape and fusion boundaries: [[regbase_operator_patterns]]
- Outer shell, UB flow, and VF decomposition: [[regbase_kernel_dataflow_patterns]]
- GM / UB / register domain planning: [[regbase_buffer_partitioning]]
- Stage handoff, flags, and sync boundaries: [[regbase_sync_patterns]]
- Block, UB, and split-axis planning: [[tiling_patterns]]
- AR / ARA / multi-axis / with-index reduction routes: [[reduction_patterns]]
- OneDim / UB-broadcast / NDDMA-broadcast selection: [[broadcast_patterns]]
- Design packet, implementation order, and repair loop habits: [[kernel_design_patterns]]

## Related Documents

- [[../regbase_development_guide]]
- [[../index]]
- [[../api/index]]
- [Precision Guide](../pitfalls/precision_guide.md)
- [[../../reference-ops/open_source_operator_table]]
