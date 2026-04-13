# Hypothesis Catalog

Use up to three hypotheses per round. Pick mutually distinct root-cause theories.

## Numeric Mismatch

- tiling parameter mismatch
- layout or tail handling bug
- copy in or copy out offset error
- precision loss in a critical intermediate value

## Runtime Anomaly

- `AIC error` caused by invalid access or unsupported operation
- hang or timeout caused by queue or pipeline deadlock
- no-output caused by an early exit or a write path that never runs

## Observation Strategy

Each hypothesis should name the first observation, the expected signal, and the fallback observation if the first signal is absent.
