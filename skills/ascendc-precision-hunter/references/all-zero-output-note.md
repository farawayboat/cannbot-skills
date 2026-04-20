# All Zero Output Note

## Symptom Definition

Use this note when the operator returns successfully but the observed result tensor is an all-zero output.
This is different from a numeric mismatch: here the signal is missing or flattened to zero somewhere in the path, not merely slightly wrong at the end.

## Root-Cause Buckets

1. Input not given, or input already zero unexpectedly.
2. Intermediate dataflow disconnected and the signal becomes zero mid-pipeline.
3. Final output write/copy-out path does not happen.
4. Kernel never really started, so no real work executed.
5. Tiling error causes effective loop count to be zero.

## Default Localization Order

1. Confirm the input is nonzero and the expected output should not be all zero.
2. Prove the kernel entered the debug path by writing a marker.
3. Find the first stage where the signal becomes zero.
4. Check the final write and copy-out path if intermediate data is still live.
5. Recheck tiling and loop-count logic if the kernel appears to do no work.

## How To Read Where Zeros Begin

- If the input dump is already zero, stay in bucket 1 until proven otherwise.
- If the input is nonzero but the first intermediate tensor is zero, focus on bucket 2.
- If intermediates stay nonzero but the GM output is zero, focus on bucket 3.
- If no marker ever appears, treat the case as bucket 4 before looking for math bugs.
- If the marker appears but the loop never iterates or the valid element count is zero, bucket 5 is the likely path.

## PRINTF / DumpTensor Example

Use a lightweight trace first when the kernel path is still reachable.

```cpp
if (GetBlockIdx() == 0) {
    printf("stage=copyin seq=%u rows=%u\n", globalSeqStart, numRows);
    DumpTensor(inLocal, 101, 8);
    DumpTensor(outLocal, 102, 8);
    return;
}
```

Use this to answer one question: does the signal disappear before or after the current stage?

## GetValue / SetValue Fallback

When `printf` or `DumpTensor` is unavailable, mirror a few scalar checkpoints into a debug buffer.
The repo debug templates use `GlobalTensor<uint32_t>.SetValue()` for kernel-side debug output and `ReinterpretCast<uint32_t>().GetValue(i)` to inspect tensor words.

```cpp
if (GetBlockIdx() == 0) {
    PipeBarrier<PIPE_MTE2>();
    GlobalTensor<uint32_t> __dbg;
    __dbg.SetGlobalBuffer(reinterpret_cast<__gm__ uint32_t*>(output), 8);

    LocalTensor<uint32_t> __ubDbg = inLocal.ReinterpretCast<uint32_t>();

    __dbg.SetValue(0, 0xAAAAAAAA);  // entered stage marker
    __dbg.SetValue(1, globalSeqStart);
    __dbg.SetValue(2, numRows);
    __dbg.SetValue(3, __ubDbg.GetValue(0));
    __dbg.SetValue(4, __ubDbg.GetValue(1));
    __dbg.SetValue(5, __ubDbg.GetValue(2));
    __dbg.SetValue(6, __ubDbg.GetValue(3));
    __dbg.SetValue(7, 0xDEADBEEF);  // exit marker
    return;
}
```

Read the debug area on the host side to decide whether the input was zero, the intermediate stage lost signal, or the kernel never reached the checkpoint.

## Localization Notes

- Put the marker in a separate GM area when possible so the real output path does not overwrite the evidence.
- If the stage marker is present but all subsequent values are zero, the problem is usually upstream of the final store.
- If the marker is missing entirely, do not start with math accuracy checks; first prove the kernel and loop path are actually active.

## Pre-Dispatch Scout

Before multi-agent dispatch, run one marker-first scout to prove whether the kernel entered the relevant path and to identify the first stage where signal becomes zero.
Do not dispatch hounds on an all-zero theory until you have kernel-entry evidence and one first-zero-stage clue.
If the output is only partially zero, or if signal disappears only after a boundary, reclassify to `numeric_mismatch` or `mixed`, then check whether the `addressing-offset overlay` should be activated.

## Reclassification Triggers

- Partial-zero or partially correct output is not an all-zero run. Reclassify to `numeric_mismatch` or `mixed` before any more dispatch.
- If the run starts crashing instead of returning zeros, reclassify to `aic_error`.
- If the run stops completing and now hangs, reclassify to `hang_timeout`.

## Typical Attempt Shapes

- Try the smallest marker, input-path, copy-out, or loop-count patch that can prove where signal disappears.
- In `attempt + verify`, keep the edit narrow enough that a clean rerun can show whether the zeroing point moved, the marker appeared, or the output path changed.

## Typical Verify Expectations

- Verify should confirm the kernel-entry marker, the first-zero-stage, and whether the GM output stayed flat or became partially live.
- If any nonzero region appears, reclassify before the next attempt rather than treating the run as still all-zero.
