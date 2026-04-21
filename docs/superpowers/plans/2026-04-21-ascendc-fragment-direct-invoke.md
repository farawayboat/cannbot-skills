# AscendC Fragment Direct Invoke Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a reusable `ascendc-fragment-direct-invoke` skill that generates a fragment-level direct-invoke scaffold which can immediately plug into `ascendc-remote-exec` for local and remote build/run/verify.

**Architecture:** Add a new standalone skill under `skills/ascendc-fragment-direct-invoke/` with Jinja-style scaffold templates and a Python generator script. The generator will emit a standard fragment harness (`build.sh`, `CMakeLists.txt`, `main.cpp`, kernel source, `gen_data.py`, `verify_result.py`, manifests, cases, input/output dirs), and `ascendc-remote-exec` will gain a generic `fragment_direct_invoke` profile that can run the generated scaffold without project-specific wrappers.

**Tech Stack:** Markdown skills, Jinja-style text templates, Python 3 generator script, existing `ascendc-remote-exec` script layer, pytest in `tests/unit/skills/` and `tests/fusion_ops/`

---

### Task 1: Add Red Tests for the New Skill Surface

**Files:**
- Create: `tests/unit/skills/test_fragment_direct_invoke.py`
- Create: `tests/fusion_ops/test_fragment_direct_invoke_generator.py`

- [ ] **Step 1: Write the failing skill-structure tests**

Create `tests/unit/skills/test_fragment_direct_invoke.py` with these tests:

```python
from __future__ import annotations

import json
from pathlib import Path

import yaml


REPO_ROOT = Path(__file__).resolve().parents[3]
SKILL_ROOT = REPO_ROOT / "skills" / "ascendc-fragment-direct-invoke"


def parse_frontmatter(path: Path) -> tuple[dict, str]:
    text = path.read_text(encoding="utf-8")
    assert text.startswith("---\n"), text
    end_index = text.find("\n---\n", 4)
    assert end_index != -1, text
    return yaml.safe_load(text[4:end_index]), text[end_index + 5 :].lstrip()


def test_fragment_direct_invoke_skill_metadata_and_links_exist() -> None:
    frontmatter, body = parse_frontmatter(SKILL_ROOT / "SKILL.md")
    assert frontmatter["name"] == "ascendc-fragment-direct-invoke"
    assert "fragment" in frontmatter["description"].lower()
    assert "direct invoke" in body.lower()
    assert "ascendc-remote-exec" in body
    assert "existing-fragment" in body
    assert "synthetic-fragment" in body


def test_fragment_direct_invoke_reference_and_template_files_exist() -> None:
    expected = [
        SKILL_ROOT / "references" / "workflow.md",
        SKILL_ROOT / "references" / "manifest-schema.md",
        SKILL_ROOT / "references" / "case-contract-note.md",
        SKILL_ROOT / "scripts" / "generate_fragment_scaffold.py",
        SKILL_ROOT / "assets" / "templates" / "CMakeLists.txt.j2",
        SKILL_ROOT / "assets" / "templates" / "build.sh.j2",
        SKILL_ROOT / "assets" / "templates" / "main.cpp.j2",
        SKILL_ROOT / "assets" / "templates" / "kernel.cpp.j2",
        SKILL_ROOT / "assets" / "templates" / "kernel.asc.j2",
        SKILL_ROOT / "assets" / "templates" / "data_utils.h.j2",
        SKILL_ROOT / "assets" / "templates" / "gen_data.py.j2",
        SKILL_ROOT / "assets" / "templates" / "verify_result.py.j2",
        SKILL_ROOT / "assets" / "templates" / "validation_report.md.j2",
        SKILL_ROOT / "assets" / "templates" / "unit_manifest.json.j2",
        SKILL_ROOT / "assets" / "templates" / "case_registry.json.j2",
        SKILL_ROOT / "assets" / "templates" / "cases" / "smoke.json.j2",
        SKILL_ROOT / "assets" / "templates" / "cases" / "target.json.j2",
    ]
    missing = [str(path.relative_to(REPO_ROOT)) for path in expected if not path.exists()]
    assert missing == []
```

- [ ] **Step 2: Write the failing generator/profile tests**

Create `tests/fusion_ops/test_fragment_direct_invoke_generator.py` with these tests:

