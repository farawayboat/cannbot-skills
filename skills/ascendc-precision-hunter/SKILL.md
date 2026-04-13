---
name: ascendc-precision-hunter
description: >-
  Ascend C precision issue and operator-level AIC error / hang / timeout /
  no-output diagnosis skill. Triggers: precision mismatch, all-zero output,
  tail block errors, AIC error, hang, timeout, no-output, or requests to
  locate issues with PRINTF / DumpTensor / GetValue/SetValue.
---

# AscendC Precision Hunter

Use this skill for multi-hypothesis localization of AscendC precision regressions and operator-level runtime anomalies.

## Core Rule

The runtime dependency is only `memory`. Do not rely on other precision skills at runtime.

## Planned Workflow Entry Points

The following entrypoints are part of the later implementation tasks and are documented here so the workflow boundary is explicit:
This scaffold is future-facing; the scripts below are not created in Task 1.

1. Session state lifecycle helper: `scripts/state_cli.py`
2. Workspace isolation helper: `scripts/workspace_helper.py`
3. Attempt diff snapshot helper: `scripts/snapshot_diff.py`
4. Clean recheck runner: `scripts/recheck_runner.py`
5. Memory bridge helper: `scripts/memory_bridge.py`

## Allowed Observation Tools

- `PRINTF/printf` for scalar checks and branch tracing
- `DumpTensor` for intermediate tensor inspection
- `GetValue/SetValue` for mirroring small values into debug output
- Binary search commenting, early-return, and checkpoint-style instrumentation

## References

- [Workflow](references/workflow.md)
- [Subagent Contract](references/subagent-contract.md)
- [Recheck Rules](references/recheck-rules.md)
- [Memory Schema](references/memory-schema.md)
- [Hypothesis Catalog](references/hypothesis-catalog.md)
- [Observation Playbook](references/observation-playbook.md)
- [Escalation Protocol](references/escalation-protocol.md)
