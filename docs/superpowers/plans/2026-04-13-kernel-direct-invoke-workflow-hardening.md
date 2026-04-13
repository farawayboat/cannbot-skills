# Kernel Direct Invoke Workflow Hardening Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Implement P0-P3 of the approved hardening design for `kernel_direct_invoke`: direct-mode gates, `workflow_state.json`, fragment branch locking, and explicit artifact-root handling.

**Architecture:** Add direct-invoke-specific gate helpers under `scripts/fusion_ops/gate/`, introduce a state helper that owns step progression, derive fragment decisions from `design.md` instead of a separate contract file, and rewrite `kernel_direct_invoke.md` so its hard transitions point at gate/state scripts rather than prose-only checkpoints.

**Tech Stack:** Python, pytest, Markdown workflows, JSON state files, ripgrep-based doc checks

**Scope note:** This plan intentionally stops at `kernel_direct_invoke` plus reusable helper code. Cross-workflow rollout to `new_operator` / `modify_operator` is deferred to a follow-up plan after direct-invoke validation.

---

## File Structure

### Create

| File | Responsibility |
|---|---|
| `scripts/fusion_ops/gate/direct_invoke.py` | Direct-mode gate helpers and `design.md` fragment-table parser |
| `scripts/fusion_ops/gate/state.py` | Workflow state read/write helpers and step transition enforcement |
| `scripts/fusion_ops/tests/test_kernel_direct_invoke_workflow.py` | Workflow markdown invariants |
| `scripts/fusion_ops/tests/test_direct_invoke_gates.py` | Direct-mode gate regression tests |
| `scripts/fusion_ops/tests/test_workflow_state.py` | State write-permission and transition tests |

### Modify

| File | Responsibility |
|---|---|
| `scripts/fusion_ops/gate/check.py` | Add `--mode direct`, route direct gates, and delegate pass-state writes to state helper |
| `scripts/fusion_ops/gate/contracts.py` | Make `validate_design()` accept direct-invoke file lists and required headings |
| `scripts/fusion_ops/gate/completeness.py` | Add low-cost completeness checks for `.asc` projects |
| `scripts/fusion_ops/gate/cross_stage.py` | Add direct-invoke consistency checks driven by `design.md` and `workflow_state.json` |
| `teams/ascendc-fusion-ops-team/references/workflows/kernel_direct_invoke.md` | Replace prose-only hard gates with explicit state/gate commands and remove implicit dependency drift |
| `teams/ascendc-fusion-ops-team/AGENTS.md` | Document direct-mode state/gate protocol |
| `teams/ascendc-fusion-ops-team/CLAUDE.md` | Sync top-level protocol with state-owned pass semantics |

### Verification Targets

| Command | Why it matters |
|---|---|
| `pytest scripts/fusion_ops/tests/test_kernel_direct_invoke_workflow.py -q` | Locks markdown branch invariants |
| `pytest scripts/fusion_ops/tests/test_direct_invoke_gates.py -q` | Verifies direct-mode gates and fragment parsing |
| `pytest scripts/fusion_ops/tests/test_workflow_state.py -q` | Verifies state ownership and transition rules |
| `pytest scripts/fusion_ops/tests/test_knowledge_paths.py -q` | Guards unrelated knowledge-path regressions |
| `pytest scripts/fusion_ops/tests/test_compile_knowledge.py -q` | Guards current Python test harness behavior |

---

### Task 1: Lock Current Workflow Failures With Regression Tests

**Files:**
- Create: `scripts/fusion_ops/tests/test_kernel_direct_invoke_workflow.py`
- Test: `scripts/fusion_ops/tests/test_kernel_direct_invoke_workflow.py`

- [ ] **Step 1: Write the failing workflow invariants test file**

Write this file:

```python
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent.parent.parent
WORKFLOW = (
    REPO_ROOT
    / "teams"
    / "ascendc-fusion-ops-team"
    / "references"
    / "workflows"
    / "kernel_direct_invoke.md"
)


def _section(text: str, start: str, end: str) -> str:
    begin = text.index(start)
    finish = text.index(end, begin)
    return text[begin:finish]


def test_delegated_design_rejoins_d2_5():
    text = WORKFLOW.read_text(encoding="utf-8")
    delegated = _section(text, "## D2-delegated", "## D2.5")
    assert "进入 D2.5" in delegated
    assert "进入 D3" not in delegated


def test_workflow_declares_state_file_and_direct_gates():
    text = WORKFLOW.read_text(encoding="utf-8")
    assert "workflow_state.json" in text
    assert "post_fragment_batch" in text
    assert "post_compile_direct" in text


def test_workflow_no_longer_claims_fragment_step_is_identical_to_new_operator():
    text = WORKFLOW.read_text(encoding="utf-8")
    assert "流程与 `new_operator.md` 的 Step 3.1b-fragment 完全相同" not in text
```

