# Precision Hunter Remote Direct Memory Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Keep `ascendc-precision-hunter` multi-agent only, route all remote execution through `ascendc-remote-exec`, add a manifest-free direct-directory remote profile, and split reusable rules vs concrete case memory.

**Architecture:** Keep `ascendc-precision-hunter` as a protocol skill with no fallback mode, push remote execution into `ascendc-remote-exec`, keep generic numeric-mismatch guidance generic, move `VF（ascend950 regbase vector function）` boundary-tail specifics into a dedicated reference, add a process reference for experience capture, and write the verified `direct_probe_case_a` story into project-local `memory/` using one core convention anchor plus two experience notes. Runtime helpers stay small and deterministic, with tests covering direct-directory resolution and workspace recursion protection.

**Tech Stack:** Markdown skills, Python CLI helpers, pytest, project-local memory wiki.

---

### Task 1: Write Failing Coverage For Hunter Remote Gate And Workspace Safety

**Files:**
- Modify: `tests/unit/skills/test_precision_hunter.py`
- Test: `tests/unit/skills/test_precision_hunter.py`

- [ ] **Step 1: Add assertions for the new hunter runtime dependency and remote gate wording**

Add checks that:
- `SKILL.md` references `ascendc-remote-exec`
- `SKILL.md` no longer says runtime dependency is only `memory`
- `Runtime Gate` and `workflow.md` mention remote-skill unavailability as a `preflight blocked` reason
- `Runtime Gate` and `workflow.md` state that remote `probe / prepare / run / collect` go through `ascendc-remote-exec`
- generic `numeric-mismatch-note.md` stays generic and only routes `VF`-qualified boundary/tail/lane-sensitive cases into a dedicated reference

- [ ] **Step 2: Add a workspace recursion regression test**

Create a case where `workspace_root` is nested under `source`, run `workspace_helper.py prepare`, and assert the copied workspace does not recursively contain its own nested copies.

- [ ] **Step 3: Run the focused hunter tests and confirm they fail for the new expectations**

Run:
```bash
python3 -m pytest tests/unit/skills/test_precision_hunter.py -q -k "metadata_and_links_exist or workspace_helper_prepare"
```

Expected:
- metadata assertions fail before doc updates
- recursion test fails before workspace helper fix

### Task 2: Write Failing Coverage For Direct-Directory Remote Execution

**Files:**
- Modify: `tests/fusion_ops/test_remote_ops_cli.py`
- Create: `tests/unit/skills/test_remote_exec.py`

- [ ] **Step 1: Add a direct-directory profile unit test**

Add a temp directory containing:
- `build.sh`
- `scripts/gen_data.py`
- optional `scripts/verify_result.py`

Assert the new profile builds a `TargetSpec` with:
- binary `./build/<name>`
- `gen_stage.command == "python3 scripts/gen_data.py"`
- `verify_stage.command == "python3 scripts/verify_result.py"` when present

- [ ] **Step 2: Add a CLI-level project-root resolution test**

Cover that `remote_ops.resolve_target()` can resolve the new profile from `Path.cwd()` or explicit `--project-root`.

Do not repurpose `fragment_direct_invoke` in this test.  
That path keeps testing manifest-driven scaffolds. The new profile only covers already-existing or lightly-normalized direct directories.

- [ ] **Step 3: Add remote-exec skill doc checks**

Create `tests/unit/skills/test_remote_exec.py` and assert:
- the skill describes the direct-directory minimum contract
- the skill no longer contains legacy/relay wording

- [ ] **Step 4: Run the focused remote tests and confirm they fail**

Run:
```bash
python3 -m pytest tests/fusion_ops/test_remote_ops_cli.py tests/unit/skills/test_remote_exec.py -q
```

Expected:
- failures because the new profile and doc wording do not exist yet

### Task 3: Implement Hunter Doc And Runtime Glue Changes

