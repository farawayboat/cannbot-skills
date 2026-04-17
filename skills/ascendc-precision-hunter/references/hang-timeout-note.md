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

## When to Use Observation Note

Use it when you need to prove whether the code is still making forward progress or waiting on a specific branch, queue, or loop.