- [ ] **Step 2: Run the test to verify it fails on the current workflow**

Run:

```bash
cd /mnt/workspace/code/opensource_skill
pytest scripts/fusion_ops/tests/test_kernel_direct_invoke_workflow.py -q
```

Expected: at least the delegated-flow and direct-gate assertions fail against the current markdown.

- [ ] **Step 3: Commit the red test**

```bash
git add scripts/fusion_ops/tests/test_kernel_direct_invoke_workflow.py
git commit -m "test: lock kernel direct invoke workflow invariants"
```

---

### Task 2: Add `workflow_state.json` Ownership And Transition Rules

**Files:**
- Create: `scripts/fusion_ops/gate/state.py`
- Create: `scripts/fusion_ops/tests/test_workflow_state.py`
- Test: `scripts/fusion_ops/tests/test_workflow_state.py`

- [ ] **Step 1: Write the failing state tests**

Create `scripts/fusion_ops/tests/test_workflow_state.py`:

```python
import tempfile
from pathlib import Path

from scripts.fusion_ops.gate.state import (
    load_state,
    start_step,
    pass_step,
    confirm_flag,
    can_enter_step,
)


def test_masteragent_can_start_but_cannot_pass_step():
    with tempfile.TemporaryDirectory() as tmp:
        state_path = Path(tmp) / "workflow_state.json"
        start_step(state_path, "D2", actor="master")
        state = load_state(state_path)
        assert state["steps"]["D2"] == "in_progress"
        try:
            pass_step(state_path, "D2", actor="master")
        except PermissionError:
            pass
        else:
            raise AssertionError("master should not be allowed to pass a step")


def test_gate_can_pass_step_and_attach_artifacts():
    with tempfile.TemporaryDirectory() as tmp:
        state_path = Path(tmp) / "workflow_state.json"
        start_step(state_path, "D2.5", actor="master")
        pass_step(
            state_path,
            "D2.5",
            actor="gate",
            artifacts=["output/demo/cross_review_design.json"],
        )
        state = load_state(state_path)
        assert state["steps"]["D2.5"] == "passed"
        assert state["artifacts"]["D2.5"] == ["output/demo/cross_review_design.json"]


def test_fragment_mode_blocks_d5():
    with tempfile.TemporaryDirectory() as tmp:
        state_path = Path(tmp) / "workflow_state.json"
        start_step(state_path, "D2", actor="master")
        pass_step(state_path, "D2", actor="gate")
        confirm_flag(state_path, "fragment_mode", True, actor="gate")
        allowed, reason = can_enter_step(state_path, "D5")
        assert allowed is False
        assert "fragment_mode" in reason


def test_d4_5c_requires_all_fragments_passed():
    with tempfile.TemporaryDirectory() as tmp:
        state_path = Path(tmp) / "workflow_state.json"
        start_step(state_path, "D4.5b", actor="master")
        pass_step(state_path, "D4.5b", actor="gate")
        allowed, reason = can_enter_step(state_path, "D4.5c")
        assert allowed is False
        assert "all_fragments_passed" in reason
```

- [ ] **Step 2: Run the state test to verify it fails**

Run:

```bash
cd /mnt/workspace/code/opensource_skill
pytest scripts/fusion_ops/tests/test_workflow_state.py -q
```

Expected: import failure because `scripts.fusion_ops.gate.state` does not exist yet.

- [ ] **Step 3: Implement `scripts/fusion_ops/gate/state.py`**

Write the file with these public functions:

```python
import argparse
import json
from pathlib import Path


def load_state(path: Path) -> dict:
    if not path.exists():
        return {"steps": {}, "flags": {}, "artifacts": {}}
    return json.loads(path.read_text(encoding="utf-8"))


def _save_state(path: Path, state: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(state, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def start_step(path: Path, step: str, actor: str) -> None:
    if actor != "master":
        raise PermissionError("only master can start a step")
    state = load_state(path)
    state.setdefault("steps", {})[step] = "in_progress"
    _save_state(path, state)


def pass_step(path: Path, step: str, actor: str, artifacts: list[str] | None = None) -> None:
    if actor != "gate":
        raise PermissionError("only gate can pass a step")
    state = load_state(path)
    state.setdefault("steps", {})[step] = "passed"
    if artifacts:
        state.setdefault("artifacts", {})[step] = artifacts
    _save_state(path, state)


def confirm_flag(path: Path, flag: str, value: bool, actor: str) -> None:
    if actor not in {"gate", "master-confirm"}:
        raise PermissionError("confirmation must go through a helper actor")
    state = load_state(path)
    state.setdefault("flags", {})[flag] = value
    _save_state(path, state)


PRECONDITIONS = {
    "D2": lambda state: state.get("steps", {}).get("D1") == "passed",
    "D3": lambda state: state.get("flags", {}).get("design_user_confirmed") is True,
    "D4.5c": lambda state: state.get("flags", {}).get("all_fragments_passed") is True,
    "D5": lambda state: state.get("flags", {}).get("fragment_mode") is not True,
}


def can_enter_step(path: Path, step: str) -> tuple[bool, str]:
    state = load_state(path)
    if step in PRECONDITIONS and not PRECONDITIONS[step](state):
        if step == "D5":
            return False, "fragment_mode=true blocks D5"
        if step == "D4.5c":
            return False, "all_fragments_passed=true is required before D4.5c"
        return False, f"preconditions not met for {step}"
    return True, ""


def main() -> None:
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_start = sub.add_parser("start")
    p_start.add_argument("--state-file", required=True)
    p_start.add_argument("--step", required=True)
    p_start.add_argument("--actor", required=True)

    p_pass = sub.add_parser("pass")
    p_pass.add_argument("--state-file", required=True)
    p_pass.add_argument("--step", required=True)
    p_pass.add_argument("--actor", required=True)
    p_pass.add_argument("--artifact", action="append", default=[])

    p_confirm = sub.add_parser("confirm")
    p_confirm.add_argument("--state-file", required=True)
    p_confirm.add_argument("--flag", required=True)
    p_confirm.add_argument("--value", required=True)
    p_confirm.add_argument("--actor", required=True)

    p_check = sub.add_parser("check")
    p_check.add_argument("--state-file", required=True)
    p_check.add_argument("--step", required=True)

    args = parser.parse_args()
    path = Path(args.state_file)

    if args.cmd == "start":
        start_step(path, args.step, args.actor)
    elif args.cmd == "pass":
        pass_step(path, args.step, args.actor, args.artifact)
    elif args.cmd == "confirm":
        confirm_flag(path, args.flag, args.value.lower() == "true", args.actor)
    elif args.cmd == "check":
        ok, reason = can_enter_step(path, args.step)
        if not ok:
            raise SystemExit(reason)
        print("OK")


if __name__ == "__main__":
    main()
```

- [ ] **Step 4: Re-run the state tests**

Run:

```bash
cd /mnt/workspace/code/opensource_skill
pytest scripts/fusion_ops/tests/test_workflow_state.py -q
```

Expected: PASS.

- [ ] **Step 5: Commit the state helper**

```bash
git add scripts/fusion_ops/gate/state.py scripts/fusion_ops/tests/test_workflow_state.py
git commit -m "feat: add workflow state helper for direct invoke flow"
```

---

### Task 3: Add Direct-Mode Gate Helpers And `design.md` Fragment Parsing

**Files:**
- Create: `scripts/fusion_ops/gate/direct_invoke.py`
- Create: `scripts/fusion_ops/tests/test_direct_invoke_gates.py`
- Modify: `scripts/fusion_ops/gate/contracts.py`
- Modify: `scripts/fusion_ops/gate/completeness.py`
- Modify: `scripts/fusion_ops/gate/cross_stage.py`
- Test: `scripts/fusion_ops/tests/test_direct_invoke_gates.py`

- [ ] **Step 1: Write the failing direct gate tests**

Create `scripts/fusion_ops/tests/test_direct_invoke_gates.py`:

```python
import tempfile
from pathlib import Path

from scripts.fusion_ops.gate.direct_invoke import (
    parse_fragment_table,
    check_direct_scaffold,
    check_fragment_batch,
)


DESIGN_MD = """\
## Kernel Decomposition

| # | fragment_name | type | input tensors | output tensors | core APIs | math definition |
|---|---------------|------|---------------|----------------|-----------|-----------------|
| 1 | copy_in | data_move | x | x_ub | DataCopy | GM -> UB |
| 2 | compute_core | compute | x_ub | y_ub | Cast,Mul | y=x*x |
"""


def test_parse_fragment_table_extracts_fragment_names():
    fragments = parse_fragment_table(DESIGN_MD)
    assert [item["name"] for item in fragments] == ["copy_in", "compute_core"]


def test_direct_scaffold_requires_all_expected_files():
    with tempfile.TemporaryDirectory() as tmp:
        project = Path(tmp)
        (project / "scripts").mkdir()
        (project / "demo.asc").write_text("// asc\n", encoding="utf-8")
        errors = check_direct_scaffold(project, "demo")
        assert any("CMakeLists.txt" in err for err in errors)


def test_fragment_batch_requires_build_run_verify_pass():
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        fragment_dir = root / "copy_in"
        fragment_dir.mkdir(parents=True)
        (fragment_dir / "validation_report.md").write_text(
            "build PASS\nrun PASS\nverify FAIL\n",
            encoding="utf-8",
        )
        ok, errors = check_fragment_batch(root, ["copy_in"])
        assert ok is False
        assert any("verify PASS" in err for err in errors)
```

- [ ] **Step 2: Run the test to verify it fails**

Run:

```bash
cd /mnt/workspace/code/opensource_skill
pytest scripts/fusion_ops/tests/test_direct_invoke_gates.py -q
```

Expected: import failure because `scripts.fusion_ops.gate.direct_invoke` does not exist yet.

- [ ] **Step 3: Implement `scripts/fusion_ops/gate/direct_invoke.py`**

Write this file:

```python
import re
from pathlib import Path


def parse_fragment_table(design_text: str) -> list[dict[str, str]]:
    lines = design_text.splitlines()
    rows: list[dict[str, str]] = []
    in_table = False
    for line in lines:
        if "| # | fragment_name | type | input tensors | output tensors | core APIs | math definition |" in line:
            in_table = True
            continue
        if in_table and line.startswith("|---"):
            continue
        if in_table and line.startswith("|"):
            cols = [part.strip() for part in line.strip().strip("|").split("|")]
            if len(cols) == 7:
                rows.append(
                    {
                        "index": cols[0],
                        "name": cols[1],
                        "type": cols[2],
                        "inputs": cols[3],
                        "outputs": cols[4],
                        "apis": cols[5],
                        "math": cols[6],
                    }
                )
            continue
        if in_table and line.strip() and not line.startswith("|"):
            break
    return rows


def check_direct_scaffold(project_dir: Path, op_name: str) -> list[str]:
    required = [
        project_dir / f"{op_name}.asc",
        project_dir / "CMakeLists.txt",
        project_dir / "build.sh",
        project_dir / "data_utils.h",
        project_dir / "scripts" / "gen_data.py",
        project_dir / "scripts" / "verify_result.py",
    ]
    errors: list[str] = []
    for path in required:
        if not path.exists():
            errors.append(f"missing required direct-invoke file: {path.name}")
    return errors


def check_fragment_batch(fragments_root: Path, fragment_names: list[str]) -> tuple[bool, list[str]]:
    errors: list[str] = []
    for name in fragment_names:
        report = fragments_root / name / "validation_report.md"
        if not report.exists():
            errors.append(f"{name}: missing validation_report.md")
            continue
        text = report.read_text(encoding="utf-8", errors="replace")
        for marker in ("build PASS", "run PASS", "verify PASS"):
            if marker not in text:
                errors.append(f"{name}: missing '{marker}' in validation_report.md")
    return len(errors) == 0, errors
```

- [ ] **Step 4.5: Define the fragment validation report format in the workflow and implementer contract**

Update the fragment phase requirements so each fragment must write `validation_report.md` with this minimum fixed format:

```md
# Fragment Validation Report

- fragment: copy_in
- build_exit_code: 0
- run_exit_code: 0
- verify_exit_code: 0

build PASS
run PASS
verify PASS
```

