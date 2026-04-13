# AscendC Precision Hunter Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a standalone `skills/ascendc-precision-hunter/` workflow skill that can orchestrate multi-hypothesis precision and operator-level runtime anomaly localization with persistent session state, isolated workspaces, master recheck, and memory write-back.

**Architecture:** Keep the new capability self-contained inside `skills/ascendc-precision-hunter/`. Put protocol and reference knowledge in `SKILL.md` plus `references/`, deterministic workflow helpers in `scripts/`, reusable prompt/report/schema assets in `assets/`, and CLI-first regression coverage in one focused Python test file under `tests/unit/skills/`. Reuse the existing `memory` skill as the only runtime dependency via thin bridge scripts instead of importing other precision skills.

**Tech Stack:** Python 3, `pytest`, `PyYAML`, standard library `argparse/json/pathlib/subprocess/tempfile/hashlib/shutil`, existing `skills/memory/scripts/*.py`, shell skill structure/content tests

**Spec:** `docs/superpowers/specs/2026-04-13-ascendc-precision-hunter-design.md`

---

## File Map

| File | Action | Responsibility |
|---|---|---|
| `docs/superpowers/plans/2026-04-13-ascendc-precision-hunter.md` | Create | This implementation plan |
| `skills/ascendc-precision-hunter/SKILL.md` | Create | Trigger description, protocol summary, script entrypoints |
| `skills/ascendc-precision-hunter/references/workflow.md` | Create | Full master/subagent workflow and round progression |
| `skills/ascendc-precision-hunter/references/subagent-contract.md` | Create | Child agent input/output schema and hard limits |
| `skills/ascendc-precision-hunter/references/recheck-rules.md` | Create | `confirmed_fixed / confirmed_unblocked / candidate_fixed` decision rules |
| `skills/ascendc-precision-hunter/references/memory-schema.md` | Create | Mapping from diagnosis outcomes to memory `pattern` / `decision` / counter-example updates |
| `skills/ascendc-precision-hunter/references/hypothesis-catalog.md` | Create | Snapshot hypothesis families for numeric mismatch, AIC, hang, timeout, no-output |
| `skills/ascendc-precision-hunter/references/observation-playbook.md` | Create | `PRINTF/printf`, `DumpTensor`, `GetValue/SetValue`, binary-search commenting, early-return guidance |
| `skills/ascendc-precision-hunter/references/escalation-protocol.md` | Create | Stop conditions, non-scope routing, best-effort closeout rules |
| `skills/ascendc-precision-hunter/assets/schemas/state.schema.json` | Create | Documented state payload shape |
| `skills/ascendc-precision-hunter/assets/schemas/hypothesis.schema.json` | Create | Documented hypothesis payload shape |
| `skills/ascendc-precision-hunter/assets/schemas/subagent_report.schema.json` | Create | Documented child report payload shape |
| `skills/ascendc-precision-hunter/assets/templates/subagent_prompt.md.j2` | Create | Rendered prompt body for child agents |
| `skills/ascendc-precision-hunter/assets/templates/session_report.md.j2` | Create | Final session summary template |
| `skills/ascendc-precision-hunter/scripts/state_cli.py` | Create | `init/show/patch/close` state file lifecycle with atomic writes |
| `skills/ascendc-precision-hunter/scripts/workspace_helper.py` | Create | Copy-first isolated workspace preparation and metadata emission |
| `skills/ascendc-precision-hunter/scripts/snapshot_diff.py` | Create | Workspace snapshot hashing and attempt diff summary |
| `skills/ascendc-precision-hunter/scripts/recheck_runner.py` | Create | Clean-workspace recheck orchestration and confidence classification |
| `skills/ascendc-precision-hunter/scripts/memory_bridge.py` | Create | Search/write bridge to the existing `memory` skill |
| `skills/ascendc-precision-hunter/scripts/render_subagent_prompt.py` | Create | Render child prompt text from template + JSON payload |
| `skills/ascendc-precision-hunter/scripts/report_merge.py` | Create | Merge child reports into a master summary and next-step recommendation |
| `tests/unit/skills/test_precision_hunter.py` | Create | CLI-first regression tests for the new skill |

---

### Task 1: Scaffold the skill package, references, schemas, and metadata tests

**Files:**
- Create: `skills/ascendc-precision-hunter/SKILL.md`
- Create: `skills/ascendc-precision-hunter/references/workflow.md`
- Create: `skills/ascendc-precision-hunter/references/subagent-contract.md`
- Create: `skills/ascendc-precision-hunter/references/recheck-rules.md`
- Create: `skills/ascendc-precision-hunter/references/memory-schema.md`
- Create: `skills/ascendc-precision-hunter/references/hypothesis-catalog.md`
- Create: `skills/ascendc-precision-hunter/references/observation-playbook.md`
- Create: `skills/ascendc-precision-hunter/references/escalation-protocol.md`
- Create: `skills/ascendc-precision-hunter/assets/schemas/state.schema.json`
- Create: `skills/ascendc-precision-hunter/assets/schemas/hypothesis.schema.json`
- Create: `skills/ascendc-precision-hunter/assets/schemas/subagent_report.schema.json`
- Create: `skills/ascendc-precision-hunter/assets/templates/subagent_prompt.md.j2`
- Create: `skills/ascendc-precision-hunter/assets/templates/session_report.md.j2`
- Create: `tests/unit/skills/test_precision_hunter.py`

