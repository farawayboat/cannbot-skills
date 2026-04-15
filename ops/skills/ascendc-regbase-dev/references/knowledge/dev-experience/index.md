# Development Experience Index

This subtree stores distilled development experience for regbase work. Unlike the rest of `knowledge/`, these notes are not API cards or pattern taxonomies. They answer questions such as “what do experienced contributors re-check after context loss?”, “what requirements are easy to miss before design?”, and “what build habits prevent false progress on ascend950?”

## Document List

- [Regbase Development Guide](../regbase_development_guide.md)
- [Process Memory Cards](./process_memory_cards.md)
- [Requirements Analysis Patterns](./requirements_analysis_patterns.md)
- [Regbase Programming Notes](./regbase_programming_notes.md)
- [Regbase Build Notes](./regbase_build_notes.md)
- [Complexity And Route Selection](./complexity_and_route_selection.md)
- [Working Vs Failed 950 Cases](./working_vs_failed_950_cases.md)
- [Regbase Performance Practices](./regbase_performance_practices.md)
- [Regbase Kernel Case Notes](./regbase_kernel_case_notes.md)
- [Tiling Review Notes](./tiling_review_notes.md)
- [Small Channel Transpose Notes](./small_channel_transpose_notes.md)

## By Situation

- Need one practical “how do I actually develop a regbase operator?” main guide: [Regbase Development Guide](../regbase_development_guide.md)
- Long session, context compression, or handoff recovery: [Process Memory Cards](./process_memory_cards.md)
- Requirement ambiguity before design or implementation: [Requirements Analysis Patterns](./requirements_analysis_patterns.md)
- Regbase vs membase mental-model drift: [Regbase Programming Notes](./regbase_programming_notes.md)
- `ascend950` build, package, install, and artifact validation: [Regbase Build Notes](./regbase_build_notes.md)
- Unsure how complex the operator really is or which route to pick: [Complexity And Route Selection](./complexity_and_route_selection.md)
- Need concrete “working vs failed” 950 lessons before coding: [Working Vs Failed 950 Cases](./working_vs_failed_950_cases.md)
- Need performance-oriented implementation habits instead of API lookup: [Regbase Performance Practices](./regbase_performance_practices.md)
- Need real implementation reading advice before writing a new kernel: [Regbase Kernel Case Notes](./regbase_kernel_case_notes.md)
- Need a high-yield review pass over tiling implementation risk: [Tiling Review Notes](./tiling_review_notes.md)
- Need a proven small-channel transpose compatibility case from 910b experience: [Small Channel Transpose Notes](./small_channel_transpose_notes.md)

## When To Read This

- Read this when the question is about engineering judgment or execution habits rather than raw API lookup.
- Read this when a task is blocked by unclear framing, stale context, branch drift, or unreliable build feedback.
- Read this when the agent needs a compact answer to “what should I re-check before I continue?”

## Related Documents

- [[../index]]
- [[../regbase_development_guide]]
- [[process_memory_cards]]
- [[requirements_analysis_patterns]]
- [[regbase_programming_notes]]
- [[regbase_build_notes]]
- [[complexity_and_route_selection]]
- [[working_vs_failed_950_cases]]
- [[regbase_performance_practices]]
- [[regbase_kernel_case_notes]]
- [[tiling_review_notes]]
- [[small_channel_transpose_notes]]
- [[../../reference-ops/open_source_operator_table]]
