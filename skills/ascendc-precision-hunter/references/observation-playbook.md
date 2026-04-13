# Observation Playbook

## First-Line Checks

- Use `PRINTF/printf` to confirm control flow and scalar values.
- Use `DumpTensor` to inspect tensor segments when scalar prints are not enough.
- Use `GetValue/SetValue` to mirror a few key values into a debug buffer.

## Narrowing Techniques

- Binary-search comment out suspect blocks
- Insert early returns to isolate the failing stage
- Add checkpoint copyouts between stages

## Guidance

Start light, then increase observability only as needed. Prefer the smallest observation that can confirm or reject the current hypothesis.
Each hypothesis observation plan should be written as an ordered checklist:

- first observation to take
- expected signal if the hypothesis is correct
- fallback observation if the signal is missing or contradictory