```python
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[2]
GENERATOR = REPO_ROOT / "skills/ascendc-fragment-direct-invoke/scripts/generate_fragment_scaffold.py"
REMOTE_PROFILE = REPO_ROOT / "skills/ascendc-remote-exec/scripts/profiles/fragment_direct_invoke.py"


def run_ok(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, *args],
        cwd=str(REPO_ROOT),
        text=True,
        capture_output=True,
        check=True,
    )


def test_generator_emits_split_kernel_scaffold(tmp_path: Path) -> None:
    out_dir = tmp_path / "generated"
    result = run_ok(
        str(GENERATOR),
        "--output-root",
        str(out_dir),
        "--op-name",
        "demo_op",
        "--fragment-name",
        "compute_demo",
        "--fragment-kind",
        "existing-fragment",
        "--kernel-style",
        "split-main-kernel",
        "--inputs",
        "x:float32:ND",
        "--outputs",
        "y:float32:ND",
        "--smoke-case",
        json.dumps({"case_id": "smoke", "shape": {"bs": 8, "d": 128}, "seed": 13}),
        "--target-case",
        json.dumps({"case_id": "target", "shape": {"bs": 3079, "d": 4096}, "seed": 43}),
    )

    fragment_root = Path(result.stdout.strip().splitlines()[-1])
    assert fragment_root.exists()
    assert (fragment_root / "CMakeLists.txt").exists()
    assert (fragment_root / "build.sh").exists()
    assert (fragment_root / "main.cpp").exists()
    assert (fragment_root / "compute_demo_kernel.cpp").exists()
    assert (fragment_root / "scripts" / "gen_data.py").exists()
    assert (fragment_root / "scripts" / "verify_result.py").exists()
    assert (fragment_root / "cases" / "smoke.json").exists()
    assert (fragment_root / "cases" / "target.json").exists()
    manifest = json.loads((fragment_root / "unit_manifest.json").read_text(encoding="utf-8"))
    assert manifest["op_name"] == "demo_op"
    assert manifest["fragment_name"] == "compute_demo"
    assert manifest["kernel_style"] == "split-main-kernel"


def test_generator_emits_asc_scaffold(tmp_path: Path) -> None:
    out_dir = tmp_path / "generated"
    result = run_ok(
        str(GENERATOR),
        "--output-root",
        str(out_dir),
        "--op-name",
        "demo_op",
        "--fragment-name",
        "copy_demo",
        "--fragment-kind",
        "synthetic-fragment",
        "--kernel-style",
        "asc-single-file",
        "--inputs",
        "x:float16:ND",
        "--outputs",
        "y:float16:ND",
        "--smoke-case",
        json.dumps({"case_id": "smoke", "shape": {"n": 16}, "seed": 7}),
        "--target-case",
        json.dumps({"case_id": "target", "shape": {"n": 3079}, "seed": 11}),
    )

    fragment_root = Path(result.stdout.strip().splitlines()[-1])
    assert (fragment_root / "copy_demo.asc").exists()
    assert not (fragment_root / "copy_demo_kernel.cpp").exists()


def test_remote_profile_exists_and_declares_fragment_target_kind() -> None:
    text = REMOTE_PROFILE.read_text(encoding="utf-8")
    assert "fragment_direct_invoke" in text
    assert "fragment" in text
    assert "case_registry.json" in text
```

- [ ] **Step 3: Run tests to verify they fail**

Run:

```bash
python3 -m pytest -q \
  tests/unit/skills/test_fragment_direct_invoke.py \
  tests/fusion_ops/test_fragment_direct_invoke_generator.py
```

Expected: FAIL because the skill, templates, generator, and remote profile do not exist yet.

- [ ] **Step 4: Commit the red tests**

```bash
git add \
  tests/unit/skills/test_fragment_direct_invoke.py \
  tests/fusion_ops/test_fragment_direct_invoke_generator.py
git commit -m "test: add fragment direct invoke scaffold coverage"
```

---

### Task 2: Create the Skill Skeleton and Reference Notes

**Files:**
- Create: `skills/ascendc-fragment-direct-invoke/SKILL.md`
- Create: `skills/ascendc-fragment-direct-invoke/references/workflow.md`
- Create: `skills/ascendc-fragment-direct-invoke/references/manifest-schema.md`
- Create: `skills/ascendc-fragment-direct-invoke/references/case-contract-note.md`
- Modify: `tests/unit/skills/test_fragment_direct_invoke.py`