- [ ] **Step 1: Write the failing metadata and layout tests**

```python
from __future__ import annotations

import json
from pathlib import Path

import yaml


REPO_ROOT = Path(__file__).resolve().parents[3]
SKILL_ROOT = REPO_ROOT / "skills" / "ascendc-precision-hunter"


def parse_frontmatter(path: Path) -> tuple[dict, str]:
    text = path.read_text(encoding="utf-8")
    assert text.startswith("---\n"), text
    end_index = text.find("\n---\n", 4)
    assert end_index != -1, text
    return yaml.safe_load(text[4:end_index]), text[end_index + 5 :].lstrip()


def test_precision_hunter_skill_metadata_and_links_exist() -> None:
    frontmatter, body = parse_frontmatter(SKILL_ROOT / "SKILL.md")

    assert frontmatter["name"] == "ascendc-precision-hunter"
    assert "AIC error" in frontmatter["description"]
    assert "DumpTensor" in body
    assert "GetValue/SetValue" in body
    assert "scripts/state_cli.py" in body
    assert "references/observation-playbook.md" in body


def test_precision_hunter_reference_and_asset_files_exist() -> None:
    expected = [
        SKILL_ROOT / "references" / "workflow.md",
        SKILL_ROOT / "references" / "subagent-contract.md",
        SKILL_ROOT / "references" / "recheck-rules.md",
        SKILL_ROOT / "references" / "memory-schema.md",
        SKILL_ROOT / "references" / "hypothesis-catalog.md",
        SKILL_ROOT / "references" / "observation-playbook.md",
        SKILL_ROOT / "references" / "escalation-protocol.md",
        SKILL_ROOT / "assets" / "schemas" / "state.schema.json",
        SKILL_ROOT / "assets" / "schemas" / "hypothesis.schema.json",
        SKILL_ROOT / "assets" / "schemas" / "subagent_report.schema.json",
        SKILL_ROOT / "assets" / "templates" / "subagent_prompt.md.j2",
        SKILL_ROOT / "assets" / "templates" / "session_report.md.j2",
    ]
    missing = [str(path.relative_to(REPO_ROOT)) for path in expected if not path.exists()]
    assert missing == []


def test_precision_hunter_state_schema_declares_symptom_kind() -> None:
    schema = json.loads((SKILL_ROOT / "assets" / "schemas" / "state.schema.json").read_text(encoding="utf-8"))
    assert "symptom_kind" in schema["properties"]
    assert "execution_limits" in schema["properties"]
```

- [ ] **Step 2: Run the focused tests and confirm they fail**

Run: `python3 -m pytest tests/unit/skills/test_precision_hunter.py -q -k "metadata or reference or state_schema"`

Expected: FAIL because `skills/ascendc-precision-hunter/` does not exist yet

- [ ] **Step 3: Create the skill skeleton, references, schemas, and templates**

```markdown
---  
name: ascendc-precision-hunter  
description: Ascend C 精度问题与 operator 级 AIC error / hang / timeout / no-output 定位技能。触发：精度不对、输出全0、尾块错误、卡死、AIC error、需要通过 PRINTF / DumpTensor / GetValue/SetValue 或二分注释定位问题。  
---

# AscendC Precision Hunter

只依赖 `memory` 作为运行时外部依赖。

## 适用场景

- 数值不一致、全 0、尾块错误、固定偏移
- `AIC error`、`hang`、`timeout`、`no-output`
- 需要通过 `PRINTF/printf`、`DumpTensor`、`GetValue/SetValue`、二分注释、early-return 缩小范围

## 工作协议

1. 先用 `scripts/state_cli.py init` 或 `show` 恢复 session
2. 用 `scripts/workspace_helper.py prepare` 为每条 hypothesis 建隔离目录
3. 子 Agent 每次 attempt 后用 `scripts/snapshot_diff.py` 记录改动
4. Master 用 `scripts/recheck_runner.py` 做 clean-workspace 复核
5. 通过 `scripts/memory_bridge.py` 写 `pattern`、`counter-example` 或 `decision`

## 参考

- 完整流程：`references/workflow.md`
- 子 Agent 协议：`references/subagent-contract.md`
- 观测手段：`references/observation-playbook.md`
```

