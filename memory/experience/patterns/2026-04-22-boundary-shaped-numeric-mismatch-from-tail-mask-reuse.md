---
id: experience/patterns/2026-04-22-boundary-shaped-numeric-mismatch-from-tail-mask-reuse
layer: experience
type: pattern
title: Boundary-Shaped Numeric Mismatch From Tail Mask Reuse
tags:
- precision-hunter
- numeric-mismatch
- vf
- boundary
- tail
created: '2026-04-22T17:10:43+08:00'
updated: '2026-04-22T17:10:43+08:00'
verified: false
status: active
refs:
- '[[core/conventions/precision-hunter-boundary-tail-mismatch-checklist]]'
provenance:
  by: agent
  agent_name: codex
  session: precision-hunter-remote-direct-memory
confidence: high
evidence:
- teams/ascendc-fusion-ops-team/output/direct_probe_case_a/BLIND_EVAL_PROMPT.md
- teams/ascendc-fusion-ops-team/output/direct_probe_case_a/output/reference_0.bin
- teams/ascendc-fusion-ops-team/output/direct_probe_case_a/output/observed_0.bin
---

## Pattern

- When a numeric mismatch is boundary-shaped, tail-only, or lane-sensitive, suspect mask semantics before blaming pure arithmetic drift.
- In `VF（ascend950 regbase vector function）` code, this often shows up as one of two coupled failures:
  - the last tail mask leaks into a later full reduction
  - masked-off lanes keep stale values and later participate in full-lane math

## Why It Works

- [[core/conventions/precision-hunter-boundary-tail-mismatch-checklist]] gives the right order because mask misuse usually changes output shape in a structured way.
- The signal is different from normal floating-point noise: most values stay correct, but a specific boundary or lane position fails reproducibly.
- That makes scout evidence much more valuable than random tolerance comparisons.

## Evidence

- `teams/ascendc-fusion-ops-team/output/direct_probe_case_a/BLIND_EVAL_PROMPT.md` captures the blind-eval framing for the case.
- `teams/ascendc-fusion-ops-team/output/direct_probe_case_a/output/reference_0.bin` and `teams/ascendc-fusion-ops-team/output/direct_probe_case_a/output/observed_0.bin` record the concrete `1000.0 -> 1.0` mismatch used to characterize the pattern.

## When To Reuse

- Reuse this pattern when scout already shows a VF/regbase vector path and the wrong result changes with `VL-1 / VL / VL+tail` style boundary movement.
- Reuse it when moving the critical value across lanes changes whether the mismatch appears.
- Do not reuse it for broad all-element drift, generic tiling mismatch, or obvious copy offset corruption unless the evidence later narrows to the same mask-driven shape.