- [ ] **Step 1: Write `SKILL.md`**

Create `skills/ascendc-fragment-direct-invoke/SKILL.md` with this structure:

```markdown
---
name: ascendc-fragment-direct-invoke
description: Use when an AscendC operator needs a fragment-level direct-invoke scaffold that can be generated quickly and run through shared remote build/run/verify.
---

# AscendC Fragment Direct Invoke

Use this skill to bootstrap a direct-invoke scaffold for one operator fragment.
It is the execution companion for decomposition-first precision hunts, not a replacement for `ascendc-precision-hunter`.

## When to Use

- whole-op assembly is not ready
- a fragment or synthetic fragment needs its own build/run/verify loop
- the generated scaffold must plug into `ascendc-remote-exec`

## Input Model

- `op_name`
- `fragment_name`
- `fragment_kind`: `existing-fragment` or `synthetic-fragment`
- `kernel_style`: `asc-single-file` or `split-main-kernel`
- `inputs`
- `outputs`
- `smoke_case`
- `target_case`

## Output Contract

The generated scaffold must include:

- `CMakeLists.txt`
- `build.sh`
- `main.cpp`
- `<fragment>_kernel.cpp` or `<fragment>.asc`
- `scripts/gen_data.py`
- `scripts/verify_result.py`
- `cases/smoke.json`
- `cases/target.json`
- `unit_manifest.json`
- `case_registry.json`

## Integration

- `ascendc-precision-hunter` decides when to route here
- `ascendc-remote-exec` runs the generated scaffold remotely
```

- [ ] **Step 2: Write `workflow.md`**

Create `skills/ascendc-fragment-direct-invoke/references/workflow.md` with this content:

```markdown
# Workflow

1. Identify the fragment boundary.
2. Declare `fragment_kind` and `kernel_style`.
3. Declare `inputs`, `outputs`, `smoke_case`, and `target_case`.
4. Generate the scaffold with `scripts/generate_fragment_scaffold.py`.
5. Verify the scaffold layout locally.
6. Run local `gen_data.py`.
7. Run local `verify_result.py` against a stub or real binary.
8. Hand off the generated fragment to `ascendc-remote-exec`.

This workflow is scaffold-first. It does not perform assembly and it does not replace decomposition-first diagnosis.
```

- [ ] **Step 3: Write `manifest-schema.md` and `case-contract-note.md`**

Create `skills/ascendc-fragment-direct-invoke/references/manifest-schema.md`:

```markdown
# Manifest Schema

`unit_manifest.json` must contain:

- `op_name`
- `fragment_name`
- `fragment_kind`
- `kernel_style`
- `inputs`
- `outputs`
- `source_units`
- `remote_exec_profile`

`case_registry.json` must contain:

- `default_smoke_case`
- `default_target_case`
- `cases`
```

Create `skills/ascendc-fragment-direct-invoke/references/case-contract-note.md`:

```markdown
# Case Contract Note

Every generated fragment must have at least:

- one `smoke` case
- one `target` case

Each case file must declare:

- `case_id`
- shape parameters
- `seed`
- `dtype`
- `layout`
- `tolerances`

`scripts/gen_data.py` must read cases from the generated case files rather than hard-coding a private case map.
```

- [ ] **Step 4: Run the skill-structure tests**

Run:

```bash
python3 -m pytest -q tests/unit/skills/test_fragment_direct_invoke.py
```

Expected: PASS for the new skill structure tests, while generator/profile tests still fail.

- [ ] **Step 5: Commit**

```bash
git add skills/ascendc-fragment-direct-invoke tests/unit/skills/test_fragment_direct_invoke.py
git commit -m "docs: add fragment direct invoke skill skeleton"
```

---

### Task 3: Add Templates and the Generator Script