```json
{
  "$schema": "https://json-schema.org/draft/2020-12/schema",
  "type": "object",
  "required": ["schema_version", "session", "symptom_kind", "rounds", "execution_limits"],
  "properties": {
    "schema_version": {"type": "string"},
    "symptom_kind": {
      "type": "string",
      "enum": ["numeric_mismatch", "aic_error", "hang_timeout", "no_output", "mixed"]
    },
    "execution_limits": {
      "type": "object",
      "required": ["hypotheses_per_round", "attempts_per_hypothesis", "next_round_requires_new_evidence"]
    }
  }
}
```

```text
{{system_summary}}

## Hypothesis
- id: {{hypothesis_id}}
- title: {{hypothesis_title}}
- observation_plan: {{observation_plan}}
- attempts_max: {{attempts_max}}

## Required Output
Write {{report_path}} with attempt logs, verdict, and final patch summary.
```

- [ ] **Step 4: Re-run the focused tests**

Run: `python3 -m pytest tests/unit/skills/test_precision_hunter.py -q -k "metadata or reference or state_schema"`

Expected: PASS

- [ ] **Step 5: Commit the scaffold**

```bash
git add \
  skills/ascendc-precision-hunter \
  tests/unit/skills/test_precision_hunter.py \
  docs/superpowers/plans/2026-04-13-ascendc-precision-hunter.md
git commit -m "feat: scaffold ascendc precision hunter skill"
```

---

### Task 2: Implement `state_cli.py` for atomic session state management

**Files:**
- Create: `skills/ascendc-precision-hunter/scripts/state_cli.py`
- Modify: `skills/ascendc-precision-hunter/assets/schemas/state.schema.json`
- Modify: `tests/unit/skills/test_precision_hunter.py`

- [ ] **Step 1: Write the failing `state_cli` tests**

```python
import json
import subprocess
import sys


STATE_CLI = SKILL_ROOT / "scripts" / "state_cli.py"


def run_cli(script: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(script), *args],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )


def run_ok(script: Path, *args: str) -> subprocess.CompletedProcess[str]:
    result = run_cli(script, *args)
    assert result.returncode == 0, f"stdout:\\n{result.stdout}\\nstderr:\\n{result.stderr}"
    return result


def test_state_cli_init_creates_default_state(tmp_path: Path) -> None:
    state_path = tmp_path / "state.json"
    run_ok(
        STATE_CLI,
        "init",
        "--state-path", str(state_path),
        "--op-name", "demo_op",
        "--symptom-kind", "aic_error",
    )

    payload = json.loads(state_path.read_text(encoding="utf-8"))
    assert payload["session"]["op_name"] == "demo_op"
    assert payload["symptom_kind"] == "aic_error"
    assert payload["execution_limits"]["attempts_per_hypothesis"] == 3
    assert payload["rounds"] == []


def test_state_cli_patch_updates_rounds_atomically(tmp_path: Path) -> None:
    state_path = tmp_path / "state.json"
    run_ok(STATE_CLI, "init", "--state-path", str(state_path), "--op-name", "demo_op", "--symptom-kind", "numeric_mismatch")
    patch_path = tmp_path / "patch.json"
    patch_path.write_text(
        json.dumps(
            {
                "memory_hits_used": [{"card_id": "memory/demo", "confidence": 0.8}],
                "rounds": [{"id": 1, "hypotheses": [{"id": "H-1", "title": "tail drift"}]}],
            }
        ),
        encoding="utf-8",
    )

    run_ok(STATE_CLI, "patch", "--state-path", str(state_path), "--patch-path", str(patch_path))

    payload = json.loads(state_path.read_text(encoding="utf-8"))
    assert payload["memory_hits_used"][0]["card_id"] == "memory/demo"
    assert payload["rounds"][0]["hypotheses"][0]["id"] == "H-1"
```

- [ ] **Step 2: Run the focused `state_cli` tests and confirm they fail**

Run: `python3 -m pytest tests/unit/skills/test_precision_hunter.py -q -k "state_cli"`

Expected: FAIL because `skills/ascendc-precision-hunter/scripts/state_cli.py` does not exist yet

- [ ] **Step 3: Implement `init/show/patch/close` with atomic writes**

```python
#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path


DEFAULT_EXECUTION_LIMITS = {
    "hypotheses_per_round": 3,
    "attempts_per_hypothesis": 3,
    "next_round_requires_new_evidence": True,
}


def now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def atomic_write_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, delete=False) as handle:
        json.dump(payload, handle, indent=2, ensure_ascii=False)
        handle.write("\\n")
        temp_name = handle.name
    os.replace(temp_name, path)


def build_initial_state(state_path: Path, op_name: str, symptom_kind: str) -> dict:
    timestamp = now_iso()
    session_id = f"pl-{timestamp.replace(':', '-')}-{op_name}"
    return {
        "schema_version": "1",
        "session": {
            "id": session_id,
            "op_name": op_name,
            "started_at": timestamp,
            "updated_at": timestamp,
            "status": "running",
        },
        "symptom_kind": symptom_kind,
        "symptom_fingerprint": "",
        "memory_hits_used": [],
        "rounds": [],
        "execution_limits": DEFAULT_EXECUTION_LIMITS.copy(),
    }


def merge_patch(base: dict, patch: dict) -> dict:
    merged = dict(base)
    for key, value in patch.items():
        if isinstance(value, dict) and isinstance(merged.get(key), dict):
            merged[key] = merge_patch(merged[key], value)
        else:
            merged[key] = value
    merged["session"]["updated_at"] = now_iso()
    return merged
```

