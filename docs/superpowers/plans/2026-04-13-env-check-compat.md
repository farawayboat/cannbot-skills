# Env Check Compatibility Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make `env_check.py` recognize the real CANN toolkit layout on this machine and remove false-negative preflight failures before operator workflows start.

**Architecture:** Keep the fix local to `scripts/fusion_ops/env_check.py`, backed by focused unit tests. Only sync docs/config examples that explain which CANN root should be configured, then verify with both targeted tests and a real direct-invoke compile/run.

**Tech Stack:** Python, pytest, existing direct-invoke build scripts, CANN toolkit shell environment

---

### Task 1: Add regression tests for CANN root resolution

**Files:**
- Create: `scripts/fusion_ops/tests/test_env_check.py`
- Modify: `scripts/fusion_ops/env_check.py`

- [ ] **Step 1: Write failing tests for toolkit root resolution**
- [ ] **Step 2: Run the new tests and confirm they fail on current `master` behavior**
- [ ] **Step 3: Implement minimal path normalization and `ccec` discovery changes**
- [ ] **Step 4: Re-run the new tests until they pass**

### Task 2: Sync environment docs

**Files:**
- Modify: `teams/ascendc-fusion-ops-team/references/setup/config.example.yaml`
- Modify: `teams/ascendc-fusion-ops-team/references/setup/setup_guide.md`

- [ ] **Step 1: Update config example comments to recommend the toolkit root**
- [ ] **Step 2: Update setup guide examples to source the real toolkit `set_env.sh` and mention wrapper-directory pitfalls**
- [ ] **Step 3: Re-read docs for contradictions with the new env-check behavior**

### Task 3: Verify end-to-end direct-invoke flow

**Files:**
- No repository file changes required

- [ ] **Step 1: Run targeted pytest for `test_env_check.py` and existing direct-invoke regressions**
- [ ] **Step 2: Run `env_check.py` against the local `ops-nn` repo with the resolved CANN toolkit root**
- [ ] **Step 3: Render or copy a minimal direct-invoke sample project in a temp directory, compile it, run it, and verify outputs**
- [ ] **Step 4: Record the exact commands and outcomes in the final report**