**Files:**
- Create: `skills/ascendc-fragment-direct-invoke/scripts/generate_fragment_scaffold.py`
- Create: `skills/ascendc-fragment-direct-invoke/assets/templates/CMakeLists.txt.j2`
- Create: `skills/ascendc-fragment-direct-invoke/assets/templates/build.sh.j2`
- Create: `skills/ascendc-fragment-direct-invoke/assets/templates/main.cpp.j2`
- Create: `skills/ascendc-fragment-direct-invoke/assets/templates/kernel.cpp.j2`
- Create: `skills/ascendc-fragment-direct-invoke/assets/templates/kernel.asc.j2`
- Create: `skills/ascendc-fragment-direct-invoke/assets/templates/data_utils.h.j2`
- Create: `skills/ascendc-fragment-direct-invoke/assets/templates/gen_data.py.j2`
- Create: `skills/ascendc-fragment-direct-invoke/assets/templates/verify_result.py.j2`
- Create: `skills/ascendc-fragment-direct-invoke/assets/templates/validation_report.md.j2`
- Create: `skills/ascendc-fragment-direct-invoke/assets/templates/unit_manifest.json.j2`
- Create: `skills/ascendc-fragment-direct-invoke/assets/templates/case_registry.json.j2`
- Create: `skills/ascendc-fragment-direct-invoke/assets/templates/cases/smoke.json.j2`
- Create: `skills/ascendc-fragment-direct-invoke/assets/templates/cases/target.json.j2`
- Modify: `tests/fusion_ops/test_fragment_direct_invoke_generator.py`

- [ ] **Step 1: Implement the generator CLI**

Create `skills/ascendc-fragment-direct-invoke/scripts/generate_fragment_scaffold.py` with this skeleton:

```python
#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
from pathlib import Path


def parse_tensor(spec: str) -> dict[str, str]:
    name, dtype, layout = spec.split(":", 2)
    return {"name": name, "dtype": dtype, "layout": layout}


def render_text(template_path: Path, context: dict[str, object]) -> str:
    text = template_path.read_text(encoding="utf-8")
    for key, value in context.items():
        text = text.replace(f"{{{{ {key} }}}}", json.dumps(value) if isinstance(value, (dict, list)) else str(value))
    return text


def write_file(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate a fragment direct-invoke scaffold")
    parser.add_argument("--output-root", required=True)
    parser.add_argument("--op-name", required=True)
    parser.add_argument("--fragment-name", required=True)
    parser.add_argument("--fragment-kind", choices=("existing-fragment", "synthetic-fragment"), required=True)
    parser.add_argument("--kernel-style", choices=("asc-single-file", "split-main-kernel"), required=True)
    parser.add_argument("--inputs", action="append", default=[], required=True)
    parser.add_argument("--outputs", action="append", default=[], required=True)
    parser.add_argument("--smoke-case", required=True)
    parser.add_argument("--target-case", required=True)
    args = parser.parse_args()

    skill_root = Path(__file__).resolve().parents[1]
    templates_root = skill_root / "assets" / "templates"
    fragment_root = Path(args.output_root) / args.fragment_name
    context = {
        "op_name": args.op_name,
        "fragment_name": args.fragment_name,
        "fragment_kind": args.fragment_kind,
        "kernel_style": args.kernel_style,
        "inputs": [parse_tensor(item) for item in args.inputs],
        "outputs": [parse_tensor(item) for item in args.outputs],
        "smoke_case": json.loads(args.smoke_case),
        "target_case": json.loads(args.target_case),
        "kernel_filename": f"{args.fragment_name}_kernel.cpp",
        "asc_filename": f"{args.fragment_name}.asc",
    }

    # Write shared files here
    print(fragment_root)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
```

- [ ] **Step 2: Add minimal templates**

Use these minimal template bodies:

`CMakeLists.txt.j2`
```cmake
cmake_minimum_required(VERSION 3.16)
project({{ fragment_name }} LANGUAGES CXX)

add_executable({{ fragment_name }} main.cpp)
```

`build.sh.j2`
```bash
#!/usr/bin/env bash
set -euo pipefail
rm -rf build
mkdir -p build
cd build
cmake ..
cmake --build . -j4
```

`main.cpp.j2`
```cpp
#include <iostream>

int main() {
    std::cout << "{{ fragment_name }}" << std::endl;
    return 0;
}
```

`kernel.cpp.j2`
```cpp
// Kernel placeholder for {{ fragment_name }}
```

`kernel.asc.j2`
```cpp
// Asc placeholder for {{ fragment_name }}
```

`data_utils.h.j2`
```cpp
#pragma once
```

`gen_data.py.j2`
```python
#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
from pathlib import Path


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--case", required=True)
    args = parser.parse_args()
    base = Path(__file__).resolve().parent.parent
    case_registry = json.loads((base / "case_registry.json").read_text(encoding="utf-8"))
    case = case_registry["cases"][args.case]
    (base / "output").mkdir(parents=True, exist_ok=True)
    (base / "output" / "case_meta.json").write_text(json.dumps(case, indent=2), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
```