- [ ] **Step 4: Re-run the focused `state_cli` tests**

Run: `python3 -m pytest tests/unit/skills/test_precision_hunter.py -q -k "state_cli"`

Expected: PASS

- [ ] **Step 5: Commit the state management work**

```bash
git add \
  skills/ascendc-precision-hunter/scripts/state_cli.py \
  skills/ascendc-precision-hunter/assets/schemas/state.schema.json \
  tests/unit/skills/test_precision_hunter.py
git commit -m "feat: add precision hunter state cli"
```

---

### Task 3: Implement isolated workspace prep and attempt diffs

**Files:**
- Create: `skills/ascendc-precision-hunter/scripts/workspace_helper.py`
- Create: `skills/ascendc-precision-hunter/scripts/snapshot_diff.py`
- Modify: `tests/unit/skills/test_precision_hunter.py`

- [ ] **Step 1: Write the failing workspace and diff tests**

```python
WORKSPACE_HELPER = SKILL_ROOT / "scripts" / "workspace_helper.py"
SNAPSHOT_DIFF = SKILL_ROOT / "scripts" / "snapshot_diff.py"


def test_workspace_helper_prepare_copies_directory_by_default(tmp_path: Path) -> None:
    source = tmp_path / "source"
    (source / "kernel").mkdir(parents=True)
    (source / "kernel" / "main.asc").write_text("kernel v1\\n", encoding="utf-8")

    result = run_ok(
        WORKSPACE_HELPER,
        "prepare",
        "--source", str(source),
        "--workspace-root", str(tmp_path / "workspaces"),
        "--round-id", "R1",
        "--hypothesis-id", "H1",
    )

    payload = json.loads(result.stdout)
    workspace = Path(payload["workspace"])
    assert payload["mode"] == "copy"
    assert (workspace / "kernel" / "main.asc").read_text(encoding="utf-8") == "kernel v1\\n"


def test_snapshot_diff_reports_changed_files_for_non_git_workspace(tmp_path: Path) -> None:
    workspace = tmp_path / "ws"
    workspace.mkdir()
    target = workspace / "kernel.asc"
    target.write_text("before\\n", encoding="utf-8")

    run_ok(SNAPSHOT_DIFF, "capture", "--workspace", str(workspace), "--label", "before")
    target.write_text("after\\n", encoding="utf-8")
    result = run_ok(SNAPSHOT_DIFF, "diff", "--workspace", str(workspace), "--from-label", "before")

    payload = json.loads(result.stdout)
    assert payload["changed_files"] == ["kernel.asc"]
    assert payload["summary"]["modified"] == 1
```

- [ ] **Step 2: Run the focused workspace tests and confirm they fail**

Run: `python3 -m pytest tests/unit/skills/test_precision_hunter.py -q -k "workspace_helper or snapshot_diff"`

Expected: FAIL because both scripts are missing

- [ ] **Step 3: Implement copy-first workspace prep and hash-based diffing**

```python
# skills/ascendc-precision-hunter/scripts/workspace_helper.py
def choose_mode(source: Path, prefer_worktree: bool) -> str:
    if not prefer_worktree:
        return "copy"
    git_dir = source / ".git"
    return "git_worktree" if git_dir.exists() else "copy"


def prepare_workspace(source: Path, workspace_root: Path, round_id: str, hypothesis_id: str) -> dict[str, str]:
    target = workspace_root / f"{round_id}_{hypothesis_id}"
    if target.exists():
        shutil.rmtree(target)
    shutil.copytree(source, target)
    return {"workspace": str(target), "mode": "copy", "source": str(source)}
```

```python
# skills/ascendc-precision-hunter/scripts/snapshot_diff.py
def snapshot_workspace(workspace: Path) -> dict[str, str]:
    digest_map: dict[str, str] = {}
    for path in sorted(workspace.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(workspace).as_posix()
        digest_map[rel] = hashlib.sha256(path.read_bytes()).hexdigest()
    return digest_map


def summarize_diff(before: dict[str, str], after: dict[str, str]) -> dict[str, object]:
    changed = sorted(path for path, digest in after.items() if before.get(path) != digest)
    added = sorted(path for path in after if path not in before)
    removed = sorted(path for path in before if path not in after)
    return {
        "changed_files": changed,
        "summary": {"modified": len(changed), "added": len(added), "removed": len(removed)},
    }
```

- [ ] **Step 4: Re-run the focused workspace tests**

