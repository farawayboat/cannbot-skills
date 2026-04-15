# API Index

This subtree is the API entry point for regbase direct-invoke work. It groups the stable signature map, copy and pipeline guidance, arithmetic and reduce selection rules, and the precision/runtime guardrails that usually decide whether an implementation is viable.

## Document List

- [Regbase API Whitelist](./regbase_api_whitelist.md)
- [Regbase API Reference](./regbase_api_reference.md)
- [Regbase API Sync](./regbase_api_sync.md)
- [DataCopy Best Practices](./datacopy_best_practices.md)
- [Pipeline and Buffer](./pipeline_and_buffer.md)
- [Arithmetic and Reduce](./arithmetic_and_reduce.md)
- [Precision and Runtime](./precision_and_runtime.md)

## When To Read This

- Read this first when you need to decide which API family fits the task before writing code or advice.
- Read this when the question is about copy alignment, queue timing, repeat limits, reduce shape, or cast placement.
- Read this when you need a compact path from a regbase problem statement to the right detailed note.
- Read this when agentic retrieval should branch by API family rather than by operator name.

## Retrieval Paths

- API availability and signature reminders: [[regbase_api_whitelist]] and [[regbase_api_reference]]
- Copy-in / copy-out behavior and alignment: [[datacopy_best_practices]]
- Queue, buffer, and pipeline timing: [[pipeline_and_buffer]] and [[regbase_api_sync]]
- Scalar, broadcast, and reduce selection: [[arithmetic_and_reduce]]
- Precision, host init, and runtime guardrails: [[precision_and_runtime]]

## Related Documents

- [[../index]]
- [[../patterns/index]]
- [[../pitfalls/index]]
- [[../dev-experience/index]]
- [[../reference-ops/catalog]]
- [[../review/review-checklist]]