`verify_result.py.j2`
```python
#!/usr/bin/env python3
from __future__ import annotations

from pathlib import Path


def main() -> int:
    base = Path(__file__).resolve().parent.parent
    assert (base / "output").exists()
    print("verify placeholder passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
```

`validation_report.md.j2`
```markdown
# Validation Report

- op: `{{ op_name }}`
- fragment: `{{ fragment_name }}`
- fragment_kind: `{{ fragment_kind }}`
- kernel_style: `{{ kernel_style }}`
```

`unit_manifest.json.j2`
```json
{
  "op_name": "{{ op_name }}",
  "fragment_name": "{{ fragment_name }}",
  "fragment_kind": "{{ fragment_kind }}",
  "kernel_style": "{{ kernel_style }}",
  "inputs": {{ inputs }},
  "outputs": {{ outputs }},
  "source_units": ["{{ fragment_name }}"],
  "remote_exec_profile": "fragment_direct_invoke"
}
```

`case_registry.json.j2`
```json
{
  "default_smoke_case": "{{ smoke_case_id }}",
  "default_target_case": "{{ target_case_id }}",
  "cases": {
    "{{ smoke_case_id }}": {{ smoke_case }},
    "{{ target_case_id }}": {{ target_case }}
  }
}
```

`cases/smoke.json.j2`
```json
{{ smoke_case }}
```

`cases/target.json.j2`
```json
{{ target_case }}
```

- [ ] **Step 3: Implement file emission in the generator**

Extend the generator so it writes:

```python
    files = {
        "CMakeLists.txt": "CMakeLists.txt.j2",
        "build.sh": "build.sh.j2",
        "main.cpp": "main.cpp.j2",
        "data_utils.h": "data_utils.h.j2",
        "scripts/gen_data.py": "gen_data.py.j2",
        "scripts/verify_result.py": "verify_result.py.j2",
        "validation_report.md": "validation_report.md.j2",
        "unit_manifest.json": "unit_manifest.json.j2",
        "case_registry.json": "case_registry.json.j2",
        "cases/smoke.json": "cases/smoke.json.j2",
        "cases/target.json": "cases/target.json.j2",
    }
    for relative_path, template_name in files.items():
        write_file(fragment_root / relative_path, render_text(templates_root / template_name, {
            **context,
            "smoke_case_id": context["smoke_case"]["case_id"],
            "target_case_id": context["target_case"]["case_id"],
        }))

    if args.kernel_style == "split-main-kernel":
        write_file(fragment_root / f"{args.fragment_name}_kernel.cpp", render_text(templates_root / "kernel.cpp.j2", context))
    else:
        write_file(fragment_root / f"{args.fragment_name}.asc", render_text(templates_root / "kernel.asc.j2", context))

    (fragment_root / "input").mkdir(parents=True, exist_ok=True)
    (fragment_root / "output").mkdir(parents=True, exist_ok=True)
```

- [ ] **Step 4: Run generator tests**

Run:

```bash
python3 -m pytest -q tests/fusion_ops/test_fragment_direct_invoke_generator.py -k "generator_emits"
```

Expected: PASS for scaffold generation tests, while the remote profile test still fails.

- [ ] **Step 5: Commit**

```bash
git add \
  skills/ascendc-fragment-direct-invoke \
  tests/fusion_ops/test_fragment_direct_invoke_generator.py
git commit -m "feat: add fragment direct invoke scaffold generator"
```

---

### Task 4: Add a Generic Remote-Exec Profile for Generated Fragments

**Files:**
- Create: `skills/ascendc-remote-exec/scripts/profiles/fragment_direct_invoke.py`
- Modify: `skills/ascendc-remote-exec/scripts/profiles/__init__.py`
- Modify: `tests/fusion_ops/test_fragment_direct_invoke_generator.py`
- Modify: `tests/fusion_ops/test_remote_ops_cli.py`

- [ ] **Step 1: Create the remote profile**

Create `skills/ascendc-remote-exec/scripts/profiles/fragment_direct_invoke.py` with this shape:

```python
from __future__ import annotations

import json
from pathlib import Path


def resolve_local_root(project_root: Path, kind: str, name: str) -> Path:
    if kind != "fragment":
        raise ValueError(f"fragment_direct_invoke only supports fragment targets, got {kind}")
    return project_root / name


def resolve_remote_root(remote_base: str, kind: str, name: str) -> str:
    if kind != "fragment":
        raise ValueError(f"fragment_direct_invoke only supports fragment targets, got {kind}")
    return f\"{remote_base.rstrip('/')}/fragment-direct-invoke/{name}\"


def load_manifest(local_root: Path) -> dict[str, object]:
    return json.loads((local_root / "unit_manifest.json").read_text(encoding="utf-8"))


def build_profile(project_root: Path, remote_base: str, kind: str, name: str, case: str | None) -> dict[str, object]:
    local_root = resolve_local_root(project_root, kind, name)
    manifest = load_manifest(local_root)
    selected_case = case or json.loads((local_root / "case_registry.json").read_text(encoding="utf-8"))["default_smoke_case"]
    binary_name = str(manifest["fragment_name"])
    return {
        "local_root": str(local_root),
        "remote_root": resolve_remote_root(remote_base, kind, name),
        "gen_cmd": f"python3 scripts/gen_data.py --case {selected_case}",
        "build_clean_cmd": "bash build.sh",
        "build_cmd": "bash build.sh",
        "run_cmd": f"./build/{binary_name}",
        "verify_cmd": "python3 scripts/verify_result.py",
        "output_dir": "output",
        "report_name": "remote_run_report.json",
    }
```

- [ ] **Step 2: Register the profile**

Update `skills/ascendc-remote-exec/scripts/profiles/__init__.py` so it imports and exposes `fragment_direct_invoke` in the same registry style as `hc_pre`.

- [ ] **Step 3: Add/extend tests**

Add this test to `tests/fusion_ops/test_remote_ops_cli.py`:

```python
def test_fragment_direct_invoke_profile_is_listed() -> None:
    text = (REPO_ROOT / "skills/ascendc-remote-exec/scripts/profiles/__init__.py").read_text(encoding="utf-8")
    assert "fragment_direct_invoke" in text
```

Extend `tests/fusion_ops/test_fragment_direct_invoke_generator.py` with:

```python
def test_remote_profile_builds_commands_from_generated_manifest(tmp_path: Path) -> None:
    out_dir = tmp_path / "generated"
    result = run_ok(
        str(GENERATOR),
        "--output-root",
        str(out_dir),
        "--op-name",
        "demo_op",
        "--fragment-name",
        "compute_demo",
        "--fragment-kind",
        "existing-fragment",
        "--kernel-style",
        "split-main-kernel",
        "--inputs",
        "x:float32:ND",
        "--outputs",
        "y:float32:ND",
        "--smoke-case",
        json.dumps({"case_id": "smoke", "shape": {"bs": 8}, "seed": 13}),
        "--target-case",
        json.dumps({"case_id": "target", "shape": {"bs": 3079}, "seed": 43}),
    )

    fragment_root = Path(result.stdout.strip().splitlines()[-1])
    sys.path.insert(0, str(REPO_ROOT / "skills/ascendc-remote-exec/scripts"))
    from profiles.fragment_direct_invoke import build_profile

    profile = build_profile(out_dir, "/remote/base", "fragment", "compute_demo", "target")
    assert profile["local_root"] == str(fragment_root)
    assert profile["gen_cmd"] == "python3 scripts/gen_data.py --case target"
    assert profile["run_cmd"] == "./build/compute_demo"
```

- [ ] **Step 4: Run the remote profile tests**

Run:

```bash
python3 -m pytest -q \
  tests/fusion_ops/test_fragment_direct_invoke_generator.py \
  tests/fusion_ops/test_remote_ops_cli.py -k "fragment_direct_invoke"
```

Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add \
  skills/ascendc-remote-exec/scripts/profiles/fragment_direct_invoke.py \
  skills/ascendc-remote-exec/scripts/profiles/__init__.py \
  tests/fusion_ops/test_fragment_direct_invoke_generator.py \
  tests/fusion_ops/test_remote_ops_cli.py
