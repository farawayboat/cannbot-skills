---
id: experience/pitfalls/2026-04-22-direct-probe-case-a-final-reduce-tail-mask-mismatch
layer: experience
type: pitfall
title: Direct Probe Case A Final Reduce Tail Mask Mismatch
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
- teams/ascendc-fusion-ops-team/output/direct_probe_case_a/scripts/gen_data.py
- teams/ascendc-fusion-ops-team/output/direct_probe_case_a/scripts/verify_result.py
---

## Symptom

- In the direct probe case, the expected value was `1000.0` but the observed value was `1.0`.
- The mismatch was not global noise: it appeared as a boundary-shaped failure in a VF/regbase vector path.
- The failing entry point was `teams/ascendc-fusion-ops-team/output/direct_probe_case_a`.

## Root Cause / Insight

- The final stage reduction reused the last tail mask instead of reducing the fully accumulated lanes.
- This case also reinforced the second check in [[core/conventions/precision-hunter-boundary-tail-mismatch-checklist]]: even when the reproduced symptom is a final-mask bug, stale-lane contamination remains a companion risk if `float` loads are not zeroed before full-lane math.
- The good probe fix for proving the stage was not automatically the best production fix.

## Evidence

- `teams/ascendc-fusion-ops-team/output/direct_probe_case_a/BLIND_EVAL_PROMPT.md` records the blind-eval seed and runtime entry.
- `teams/ascendc-fusion-ops-team/output/direct_probe_case_a/scripts/gen_data.py` encodes the failing input and golden.
- `teams/ascendc-fusion-ops-team/output/direct_probe_case_a/scripts/verify_result.py` encodes the observed-vs-reference check used in the remote run.

## Follow-up

- Keep the probe scaffold because it is a good strict-eval seed for future skill validation.
- Prefer production recommendations that remove stale-lane contamination and final-mask misuse at the real root, rather than promoting a local proof workaround into the default patch.