Run: `python3 -m pytest tests/unit/skills/test_precision_hunter.py -q -k "workspace_helper or snapshot_diff"`

Expected: PASS

- [ ] **Step 5: Commit the workspace utilities**

```bash
git add \
  skills/ascendc-precision-hunter/scripts/workspace_helper.py \
  skills/ascendc-precision-hunter/scripts/snapshot_diff.py \
  tests/unit/skills/test_precision_hunter.py
git commit -m "feat: add precision hunter workspace tools"
```

---

### Task 4: Implement `recheck_runner.py` and confidence classification

**Files:**
- Create: `skills/ascendc-precision-hunter/scripts/recheck_runner.py`
- Modify: `skills/ascendc-precision-hunter/references/recheck-rules.md`
- Modify: `tests/unit/skills/test_precision_hunter.py`

- [ ] **Step 1: Write the failing recheck tests**

```python
RECHECK_RUNNER = SKILL_ROOT / "scripts" / "recheck_runner.py"


def write_fake_operator_project(root: Path, *, run_mode: str, with_verify: bool) -> None:
    root.mkdir(parents=True, exist_ok=True)
    (root / "build.sh").write_text("#!/usr/bin/env bash\nmkdir -p build\nexit 0\n", encoding="utf-8")
    (root / "run.sh").write_text(
        "#!/usr/bin/env bash\n"
        "mkdir -p output\n"
        f"mode={run_mode}\n"
        "if [ \"$mode\" = timeout ]; then sleep 2; exit 0; fi\n"
        "if [ \"$mode\" = aic_error ]; then echo \"AIC error\" >&2; exit 1; fi\n"
        "printf 'ok' > output/result.txt\n",
        encoding="utf-8",
    )
    if with_verify:
        (root / "verify.py").write_text(
            "from pathlib import Path\n"
            "path = Path('output/result.txt')\n"
            "print('PASS' if path.exists() else 'FAIL')\n",
            encoding="utf-8",
        )


def test_recheck_runner_returns_confirmed_fixed_for_numeric_case(tmp_path: Path) -> None:
    project = tmp_path / "project"
    write_fake_operator_project(project, run_mode="ok", with_verify=True)
    result = run_ok(
        RECHECK_RUNNER,
        "--workspace", str(project),
        "--symptom-kind", "numeric_mismatch",
        "--build-cmd", "bash build.sh",
        "--run-cmd", "bash run.sh",
        "--verify-cmd", "python3 verify.py",
        "--required-output", "output/result.txt",
    )
    payload = json.loads(result.stdout)
    assert payload["confidence"] == "confirmed_fixed"
    assert payload["status"] == "pass"


def test_recheck_runner_returns_confirmed_unblocked_for_runtime_case_without_verify(tmp_path: Path) -> None:
    project = tmp_path / "project"
    write_fake_operator_project(project, run_mode="ok", with_verify=False)
    result = run_ok(
        RECHECK_RUNNER,
        "--workspace", str(project),
        "--symptom-kind", "hang_timeout",
        "--build-cmd", "bash build.sh",
        "--run-cmd", "bash run.sh",
        "--required-output", "output/result.txt",
    )
    payload = json.loads(result.stdout)
    assert payload["confidence"] == "confirmed_unblocked"
    assert payload["status"] == "pass"


def test_recheck_runner_marks_fail_for_runtime_error(tmp_path: Path) -> None:
    project = tmp_path / "project"
    write_fake_operator_project(project, run_mode="aic_error", with_verify=False)
    result = run_cli(
        RECHECK_RUNNER,
        "--workspace", str(project),
        "--symptom-kind", "aic_error",
        "--build-cmd", "bash build.sh",
        "--run-cmd", "bash run.sh",
        "--required-output", "output/result.txt",
    )
    payload = json.loads(result.stdout)
    assert payload["status"] == "fail"
    assert payload["runtime_symptom"] == "aic_error"
```

- [ ] **Step 2: Run the focused recheck tests and confirm they fail**

Run: `python3 -m pytest tests/unit/skills/test_precision_hunter.py -q -k "recheck_runner"`

Expected: FAIL because `skills/ascendc-precision-hunter/scripts/recheck_runner.py` does not exist yet

- [ ] **Step 3: Implement command execution, output checks, and confidence rules**

```python
RUNTIME_LIKE = {"aic_error", "hang_timeout", "no_output", "mixed"}
AIC_KEYWORDS = ("AIC error", "aicerror", "core exception")


def run_command(command: str, cwd: Path, timeout_seconds: int) -> dict[str, object]:
    result = subprocess.run(
        command,
        cwd=cwd,
        shell=True,
        capture_output=True,
        text=True,
        check=False,
        timeout=timeout_seconds,
    )
    combined = f"{result.stdout}\n{result.stderr}"
    runtime_symptom = ""
    if result.returncode != 0 and any(keyword.lower() in combined.lower() for keyword in AIC_KEYWORDS):
        runtime_symptom = "aic_error"
    return {
        "returncode": result.returncode,
        "stdout": result.stdout,
        "stderr": result.stderr,
        "runtime_symptom": runtime_symptom,
    }


def classify_confidence(symptom_kind: str, run_ok: bool, verify_ok: bool | None) -> str:
    if not run_ok:
        return "candidate_fixed"
    if verify_ok is True:
        return "confirmed_fixed"
    if symptom_kind in RUNTIME_LIKE and verify_ok is None:
        return "confirmed_unblocked"
    return "candidate_fixed"
```

