# Patterns Index

This subtree captures the implementation patterns that shape regbase kernel structure, MicroAPI chaining, and design-time decomposition.

## Document List

- [Regbase Operator Patterns](../regbase_operator_patterns.md)
- [Precision Guide](../precision_guide.md)

## When To Read This

- Read this when you are designing kernel structure, deciding how much work to keep inside one `__VEC_SCOPE__`, or choosing a reduction/post-process chain.
- Read this when you need pattern guidance before adapting a verified reference operator into a fusion implementation.
- Read this when implementation questions are about structure and dataflow rather than API existence.

## Related Documents

- [[../index]]
- [[../regbase_operator_patterns]]
- [[../precision_guide]]
- [[../api/index]]
- [[../pitfalls/index]]
- [[../../reference-ops/index]]
