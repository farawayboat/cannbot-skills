# Pitfalls Index

This subtree is the regbase troubleshooting entry point for failure modes, precision regressions, API misuse, and regbase-vs-membase confusion.

## Document List

- [Precision Guide](./precision_guide.md)
- [Common Traps](./common_traps.md)
- [Symptom to Cause](./symptom_to_cause.md)
- [API Misuse](./api_misuse.md)
- [Precision Failures](./precision_failures.md)
- [Regbase vs Membase Confusions](./regbase_vs_membase_confusions.md)

## When To Read This

- Read this when review or runtime behavior suggests the design is numerically unsafe even though the math looks correct.
- Read this when the failure signature is clearer than the root cause, for example all-zero outputs, tail corruption, non-determinism, or FP16-only regressions.
- Read this when a regbase task appears to inherit membase assumptions about API families, buffering, or synchronization.
- Read this before Step 5 repair loops so fixes are driven by verified failure patterns instead of blind trial and error.

## Related Documents

- [[precision_guide]]
- [[common_traps]]
- [[symptom_to_cause]]
- [[api_misuse]]
- [[precision_failures]]
- [[regbase_vs_membase_confusions]]
- [[../api/regbase_api_sync]]
- [[../api/regbase_api_whitelist]]
- [[../patterns/regbase_operator_patterns]]
- [[../../review/index]]