- [ ] **Step 4: Re-run the focused recheck tests**

Run: `python3 -m pytest tests/unit/skills/test_precision_hunter.py -q -k "recheck_runner"`

Expected: PASS

- [ ] **Step 5: Commit the recheck harness**

```bash
git add \
  skills/ascendc-precision-hunter/scripts/recheck_runner.py \
  skills/ascendc-precision-hunter/references/recheck-rules.md \
  tests/unit/skills/test_precision_hunter.py
git commit -m "feat: add precision hunter recheck runner"
```

---

### Task 5: Implement `memory_bridge.py` on top of the existing memory skill

**Files:**
- Create: `skills/ascendc-precision-hunter/scripts/memory_bridge.py`
- Modify: `skills/ascendc-precision-hunter/references/memory-schema.md`
- Modify: `tests/unit/skills/test_precision_hunter.py`

- [ ] **Step 1: Write the failing memory bridge tests**

```python
MEMORY_BRIDGE = SKILL_ROOT / "scripts" / "memory_bridge.py"


def test_memory_bridge_write_pattern_creates_anchor_and_pattern_entry(tmp_path: Path) -> None:
    project_root = tmp_path / "project"
    result = run_ok(
        MEMORY_BRIDGE,
        "write-pattern",
        "--project-root", str(project_root),
        "--op-name", "demo_op",
        "--symptom-kind", "hang_timeout",
        "--fingerprint", "fp-demo-1",
        "--title", "Binary search isolated hang to tail loop",
        "--root-cause", "tail loop bound uses tile count instead of valid count",
        "--fix-summary", "guard tail path with validCount",
        "--session", "sess-demo",
        "--evidence", "output/demo/recheck_report.json",
    )

    created = Path(result.stdout.strip().splitlines()[-1])
    assert created.exists()
    assert "experience/patterns" in created.as_posix()
    anchor = project_root / "memory" / "core" / "concepts" / "precision-hunter-workflow.md"
    assert anchor.exists()


def test_memory_bridge_append_counter_example_updates_existing_pattern(tmp_path: Path) -> None:
    project_root = tmp_path / "project"
    created = Path(
        run_ok(
            MEMORY_BRIDGE,
            "write-pattern",
            "--project-root", str(project_root),
            "--op-name", "demo_op",
            "--symptom-kind", "numeric_mismatch",
            "--fingerprint", "fp-demo-2",
            "--title", "Tail padding mismatch",
            "--root-cause", "tail copy path skipped padding cleanup",
            "--fix-summary", "switch to DataCopyPad",
            "--session", "sess-demo",
            "--evidence", "output/demo/recheck_report.json",
        ).stdout.strip().splitlines()[-1]
    )

    run_ok(
        MEMORY_BRIDGE,
        "append-counter-example",
        "--entry-path", str(created),
        "--session", "sess-demo-2",
        "--summary", "memory-suggested fix failed on K=95 tail case",
        "--evidence", "output/demo/counter_example.json",
    )

    body = created.read_text(encoding="utf-8")
    assert "## Counter Examples" in body
    assert "K=95 tail case" in body


def test_memory_bridge_write_open_question_creates_decision_entry(tmp_path: Path) -> None:
    project_root = tmp_path / "project"
    created = Path(
        run_ok(
            MEMORY_BRIDGE,
            "write-open-question",
            "--project-root", str(project_root),
            "--op-name", "demo_op",
            "--symptom-kind", "mixed",
            "--fingerprint", "fp-demo-3",
            "--title", "Open Question: mixed runtime and numeric drift",
            "--session", "sess-demo",
            "--evidence", "output/demo/session_report.md",
        ).stdout.strip().splitlines()[-1]
    )
    assert "experience/decisions" in created.as_posix()
```

- [ ] **Step 2: Run the focused memory bridge tests and confirm they fail**

Run: `python3 -m pytest tests/unit/skills/test_precision_hunter.py -q -k "memory_bridge"`

Expected: FAIL because `skills/ascendc-precision-hunter/scripts/memory_bridge.py` does not exist yet

- [ ] **Step 3: Implement search/write flows using the existing `memory` skill scripts**

