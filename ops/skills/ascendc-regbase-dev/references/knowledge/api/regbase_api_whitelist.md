# Regbase API Whitelist

This file is the local launch gate for regbase direct-invoke work. If an API is not listed here, treat it as unavailable until you verify it in the installed SDK and update the design rather than guessing.

## Compute APIs

Common compute and transformation APIs:

- unary: `Abs`, `Exp`, `Relu`, `Sqrt`, `Reciprocal`, `Log`, `Neg`
- binary: `Add`, `Sub`, `Mul`, `Div`, `Max`, `Min`
- scalar: `Adds`, `Muls`, `Divs`
- compare and select: `Compare`, `Select`
- type conversion and packing: `Cast`, `Pack`, `UnPack`
- reduction: `ReduceSum`, `WholeReduceSum`, `BlockReduceSum`, `ReduceMax`, `ReduceMin`
- utility: `Duplicate`, `Arange`, `CreateVecIndex`, `Interleave`, `DeInterleave`

## Data Movement And Sync

- `LoadDist`
- `StoreDist`
- `DataCopy<T>`
- `DataCopyPad`
- `DataCopyGather`
- `DataCopyUnAlignPre`
- `DataCopyUnAlign`
- `DataCopyUnAlignPost`
- `PipeBarrier`
- `SetFlag`
- `WaitFlag`
- `CrossCoreSetFlag`
- `CrossCoreWaitFlag`

## Guardrails

- Check this file before drafting code or generated guidance.
- Use [[regbase_api_reference]] to confirm the broad regbase call family after the whitelist check.
- Prefer `DataCopyPad` when alignment is uncertain; do not assume `DataCopy` can absorb a misaligned GM transfer.
- Keep `repeatTime`-style vector parameters within their documented range and split work when the limit is exceeded.
- If the task needs an API that is not listed here, rewrite the design around supported primitives instead of filling the gap with speculation.

## Related Documents

- [[regbase_api_reference]]
- [[regbase_api_sync]]
- [[datacopy_best_practices]]
- [[arithmetic_and_reduce]]
- [[precision_and_runtime]]
