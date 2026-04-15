# Regbase API Sync

This card records synchronization primitives as compatibility and contrast material for regbase direct-invoke work. Use it when you need to describe or compare a queue-based fallback path rather than the regbase-authoritative design.

## Primary Rule

Prefer queue-based synchronization first only when you are documenting or comparing a compatibility path. Use explicit barriers only when you really need a full pipeline fence, and treat cross-core flags as a separate coordination channel rather than as a substitute for local buffer readiness.

## Queue-Based Sync

In a queued compatibility path, `EnQue` and `DeQue` are the sync points between asynchronous movement and compute:

- `EnQue` marks a buffer as ready for the next stage.
- `DeQue` blocks until the buffer is ready and then returns a usable tensor.
- This pattern is what keeps movement aligned with compute in the compatibility path.

Use this pattern whenever the data path is local to one core and one kernel pipeline.

## Explicit Barriers

`PipeBarrier` is the coarse-grained option:

- `PipeBarrier<PIPE_V>()`
- `PipeBarrier<PIPE_MTE2>()`
- `PipeBarrier<PIPE_MTE3>()`
- `PipeBarrier<PIPE_ALL>()`

Use it when you need to prove the bug is a sync bug, or when a full fence is genuinely required in the compatibility path. Do not default to it in performance-sensitive code.

## Cross-Core Coordination

Use cross-core flags only when the design really crosses core boundaries:

- `CrossCoreSetFlag`
- `CrossCoreWaitFlag`

These are for inter-core notification, not for replacing local queue readiness or local pipeline ordering in the compatibility model.

## Practical Ordering

1. Confirm the task really needs synchronization.
2. Prefer `EnQue` / `DeQue` for local pipeline handoff.
3. Use `PipeBarrier` only if the local sync model is still suspect or a full fence is required.
4. Use cross-core flags only when the design spans cores.
5. Re-check [[pipeline_and_buffer]] when the issue is buffer lifecycle rather than raw synchronization.

## Related Documents

- [[regbase_api_reference]]
- [[pipeline_and_buffer]]
- [[datacopy_best_practices]]
- [[precision_and_runtime]]