```python
REPO_ROOT = Path(__file__).resolve().parents[3]
MEMORY_ROOT = REPO_ROOT / "skills" / "memory"
MEMORY_INIT = MEMORY_ROOT / "scripts" / "memory_init.py"
MEMORY_NEW = MEMORY_ROOT / "scripts" / "memory_new.py"
ANCHOR_TITLE = "Precision Hunter Workflow"
ANCHOR_SOURCE = "docs/superpowers/specs/2026-04-13-ascendc-precision-hunter-design.md"
ANCHOR_ID = "core/concepts/precision-hunter-workflow"


def ensure_anchor(project_root: Path, session: str) -> Path:
    subprocess.run([sys.executable, str(MEMORY_INIT), "--project-root", str(project_root)], check=True)
    anchor_path = project_root / "memory" / "core" / "concepts" / "precision-hunter-workflow.md"
    if anchor_path.exists():
        return anchor_path
    subprocess.run(
        [
            sys.executable,
            str(MEMORY_NEW),
            "--memory-root", str(project_root / "memory"),
            "--layer", "core",
            "--type", "concept",
            "--title", ANCHOR_TITLE,
            "--source", ANCHOR_SOURCE,
            "--provenance-by", "agent",
            "--agent-name", "precision-hunter",
            "--session", session,
        ],
        check=True,
    )
    return anchor_path


def write_pattern_entry(project_root: Path, args: argparse.Namespace) -> Path:
    ensure_anchor(project_root, args.session)
    result = subprocess.run(
        [
            sys.executable,
            str(MEMORY_NEW),
            "--memory-root", str(project_root / "memory"),
            "--layer", "experience",
            "--type", "pattern",
            "--title", args.title,
            "--refs", ANCHOR_ID,
            "--provenance-by", "agent",
            "--agent-name", "precision-hunter",
            "--session", args.session,
            "--confidence", "high",
            "--evidence", args.evidence,
            "--tags", f"op:{args.op_name},symptom:{args.symptom_kind},fingerprint:{args.fingerprint}",
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    return Path(result.stdout.strip().splitlines()[-1])
```

- [ ] **Step 4: Re-run the focused memory bridge tests**

Run: `python3 -m pytest tests/unit/skills/test_precision_hunter.py -q -k "memory_bridge"`

Expected: PASS

- [ ] **Step 5: Commit the memory bridge**

```bash
git add \
  skills/ascendc-precision-hunter/scripts/memory_bridge.py \
  skills/ascendc-precision-hunter/references/memory-schema.md \
  tests/unit/skills/test_precision_hunter.py
git commit -m "feat: add precision hunter memory bridge"
```

---

### Task 6: Implement prompt rendering, report merging, and full skill validation

**Files:**
- Create: `skills/ascendc-precision-hunter/scripts/render_subagent_prompt.py`
- Create: `skills/ascendc-precision-hunter/scripts/report_merge.py`
- Modify: `skills/ascendc-precision-hunter/assets/templates/subagent_prompt.md.j2`
- Modify: `skills/ascendc-precision-hunter/assets/templates/session_report.md.j2`
- Modify: `skills/ascendc-precision-hunter/references/workflow.md`
- Modify: `skills/ascendc-precision-hunter/references/subagent-contract.md`
- Modify: `skills/ascendc-precision-hunter/references/observation-playbook.md`
- Modify: `tests/unit/skills/test_precision_hunter.py`

- [ ] **Step 1: Write the failing render/merge/integration tests**

```python
RENDER_PROMPT = SKILL_ROOT / "scripts" / "render_subagent_prompt.py"
REPORT_MERGE = SKILL_ROOT / "scripts" / "report_merge.py"


def test_render_subagent_prompt_includes_observation_plan_and_attempt_limit(tmp_path: Path) -> None:
    payload_path = tmp_path / "payload.json"
    payload_path.write_text(
        json.dumps(
            {
                "system_summary": "Investigate demo_op",
                "hypothesis_id": "H1",
                "hypothesis_title": "Tail loop hang",
                "observation_plan": "First PRINTF loop bounds, then early-return at tail branch.",
                "attempts_max": 3,
                "report_path": "output/session/R1H1/report.json",
            }
        ),
        encoding="utf-8",
    )

    result = run_ok(RENDER_PROMPT, "--template", str(SKILL_ROOT / "assets" / "templates" / "subagent_prompt.md.j2"), "--payload", str(payload_path))
    text = result.stdout
    assert "Tail loop hang" in text
    assert "early-return" in text
    assert "attempts_max: 3" in text


def test_report_merge_prefers_confirmed_over_candidate_and_keeps_refuted(tmp_path: Path) -> None:
    reports_path = tmp_path / "reports.json"
    reports_path.write_text(
        json.dumps(
            {
                "reports": [
                    {"hypothesis_id": "H1", "verdict": "candidate_fixed", "summary": "run passed"},
                    {"hypothesis_id": "H2", "verdict": "refuted", "summary": "PRINTF disproved"},
                    {"hypothesis_id": "H3", "verdict": "confirmed_unblocked", "summary": "hang removed"},
                ]
            }
        ),
        encoding="utf-8",
    )

    result = run_ok(REPORT_MERGE, "--reports", str(reports_path))
    payload = json.loads(result.stdout)
    assert payload["best_verdict"] == "confirmed_unblocked"
    assert payload["refuted_ids"] == ["H2"]
    assert payload["recommended_next_action"] == "master_recheck_complete"


def test_precision_hunter_cli_smoke_flow(tmp_path: Path) -> None:
    source = tmp_path / "target"
    write_fake_operator_project(source, run_mode="ok", with_verify=True)
    state_path = tmp_path / "output" / "session" / "state.json"

    run_ok(STATE_CLI, "init", "--state-path", str(state_path), "--op-name", "demo_op", "--symptom-kind", "numeric_mismatch")
    prepare = json.loads(
        run_ok(
            WORKSPACE_HELPER,
            "prepare",
            "--source", str(source),
            "--workspace-root", str(tmp_path / "workspaces"),
            "--round-id", "R1",
            "--hypothesis-id", "H1",
        ).stdout
    )
    workspace = Path(prepare["workspace"])
    report = json.loads(
        run_ok(
            RECHECK_RUNNER,
            "--workspace", str(workspace),
            "--symptom-kind", "numeric_mismatch",
            "--build-cmd", "bash build.sh",
            "--run-cmd", "bash run.sh",
            "--verify-cmd", "python3 verify.py",
            "--required-output", "output/result.txt",
        ).stdout
    )
    assert report["confidence"] == "confirmed_fixed"
```

