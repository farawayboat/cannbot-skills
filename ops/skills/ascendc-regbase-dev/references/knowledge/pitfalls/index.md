# Pitfalls Index

This subtree focuses on failure modes, precision risk, and regbase-specific traps that should be checked before debugging expands into blind trial and error.

## Document List

- [Precision Guide](../precision_guide.md)
- [Regbase API Sync](../regbase_api_sync.md)
- [Regbase API Whitelist](../regbase_api_whitelist.md)

## When To Read This

- Read this when outputs are numerically unstable, review flags a likely misuse, or a kernel behaves differently from the intended platform path.
- Read this when you suspect sync, cast timing, or regbase-vs-membase confusion is the real problem.
- Read this before repair loops so fixes stay grounded in verified regbase constraints.

## Related Documents

- [[../index]]
- [[../precision_guide]]
- [[../regbase_api_sync]]
- [[../regbase_api_whitelist]]
- [[../api/index]]
- [[../../review/index]]