**Files:**
- Modify: `skills/ascendc-precision-hunter/SKILL.md`
- Modify: `skills/ascendc-precision-hunter/references/workflow.md`
- Modify: `skills/ascendc-precision-hunter/references/runtime-modes.md`
- Create: `skills/ascendc-precision-hunter/references/vf-boundary-tail-mismatch-note.md`
- Create: `skills/ascendc-precision-hunter/references/experience-capture-note.md`
- Modify: `skills/ascendc-precision-hunter/references/numeric-mismatch-note.md`
- Modify: `skills/ascendc-precision-hunter/scripts/render_subagent_prompt.py`
- Modify: `skills/ascendc-precision-hunter/scripts/report_merge.py`
- Modify: `skills/ascendc-precision-hunter/scripts/workspace_helper.py`

- [ ] **Step 1: Update hunter skill wording**

Implement:
- explicit dependency on `ascendc-remote-exec`
- clear `Runtime Gate` blockers for:
  - missing workspace isolation
  - missing remote skill / remote execution path
- one hard rule that remote `probe / prepare / run / collect / cycle` must use `ascendc-remote-exec`

- [ ] **Step 2: Update workflow/runtime reference wording**

Keep only `multi-agent mode`, preserve `preflight blocked`, and align the reference docs with the new remote execution gate.

- [ ] **Step 3: Split generic numeric mismatch vs boundary-tail scenario note**

Implement:
- keep `numeric-mismatch-note.md` generic
- add one `VF`-conditional routing clause into a new `vf-boundary-tail-mismatch-note.md`
- explicitly declare the new scenario note as `VF（ascend950 regbase vector function）`-strongly-related
- document code-recognition cues: `__VEC_SCOPE__`, `RegTensor`, `MaskReg`, `MicroAPI`/`AscendC::Reg::*`, plus mask-driven tail handling, register-level accumulation/reduction, and non-membase/non-DAG traits
- put the 4 tail/mask/zeroing checks in the new reference, not the generic note

- [ ] **Step 4: Add the experience capture process reference**

Create `experience-capture-note.md` and define:
- when a finding should update skill/reference
- when a finding should become `memory/experience`
- why L2 experience must anchor to L1 core
- how to split one concrete case note vs one recurring pattern note

- [ ] **Step 5: Tighten prompt/report runtime glue**

Adjust the existing runtime helpers so the official hunter flow is explicit and deterministic:
- `render_subagent_prompt.py` renders the standardized hunter subagent payload shape
- `report_merge.py` keeps child-report merge and `attempt + verify` closure constraints aligned with the documented workflow

- [ ] **Step 6: Fix workspace recursion**

Change `workspace_helper.py` so a workspace copy never copies the workspace root back into itself when the workspace lives under the source tree.

- [ ] **Step 7: Re-run hunter tests**

Run:
```bash
python3 -m pytest tests/unit/skills/test_precision_hunter.py -q -k "metadata_and_links_exist or workspace_helper_prepare"
```

Expected:
- the new metadata assertions pass
- the recursion regression passes

### Task 4: Implement Direct-Directory Remote Execution

**Files:**
- Modify: `skills/ascendc-remote-exec/SKILL.md`
- Modify: `skills/ascendc-remote-exec/scripts/remote_ops.py`
- Modify: `skills/ascendc-remote-exec/scripts/profiles/__init__.py`
- Create: `skills/ascendc-remote-exec/scripts/profiles/direct_invoke_dir.py`

- [ ] **Step 1: Add the new profile**

Implement a manifest-free profile that validates:
- `build.sh`
- `scripts/gen_data.py`
- optional `scripts/verify_result.py`

and maps the directory into the shared `TargetSpec`.

The profile is consumer-side only.  
If a directory does not satisfy the minimum contract yet, the follow-up path is:
- normalize it manually, or
- generate/retrofit it with `ascendc-fragment-direct-invoke`

- [ ] **Step 2: Register the profile and resolve its project root**

Update `remote_ops.py` so the new profile can resolve from `Path.cwd()` by default, matching direct-probe workflows.

- [ ] **Step 3: Update remote-exec skill docs**

Document:
- direct-directory minimum contract
- recommended commands
- canonical use of `remote_ops.py`

Remove:
- legacy `hc_pre` path section
- any relay/tunnel/legacy wrapper acknowledgement as supported flow

- [ ] **Step 4: Re-run remote tests**