- [ ] **Step 2: Run the focused render/merge/integration tests and confirm they fail**

Run: `python3 -m pytest tests/unit/skills/test_precision_hunter.py -q -k "render_subagent_prompt or report_merge or smoke_flow"`

Expected: FAIL because `render_subagent_prompt.py` and `report_merge.py` do not exist yet

- [ ] **Step 3: Implement prompt rendering and report merging without adding new dependencies**

```python
# skills/ascendc-precision-hunter/scripts/render_subagent_prompt.py
def render_template(template_text: str, payload: dict[str, object]) -> str:
    rendered = template_text
    for key, value in payload.items():
        rendered = rendered.replace("{{" + key + "}}", str(value))
    return rendered
```

```python
# skills/ascendc-precision-hunter/scripts/report_merge.py
VERDICT_ORDER = {
    "confirmed_fixed": 3,
    "confirmed_unblocked": 2,
    "candidate_fixed": 1,
    "inconclusive": 0,
    "refuted": -1,
}


def choose_best(reports: list[dict[str, object]]) -> dict[str, object]:
    best = max(reports, key=lambda item: VERDICT_ORDER.get(str(item.get("verdict")), -99))
    refuted = [str(item["hypothesis_id"]) for item in reports if item.get("verdict") == "refuted"]
    return {
        "best_verdict": best["verdict"],
        "best_hypothesis_id": best["hypothesis_id"],
        "refuted_ids": refuted,
        "recommended_next_action": "master_recheck_complete" if VERDICT_ORDER[best["verdict"]] >= 1 else "next_round_or_close",
    }
```

- [ ] **Step 4: Re-run all diagnosis Python tests**

Run: `python3 -m pytest tests/unit/skills/test_precision_hunter.py -q`

Expected: PASS

- [ ] **Step 5: Run repository skill validation and confirm the new skill passes**

Run: `bash tests/unit/skills/test-structure.sh`

Expected: PASS with the new skill included in the discovered skill count

Run: `bash tests/unit/skills/test-content.sh`

Expected: PASS with `ascendc-precision-hunter` satisfying name/description trigger checks

- [ ] **Step 6: Commit the final orchestration utilities and docs**

```bash
git add \
  skills/ascendc-precision-hunter \
  tests/unit/skills/test_precision_hunter.py
git commit -m "feat: complete ascendc precision hunter skill"
```

---

## Self-Review

- **Spec coverage check:** The plan covers session state, isolated workspaces, child attempt diffs, runtime-aware recheck, memory write-back, observation methods, and end-to-end smoke validation. The only deliberate interpretation is mapping optional `open_question` writes to `memory` experience `decision` entries because the current `memory` skill already supports `decision` but not a dedicated `open_question` type.
- **Placeholder scan:** No `TODO`/`TBD` markers remain. Every task names exact files, commands, and expected results.
- **Type consistency:** The plan consistently uses `confirmed_fixed`, `confirmed_unblocked`, `candidate_fixed`, `numeric_mismatch`, `aic_error`, `hang_timeout`, `no_output`, `mixed`, and `execution_limits`.

---

Plan complete and saved to `docs/superpowers/plans/2026-04-13-ascendc-precision-hunter.md`. Two execution options:

**1. Subagent-Driven (recommended)** - I dispatch a fresh subagent per task, review between tasks, fast iteration

**2. Inline Execution** - Execute tasks in this session using executing-plans, batch execution with checkpoints

**Which approach?**
