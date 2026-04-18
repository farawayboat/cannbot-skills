# Hang Timeout Note

## Symptom Signature

- The run never completes, hits a timeout, or stalls in a repeatable stage.
- Queue waits, missing drains, or pipeline deadlock are common signs.

## Common Buckets

- producer/consumer imbalance in queue usage
- loop condition or tail handling that never exits
- a blocked stage waiting on data that is never written
- a missing synchronization or drain step

## Default Localization Order

1. Identify the last progress point before the stall.
2. Binary-search the control flow to find the first stage that stops advancing.
3. Check queue ownership, drain points, and loop exit conditions.
4. Use [Observation Note](observation-note.md) if you need prints or checkpoints to confirm the stuck branch.

## Pre-Dispatch Scout

Before multi-agent dispatch, capture the last host-side progress point, whether the kernel really entered the active branch, and the first stage that stops making progress.
Do not fan out hypotheses until you know where forward progress actually stopped.

## Reclassification Triggers

- If the run starts completing but outputs drift or only part of the buffer is wrong, reclassify to `numeric_mismatch` or `mixed`.
- If the run completes but nothing is written, reclassify to `no_output` or `mixed`.
- If the stall is replaced by a hard runtime crash, reclassify to `aic_error`.

## Typical Attempt Shapes

- Try the smallest queue, drain, loop-exit, or synchronization patch that can move the last progress point.
- In `attempt + verify`, keep the change narrow enough that a rerun can prove whether forward progress returned or the stall just moved.

## Typical Verify Expectations

- Verify should confirm the last progress point, the first stalled stage, and whether the kernel still enters the intended branch.
- If completion returns but the data is wrong, reclassify before pursuing the next wave.

## When to Use Observation Note

Use it when you need to prove whether the code is still making forward progress or waiting on a specific branch, queue, or loop.