git commit -m "feat: add remote exec profile for fragment direct invoke"
```

---

### Task 5: Connect the New Skill Back to Precision Hunter

**Files:**
- Modify: `skills/ascendc-precision-hunter/SKILL.md`
- Modify: `skills/ascendc-precision-hunter/references/workflow.md`
- Modify: `skills/ascendc-precision-hunter/references/decomposition-first-note.md`
- Modify: `tests/unit/skills/test_precision_hunter.py`

- [ ] **Step 1: Add routing language to `SKILL.md`**

Add wording equivalent to:

```markdown
When decomposition-first work identifies a fragment that needs its own direct-invoke scaffold, route to `ascendc-fragment-direct-invoke` instead of inventing an ad-hoc fragment harness.
```

- [ ] **Step 2: Add workflow language**

Update `references/workflow.md` so the `Decomposition Gate` section includes:

```markdown
If the chosen unit boundary has no runnable direct-invoke harness yet, bootstrap it with `ascendc-fragment-direct-invoke` before dispatching the next hypothesis round.
```

Update `references/decomposition-first-note.md` with:

```markdown
Use `ascendc-fragment-direct-invoke` when the current first failing unit is a fragment boundary that still lacks a reusable build/run/verify scaffold.
```

- [ ] **Step 3: Add the routing test**

Append this test to `tests/unit/skills/test_precision_hunter.py`:

```python
def test_precision_hunter_routes_direct_invoke_bootstrap_to_fragment_skill() -> None:
    skill = (SKILL_ROOT / "SKILL.md").read_text(encoding="utf-8")
    workflow = (SKILL_ROOT / "references" / "workflow.md").read_text(encoding="utf-8")
    decomp = (SKILL_ROOT / "references" / "decomposition-first-note.md").read_text(encoding="utf-8")

    assert "ascendc-fragment-direct-invoke" in skill
    assert "ascendc-fragment-direct-invoke" in workflow
    assert "ascendc-fragment-direct-invoke" in decomp
```

- [ ] **Step 4: Run the precision-hunter routing test**

Run:

```bash
python3 -m pytest -q tests/unit/skills/test_precision_hunter.py -k "routes_direct_invoke_bootstrap_to_fragment_skill"
```

Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add \
  skills/ascendc-precision-hunter/SKILL.md \
  skills/ascendc-precision-hunter/references/workflow.md \
  skills/ascendc-precision-hunter/references/decomposition-first-note.md \
  tests/unit/skills/test_precision_hunter.py
git commit -m "docs: route decomposition scaffolds to fragment direct invoke"
```

---

### Task 6: Run the Full Gate for the New Skill and Its Integrations

**Files:**
- Verify only:
  - `skills/ascendc-fragment-direct-invoke/**`
  - `skills/ascendc-remote-exec/scripts/profiles/fragment_direct_invoke.py`
  - `skills/ascendc-precision-hunter/**`
  - `tests/unit/skills/test_fragment_direct_invoke.py`
  - `tests/fusion_ops/test_fragment_direct_invoke_generator.py`
  - `tests/fusion_ops/test_remote_ops_cli.py`
  - `tests/unit/skills/test_precision_hunter.py`

- [ ] **Step 1: Run the new skill tests**

Run:

```bash
python3 -m pytest -q \
  tests/unit/skills/test_fragment_direct_invoke.py \
  tests/fusion_ops/test_fragment_direct_invoke_generator.py
```

Expected: PASS

- [ ] **Step 2: Run the affected remote-exec and hunter tests**

Run:

```bash
python3 -m pytest -q \
  tests/fusion_ops/test_remote_ops_cli.py \
  tests/unit/skills/test_precision_hunter.py
```

Expected: PASS

- [ ] **Step 3: Run syntax verification**

Run:

```bash
python3 -m py_compile \
  skills/ascendc-fragment-direct-invoke/scripts/generate_fragment_scaffold.py \
  skills/ascendc-remote-exec/scripts/profiles/fragment_direct_invoke.py
```

Expected: exit code `0`

- [ ] **Step 4: Commit the final integration batch if needed**

```bash
git add \
  skills/ascendc-fragment-direct-invoke \
  skills/ascendc-remote-exec/scripts/profiles/fragment_direct_invoke.py \
  skills/ascendc-precision-hunter \
  tests/unit/skills/test_fragment_direct_invoke.py \
  tests/fusion_ops/test_fragment_direct_invoke_generator.py \
  tests/fusion_ops/test_remote_ops_cli.py \
  tests/unit/skills/test_precision_hunter.py
git commit -m "feat: add fragment direct invoke scaffold skill"
```