Keep the gate strict and stable; do not widen the parser to arbitrary natural-language report text.

- [ ] **Step 4: Extend the existing gate modules for direct mode**

Apply these exact changes:

```python
# scripts/fusion_ops/gate/contracts.py
def validate_design(path: str, mode: str = "full") -> tuple[bool, list[str]]:
    ...
    if mode == "direct":
        direct_refs = re.findall(r'\b[\w/]+\.(?:asc|py|sh|md|txt)\b', content)
        if not direct_refs:
            errors.append("design.md does not reference any direct-invoke project files")
        return len(errors) == 0, errors
```

```python
# scripts/fusion_ops/gate/completeness.py
def check_direct_project_completeness(project_dir: Path, op_name: str) -> list[str]:
    errors = []
    asc_file = project_dir / f"{op_name}.asc"
    if not asc_file.exists() or asc_file.stat().st_size < 128:
        errors.append(f"{asc_file.name}: file missing or too small for direct invoke")
    for rel in ("scripts/gen_data.py", "scripts/verify_result.py"):
        path = project_dir / rel
        if not path.exists() or path.stat().st_size < 64:
            errors.append(f"{rel}: file missing or too small")
    return errors
```

```python
# scripts/fusion_ops/gate/cross_stage.py
def check_direct_design_vs_state(design_path: Path, fragment_mode: bool) -> list[str]:
    text = design_path.read_text(encoding="utf-8", errors="replace")
    has_decomposition = "## Kernel Decomposition" in text
    if fragment_mode and not has_decomposition:
        return ["STATE-DESIGN GAP: fragment_mode=true but design.md lacks Kernel Decomposition"]
    if (not fragment_mode) and has_decomposition:
        return ["STATE-DESIGN GAP: design.md has Kernel Decomposition but state is not in fragment mode"]
    return []
```

- [ ] **Step 5: Re-run the direct gate tests**

Run:

```bash
cd /mnt/workspace/code/opensource_skill
pytest scripts/fusion_ops/tests/test_direct_invoke_gates.py -q
```

Expected: PASS.

- [ ] **Step 6: Commit the direct gate layer**

```bash
git add \
  scripts/fusion_ops/gate/direct_invoke.py \
  scripts/fusion_ops/gate/contracts.py \
  scripts/fusion_ops/gate/completeness.py \
  scripts/fusion_ops/gate/cross_stage.py \
  scripts/fusion_ops/tests/test_direct_invoke_gates.py
git commit -m "feat: add direct invoke gate helpers and fragment parsing"
```

---

### Task 4: Route Direct Gates Through `check.py` And Make Gate PASS Own State Writes

**Files:**
- Modify: `scripts/fusion_ops/gate/check.py`
- Modify: `scripts/fusion_ops/gate/state.py`
- Test: `scripts/fusion_ops/tests/test_workflow_state.py`
- Test: `scripts/fusion_ops/tests/test_direct_invoke_gates.py`

- [ ] **Step 1: Add a failing integration test for direct-mode gate dispatch**

Append this test to `scripts/fusion_ops/tests/test_direct_invoke_gates.py`:

```python
from scripts.fusion_ops.gate.check import GATES


def test_check_py_registers_direct_mode_gates():
    assert "post_fragment_batch" in GATES
    assert "post_compile_direct" in GATES
```

- [ ] **Step 2: Run the test to verify it fails**

Run:

```bash
cd /mnt/workspace/code/opensource_skill
pytest scripts/fusion_ops/tests/test_direct_invoke_gates.py -q
```

Expected: FAIL because `GATES` does not include the direct-mode gate names yet.

- [ ] **Step 3: Update `scripts/fusion_ops/gate/check.py`**

Apply these exact edits:

```python
GATES["post_fragment_batch"] = "Direct invoke: verify all fragment validation reports"
GATES["post_compile_direct"] = "Direct invoke: verify direct binary exists"
```

Also add:

```python
parser.add_argument("--mode", choices=["full", "direct"], default="full")
parser.add_argument("--project-dir", default=None)
parser.add_argument("--state-file", default=None)
```

And in the dispatch body:

```python
from scripts.fusion_ops.gate.state import pass_step
from scripts.fusion_ops.gate.direct_invoke import check_fragment_batch, parse_fragment_table

...
elif args.gate == "post_fragment_batch":
    if not args.project_dir:
        parser.error("--project-dir is required for post_fragment_batch")
    fragment_root = Path(args.project_dir)
    design_path = OUTPUT_DIR / args.op / "design.md"
    fragment_names = [item["name"] for item in parse_fragment_table(design_path.read_text(encoding="utf-8"))]
    ok, errors = check_fragment_batch(fragment_root, fragment_names)
    output = "\n".join(errors) if errors else "fragment batch PASS"
    if ok and args.state_file:
        pass_step(Path(args.state_file), "D4.5b", actor="gate", artifacts=[str(fragment_root)])
```

- [ ] **Step 4: Re-run the direct and state tests**

Run:

```bash
cd /mnt/workspace/code/opensource_skill
pytest \
  scripts/fusion_ops/tests/test_direct_invoke_gates.py \
  scripts/fusion_ops/tests/test_workflow_state.py -q
```

Expected: PASS.

- [ ] **Step 5: Commit the gate routing**

```bash
git add scripts/fusion_ops/gate/check.py scripts/fusion_ops/gate/state.py \
  scripts/fusion_ops/tests/test_direct_invoke_gates.py \
  scripts/fusion_ops/tests/test_workflow_state.py
git commit -m "feat: route direct invoke gates through check.py"
```

---

### Task 5: Rewrite `kernel_direct_invoke.md` To Use State/Gate Commands

**Files:**
- Modify: `teams/ascendc-fusion-ops-team/references/workflows/kernel_direct_invoke.md`
- Test: `scripts/fusion_ops/tests/test_kernel_direct_invoke_workflow.py`

- [ ] **Step 1: Replace delegated-flow bypass text**

Change the `D2-delegated` completion branch to:

```md
- `verdict == PASS` → 写入/确认 `output/{op_name}/design.md` 已生成 → 运行 `post_design` gate → 进入 D2.5（Design Cross Review）
- `verdict == FAIL` → 展示失败原因，询问用户是否切换到 inline 模式重试
```

Delete any text that says delegated mode can go directly to `D3`.

- [ ] **Step 2: Add artifact-root definitions near the top**

Insert this exact block after `前置变量`:

```md
## Artifact Roots

- `artifact_root = output/{op_name}`：spec/design/review/state/gate 产物
- `project_root = {output_dir}/{op_name}`：直调项目、build 产物、input/output 数据
```

- [ ] **Step 3: Replace prose-only step completion with explicit commands**

Add these commands after successful hard gates:

```bash
python -m scripts.fusion_ops.gate.state start --state-file output/{op_name}/workflow_state.json --step D2 --actor master
python scripts/fusion_ops/gate/check.py --gate post_design --mode direct --op {op_name} --state-file output/{op_name}/workflow_state.json
```

At minimum, add these fully concrete examples:

```bash
# D1
python -m scripts.fusion_ops.gate.state start --state-file output/{op_name}/workflow_state.json --step D1 --actor master
python scripts/fusion_ops/gate/check.py --gate post_spec --op {op_name} --state-file output/{op_name}/workflow_state.json

# D2
python -m scripts.fusion_ops.gate.state start --state-file output/{op_name}/workflow_state.json --step D2 --actor master
python scripts/fusion_ops/gate/check.py --gate post_design --mode direct --op {op_name} --state-file output/{op_name}/workflow_state.json

# D4.5b
python -m scripts.fusion_ops.gate.state start --state-file output/{op_name}/workflow_state.json --step D4.5b --actor master
python scripts/fusion_ops/gate/check.py --gate post_fragment_batch --mode direct --op {op_name} --project-dir output/{op_name}/fragments --state-file output/{op_name}/workflow_state.json

# D5.1
python -m scripts.fusion_ops.gate.state start --state-file output/{op_name}/workflow_state.json --step D5.1 --actor master
python scripts/fusion_ops/gate/check.py --gate post_compile_direct --mode direct --op {op_name} --project-dir {output_dir}/{op_name} --state-file output/{op_name}/workflow_state.json
```

For `D2.5`, `D3`, `D4`, and `D7`, use the same pattern: `state start` first, then the step-specific gate helper.

Do **not** describe pass-state writes as a manual action; the markdown must say the gate script performs that write.

- [ ] **Step 4: Remove the implicit dependency wording on `new_operator.md` fragment text**