Run:
```bash
python3 -m pytest tests/fusion_ops/test_remote_ops_cli.py tests/unit/skills/test_remote_exec.py -q
```

Expected:
- direct-directory tests pass
- existing fragment-direct-invoke tests still pass

### Task 5: Add Boundary-Tail Guidance And Project Memory

**Files:**
- Modify: `skills/ascendc-precision-hunter/references/numeric-mismatch-note.md`
- Create: `skills/ascendc-precision-hunter/references/vf-boundary-tail-mismatch-note.md`
- Create: `skills/ascendc-precision-hunter/references/experience-capture-note.md`
- Create: `memory/...` via memory scripts, then refine content if needed

- [ ] **Step 1: Update generic numeric mismatch note and create the new scenario note**

Add:
- one `VF`-conditional routing clause in `numeric-mismatch-note.md`
- a new `vf-boundary-tail-mismatch-note.md` carrying:
  - a `VF（ascend950 regbase vector function）` declaration and trigger conditions
  - concrete VF-path recognition cues such as `__VEC_SCOPE__`, `RegTensor`, `MaskReg`, `MicroAPI`/`AscendC::Reg::*`, plus mask-driven tail handling, register-level accumulation/reduction, and non-membase/non-DAG traits
  - `UpdateMask<T>(sreg)` post-update check
  - float direct `DataCopy` zeroing check
  - tail-loop `pregMain` contamination check
  - final reduce tail-mask reuse check
  - optional scout input suggestions for `VL-1 / VL / VL+tail`
  - optional lane-sensitive inputs `15 / 16 / 63 / 79`
- a new `experience-capture-note.md` carrying:
  - skill vs memory boundary
  - core-first requirement
  - case note vs pattern note split
  - required evidence checklist

- [ ] **Step 2: Initialize project-local memory**

Run:
```bash
python3 skills/memory/scripts/memory_init.py --project-root <project-root>
```

- [ ] **Step 3: Create one core convention anchor and two experience notes**

Create:
- one core convention note: `Precision Hunter Boundary Tail Mismatch Checklist`
- one experience pitfall for `direct_probe_case_a`
- one experience pattern for reuse beyond this exact case

The experience notes must reference the core convention note, not each other directly, so they satisfy the `memory` skill layering rule.

- [ ] **Step 4: Run memory lint and rebuild**

Run:
```bash
python3 skills/memory/scripts/memory_lint.py --memory-root <project-root>/memory
python3 skills/memory/scripts/memory_rebuild_catalog.py --memory-root <project-root>/memory
```

Expected:
- lint passes
- catalog rebuild succeeds

### Task 6: End-To-End Verification

**Files:**
- Verify only

- [ ] **Step 1: Run the focused regression suite**

Run:
```bash
python3 -m pytest \
  tests/unit/skills/test_precision_hunter.py \
  tests/fusion_ops/test_remote_ops_cli.py \
  tests/unit/skills/test_remote_exec.py \
  tests/unit/skills/test_memory.py \
  -q
```

- [ ] **Step 2: Run targeted CLI verification**

Run:
```bash
python3 skills/ascendc-precision-hunter/scripts/workspace_helper.py prepare --source teams/ascendc-fusion-ops-team/output/direct_probe_case_a --workspace-root /tmp/ph-workspaces --round-id R1 --hypothesis-id H1
python3 skills/ascendc-remote-exec/scripts/remote_ops.py --profile direct_invoke_dir --project-root teams/ascendc-fusion-ops-team/output/direct_probe_case_a probe
```

Expected:
- workspace helper emits a valid manifest
- remote profile resolves cleanly

- [ ] **Step 3: Inspect diff and summarize**

Inspect:
```bash
git diff -- skills/ascendc-precision-hunter skills/ascendc-remote-exec memory docs/superpowers/specs/2026-04-22-precision-hunter-remote-direct-memory-design.md docs/superpowers/plans/2026-04-22-precision-hunter-remote-direct-memory.md tests/unit/skills/test_precision_hunter.py tests/fusion_ops/test_remote_ops_cli.py tests/unit/skills/test_remote_exec.py
```
