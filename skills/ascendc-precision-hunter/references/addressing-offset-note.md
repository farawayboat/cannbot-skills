# Addressing-Offset Note

## Purpose
- The `addressing-offset overlay` is the cross-cutting root-cause overlay for boundary-shaped drift and shifted-region failures.
- Use this overlay when scout evidence suggests boundary-shaped drift, shifted regions, tail-only corruption, neighboring-region corruption, or scale-dependent failure.

## Overlay Triggers
- first wrong region starts at a boundary
- only tail region fails
- block 0 passes and later blocks fail
- output looks shifted or written into the wrong window
- neighboring region or sibling output is polluted
- aligned case passes and non-aligned case fails

## Default Hypothesis Templates
- `ADDR-1` base / slot mismatch
- `ADDR-2` bytes-vs-elements mismatch
- `ADDR-3` block / tile / loop offset mismatch
- `ADDR-4` tail valid-count mismatch
- `ADDR-5` copy-out destination offset mismatch
- `ADDR-6` alias / overlap corruption

## Default Observation Priorities
- identify the first shifted or zeroed region
- verify the intended write window start
- verify the valid-count / copy span
- check neighboring region pollution