Replace any wording equivalent to:

```md
流程与 `new_operator.md` 的 Step 3.1b-fragment 完全相同。
```

with:

```md
fragment 开发与 assembly 由本文件显式定义，并通过 `post_fragment_batch` gate 判定是否允许继续。
```

- [ ] **Step 5: Re-run the workflow markdown test**

Run:

```bash
cd /mnt/workspace/code/opensource_skill
pytest scripts/fusion_ops/tests/test_kernel_direct_invoke_workflow.py -q
```

Expected: PASS.

- [ ] **Step 6: Commit the workflow rewrite**

```bash
git add teams/ascendc-fusion-ops-team/references/workflows/kernel_direct_invoke.md \
  scripts/fusion_ops/tests/test_kernel_direct_invoke_workflow.py
git commit -m "refactor: harden kernel direct invoke workflow transitions"
```

---

### Task 6: Sync Top-Level Team Protocol And Run Full Verification

**Files:**
- Modify: `teams/ascendc-fusion-ops-team/AGENTS.md`
- Modify: `teams/ascendc-fusion-ops-team/CLAUDE.md`
- Test: all relevant regression targets

- [ ] **Step 1: Update `AGENTS.md`**

Add short protocol text covering:

```md
- `workflow_state.json` 是 direct invoke workflow 的唯一执行状态源
- MasterAgent 只能启动步骤，不能手工把步骤写成 passed
- 直调模式的 `fragment-first` 由 state + gate 双重锁定
```

- [ ] **Step 2: Update `CLAUDE.md`**

Add matching top-level protocol text:

```md
- hard gate PASS 由脚本裁决，MasterAgent 不得手工把 step 标记为 passed
- delegated 设计分支必须重新汇入 D2.5 / D2.6
- context 恢复后先读取 `workflow_state.json`
```

- [ ] **Step 3: Run the focused regression suite**

Run:

```bash
cd /mnt/workspace/code/opensource_skill
pytest \
  scripts/fusion_ops/tests/test_kernel_direct_invoke_workflow.py \
  scripts/fusion_ops/tests/test_direct_invoke_gates.py \
  scripts/fusion_ops/tests/test_workflow_state.py \
  scripts/fusion_ops/tests/test_knowledge_paths.py \
  scripts/fusion_ops/tests/test_compile_knowledge.py -q
```

Expected: PASS.

- [ ] **Step 4: Run doc sanity checks**

Run:

```bash
cd /mnt/workspace/code/opensource_skill
rg -n "进入 D3" teams/ascendc-fusion-ops-team/references/workflows/kernel_direct_invoke.md
rg -n "完全相同" teams/ascendc-fusion-ops-team/references/workflows/kernel_direct_invoke.md
rg -n "workflow_state.json|post_fragment_batch|post_compile_direct" \
  teams/ascendc-fusion-ops-team/AGENTS.md \
  teams/ascendc-fusion-ops-team/CLAUDE.md \
  teams/ascendc-fusion-ops-team/references/workflows/kernel_direct_invoke.md
```

Expected:
- the first two commands return no unwanted matches
- the third command returns synchronized protocol references

- [ ] **Step 5: Commit the protocol sync**

```bash
git add teams/ascendc-fusion-ops-team/AGENTS.md teams/ascendc-fusion-ops-team/CLAUDE.md
git commit -m "docs: align direct invoke protocol with state-owned gates"
```

---

## Self-Review

### Spec Coverage

- P0 direct-mode gates: covered by Tasks 3 and 4
- P1 workflow state + context recovery: covered by Tasks 2, 4, and 6
- P2 fragment branch lock: covered by Tasks 2, 3, 4, and 5
- P3 artifact-root clarification: covered by Task 5
- P4 cross-workflow rollout: intentionally excluded from this plan per the approved migration order

### Placeholder Scan

No unresolved placeholder markers remain in this plan.

### Consistency Check

- `workflow_state.json` ownership lives in `scripts/fusion_ops/gate/state.py`
- direct invoke gate logic lives in `scripts/fusion_ops/gate/direct_invoke.py`
- workflow markdown regression lives in `scripts/fusion_ops/tests/test_kernel_direct_invoke_workflow.py`
- pass-state writes are routed through `scripts/fusion_ops/gate/check.py`, not manual JSON edits
