# Experiment Framework Enhancement Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Enhance the experiment framework to support operator qualification, 910b PyTorch benchmarking, eval backend abstraction, version management with A/B comparison, resumable execution, and git worktree sandbox isolation.

**Architecture:** Adds 7 new modules to `scripts/fusion_ops/experiment/` and refactors `evaluator.py` to delegate to a `backends/` abstraction layer. Each phase is independently shippable: Phase 1 (qualification + backends), Phase 2 (history + resume), Phase 3 (sandbox), Phase 4 (benchmark curation).

**Tech Stack:** Python 3.10+, pytest, numpy, subprocess (build.sh/git), torch+torch_npu (910b only)

**Design spec:** `docs/superpowers/specs/2026-04-09-experiment-framework-enhancement-design.md`

---

## File Structure

### New Files
| File | Responsibility |
|------|---------------|
| `scripts/fusion_ops/experiment/manifest_builder.py` | Build manifest from operator_catalog.json with filters |
| `scripts/fusion_ops/experiment/qualifier.py` | Pre-scan operators: compile check + perf baseline |
| `scripts/fusion_ops/experiment/backends/__init__.py` | Package init + factory |
| `scripts/fusion_ops/experiment/backends/base.py` | EvalBackend ABC + result dataclasses |
| `scripts/fusion_ops/experiment/backends/cannsim_backend.py` | ascend950 cannsim eval backend |
| `scripts/fusion_ops/experiment/backends/pytorch_backend.py` | ascend910b PyTorch eval backend |
| `scripts/fusion_ops/experiment/history.py` | Experiment version storage + comparison |
| `scripts/fusion_ops/experiment/resume.py` | Checkpoint-based resume logic |
| `scripts/fusion_ops/experiment/sandbox.py` | Git worktree sandbox isolation |
| `tests/fusion_ops/test_manifest_builder.py` | Tests for manifest builder |
| `tests/fusion_ops/test_qualifier.py` | Tests for qualifier |
| `tests/fusion_ops/test_backends.py` | Tests for backend abstraction |
| `tests/fusion_ops/test_history.py` | Tests for history + compare |
| `tests/fusion_ops/test_resume.py` | Tests for resume logic |
| `tests/fusion_ops/test_sandbox.py` | Tests for sandbox isolation |

### Modified Files
| File | Change |
|------|--------|
| `scripts/fusion_ops/experiment/__main__.py` | Add qualify/history/compare/resume/isolate subcommands |
| `scripts/fusion_ops/experiment/manifest.py` | Add `invoke_mode` field to OpEntry, `platform` to Experiment |
| `scripts/fusion_ops/experiment/evaluator.py` | Refactor to use EvalBackend instead of direct cannsim calls |

---

## Phase 1: Qualification + Backend Abstraction

### Task 1: Backend Base Classes

**Files:**
- Create: `scripts/fusion_ops/experiment/backends/__init__.py`
- Create: `scripts/fusion_ops/experiment/backends/base.py`
- Create: `tests/fusion_ops/test_backends.py`

- [ ] **Step 1: Write test for result dataclasses**

```python
# tests/fusion_ops/test_backends.py
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from scripts.fusion_ops.experiment.backends.base import (
    BuildResult, PerfResult, PrecisionResult, EvalBackend,
)


class TestResultDataclasses:
    def test_build_result_fields(self):
        r = BuildResult(success=True, output="OK")
        assert r.success is True
        assert r.output == "OK"

    def test_perf_result_fields(self):
        r = PerfResult(status="OK", elapsed_ms=1.5, cycles=1234, output_tensor=None)
        assert r.status == "OK"
        assert r.cycles == 1234

    def test_precision_result_fields(self):
        r = PrecisionResult(cos_sim=0.9999, max_abs_err=0.001, rmse=0.0005, verdict="PASS")
        assert r.verdict == "PASS"


class TestEvalBackendFactory:
    def test_create_cannsim_for_950(self):
        backend = EvalBackend.create("ascend950")
        from scripts.fusion_ops.experiment.backends.cannsim_backend import CannsimBackend
        assert isinstance(backend, CannsimBackend)

    def test_create_pytorch_for_910b(self):
        backend = EvalBackend.create("ascend910b")
        from scripts.fusion_ops.experiment.backends.pytorch_backend import PytorchBackend
        assert isinstance(backend, PytorchBackend)

    def test_create_cannsim_for_Ascend950(self):
        """Should match case-insensitively."""
        backend = EvalBackend.create("Ascend950")
        from scripts.fusion_ops.experiment.backends.cannsim_backend import CannsimBackend
        assert isinstance(backend, CannsimBackend)
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd /mnt/workspace/code/opensource_skill && python -m pytest tests/fusion_ops/test_backends.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'scripts.fusion_ops.experiment.backends'`

- [ ] **Step 3: Implement base.py and __init__.py**

```python
# scripts/fusion_ops/experiment/backends/__init__.py
"""Eval backend abstraction layer."""

from .base import BuildResult, EvalBackend, PerfResult, PrecisionResult

__all__ = ["BuildResult", "PerfResult", "PrecisionResult", "EvalBackend"]
```

```python
# scripts/fusion_ops/experiment/backends/base.py
"""Abstract base for eval backends + result dataclasses."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from ..manifest import Experiment, OpEntry


@dataclass
class BuildResult:
    success: bool
    output: str


@dataclass
class PerfResult:
    status: str              # "OK" / "FAILED" / "TIMEOUT"
    elapsed_ms: float | None
    cycles: int | None       # cannsim only
    output_tensor: Any       # numpy array for precision comparison


@dataclass
class PrecisionResult:
    cos_sim: float | None
    max_abs_err: float | None
    rmse: float | None
    verdict: str             # "PASS" / "FAIL" / "MARGINAL" / "PASS_MARGINAL"


class EvalBackend:
    """Abstract eval backend. Subclasses implement platform-specific logic."""

    def build(self, op: OpEntry, experiment: Experiment) -> BuildResult:
        raise NotImplementedError

    def run_perf(
        self, op: OpEntry, experiment: Experiment,
        shape: list[int], dtype: str, vendor: str,
    ) -> PerfResult:
        raise NotImplementedError

    def run_precision(
        self, op: OpEntry, experiment: Experiment,
        shape: list[int], dtype: str, vendor: str,
    ) -> PrecisionResult:
        raise NotImplementedError

    @staticmethod
    def create(platform: str) -> EvalBackend:
        """Factory: select backend by platform string."""
        if "950" in platform.lower():
            from .cannsim_backend import CannsimBackend
            return CannsimBackend()
        else:
            from .pytorch_backend import PytorchBackend
            return PytorchBackend()
```

Also create stub backend files so imports don't fail:

```python
# scripts/fusion_ops/experiment/backends/cannsim_backend.py
"""Cannsim eval backend for ascend950."""

from .base import BuildResult, EvalBackend, PerfResult, PrecisionResult
from ..manifest import Experiment, OpEntry


class CannsimBackend(EvalBackend):
    """ascend950 evaluation via cannsim simulation."""

    def build(self, op: OpEntry, experiment: Experiment) -> BuildResult:
        raise NotImplementedError("Will be implemented in Task 2")

    def run_perf(self, op, experiment, shape, dtype, vendor) -> PerfResult:
        raise NotImplementedError("Will be implemented in Task 2")

    def run_precision(self, op, experiment, shape, dtype, vendor) -> PrecisionResult:
        raise NotImplementedError("Will be implemented in Task 2")
```

```python
# scripts/fusion_ops/experiment/backends/pytorch_backend.py
"""PyTorch eval backend for ascend910b."""

from .base import BuildResult, EvalBackend, PerfResult, PrecisionResult
from ..manifest import Experiment, OpEntry


class PytorchBackend(EvalBackend):
    """ascend910b evaluation via PyTorch + torch_npu."""

    def build(self, op: OpEntry, experiment: Experiment) -> BuildResult:
        raise NotImplementedError("Will be implemented in Task 3")

    def run_perf(self, op, experiment, shape, dtype, vendor) -> PerfResult:
        raise NotImplementedError("Will be implemented in Task 3")

    def run_precision(self, op, experiment, shape, dtype, vendor) -> PrecisionResult:
        raise NotImplementedError("Will be implemented in Task 3")
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd /mnt/workspace/code/opensource_skill && python -m pytest tests/fusion_ops/test_backends.py -v`
Expected: All 5 tests PASS

- [ ] **Step 5: Commit**

```bash
git add scripts/fusion_ops/experiment/backends/ tests/fusion_ops/test_backends.py
git commit -m "feat(experiment): add eval backend base classes and factory"
```

---

### Task 2: Cannsim Backend (extract from evaluator.py)

**Files:**
- Modify: `scripts/fusion_ops/experiment/backends/cannsim_backend.py`
- Modify: `tests/fusion_ops/test_backends.py`

- [ ] **Step 1: Write tests for cannsim backend**

Add to `tests/fusion_ops/test_backends.py`:

```python
from unittest.mock import patch, MagicMock
import numpy as np


class TestCannsimBackend:
    def test_build_success(self):
        from scripts.fusion_ops.experiment.backends.cannsim_backend import CannsimBackend
        backend = CannsimBackend()
        op = OpEntry(op_name="leaky_relu", repo="ops-nn", category="activation",
                     pattern="elementwise", complexity=1, kernel_mode="regbase")
        exp = MagicMock()
        exp.cann = Path("/fake/cann")
        exp.target_soc = "ascend950"

        with patch("scripts.fusion_ops.experiment.backends.cannsim_backend.subprocess.run") as mock_run:
            mock_run.return_value = MagicMock(returncode=0, stderr="")
            with patch("scripts.fusion_ops.experiment.backends.cannsim_backend._find_run_pkg") as mock_pkg:
                mock_pkg.return_value = Path("/fake/pkg.run")
                with patch("scripts.fusion_ops.experiment.backends.cannsim_backend._install_pkg") as mock_inst:
                    mock_inst.return_value = True
                    with patch("scripts.fusion_ops.experiment.backends.cannsim_backend.sync_vendor_files"):
                        result = backend.build(op, exp)
        assert result.success is True

    def test_build_failure(self):
        from scripts.fusion_ops.experiment.backends.cannsim_backend import CannsimBackend
        backend = CannsimBackend()
        op = OpEntry(op_name="bad_op", repo="ops-nn", category="activation",
                     pattern="elementwise", complexity=1, kernel_mode="regbase")
        exp = MagicMock()
        exp.cann = Path("/fake/cann")
        exp.target_soc = "ascend950"

        with patch("scripts.fusion_ops.experiment.backends.cannsim_backend.subprocess.run") as mock_run:
            mock_run.return_value = MagicMock(returncode=1, stderr="error: build failed")
            result = backend.build(op, exp)
        assert result.success is False
        assert "build failed" in result.output
```

Also add the needed import at the top of the test file:

```python
from unittest.mock import patch, MagicMock
import numpy as np
from scripts.fusion_ops.experiment.manifest import OpEntry
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd /mnt/workspace/code/opensource_skill && python -m pytest tests/fusion_ops/test_backends.py::TestCannsimBackend -v`
Expected: FAIL — `NotImplementedError`

- [ ] **Step 3: Implement cannsim_backend.py**

Extract build/perf/precision logic from `evaluator.py` into `CannsimBackend`. The key existing code to move:
- `_build_and_install()` from `evaluator.py:184-218` → `CannsimBackend.build()`
- `run_cannsim()` from `cannsim.py` + `_compare_perf()` from `evaluator.py:221-234` → `CannsimBackend.run_perf()`
- `run_cannsim()` + `_compare_precision()` from `evaluator.py:237-259` → `CannsimBackend.run_precision()`

```python
# scripts/fusion_ops/experiment/backends/cannsim_backend.py
"""Cannsim eval backend for ascend950."""

import os
import subprocess
from pathlib import Path

from .base import BuildResult, EvalBackend, PerfResult, PrecisionResult
from ..manifest import Experiment, OpEntry
from ..cannsim import run_cannsim, sync_vendor_files
from ..precision import compute_golden, compute_metrics

from scripts.fusion_ops.config import cfg

WORKSPACE = cfg.workspace_root

REPO_VENDOR_MAP = {
    "ops-math": "custom_math_math",
    "ops-nn": "custom_nn",
    "ops-cv": "custom_cv_cv",
    "ops-transformer": "custom_nn_nn",
}


def _find_run_pkg(repo_path: Path) -> Path | None:
    """Find the most recent .run package in build_out/."""
    pkgs = sorted(repo_path.glob("build_out/*.run"),
                  key=lambda p: p.stat().st_mtime, reverse=True)
    return pkgs[0] if pkgs else None


def _install_pkg(pkg_path: Path, cann: Path) -> bool:
    """Install .run package to CANN path."""
    cmd = f"bash {pkg_path} --install-path={cann} --quiet"
    proc = subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=120)
    return proc.returncode == 0


class CannsimBackend(EvalBackend):
    """ascend950 evaluation via cannsim simulation."""

    def build(self, op: OpEntry, experiment: Experiment) -> BuildResult:
        repo_path = WORKSPACE / op.repo
        cann = experiment.cann
        soc = experiment.target_soc
        ai_vendor = f"ai_generated_{op.repo.replace('ops-', '')}"

        # Build
        cmd = (f"bash build.sh --pkg --soc={soc} --ops={op.op_name} "
               f"--vendor_name=ai_generated -j16")
        env = {**os.environ, "ASCEND_HOME_PATH": str(cann)}
        proc = subprocess.run(
            cmd, shell=True, cwd=str(repo_path),
            capture_output=True, text=True, timeout=600, env=env,
        )
        if proc.returncode != 0:
            return BuildResult(success=False, output=(proc.stderr or "")[-500:])

        # Install
        pkg = _find_run_pkg(repo_path)
        if not pkg:
            return BuildResult(success=False, output="No .run package in build_out/")

        if not _install_pkg(pkg, cann):
            return BuildResult(success=False, output="Install failed")

        # Sync vendor files
        sync_vendor_files(op.op_name, op.repo, ai_vendor, cann)

        return BuildResult(success=True, output="Build + install OK")

    def run_perf(self, op, experiment, shape, dtype, vendor) -> PerfResult:
        result = run_cannsim(
            op.op_name, op.repo, vendor,
            soc=experiment.target_soc, cann=experiment.cann, dtype=dtype,
        )
        if result.get("status") != "OK":
            return PerfResult(
                status=result.get("status", "FAILED"),
                elapsed_ms=None, cycles=None, output_tensor=None,
            )
        return PerfResult(
            status="OK",
            elapsed_ms=None,
            cycles=result.get("cycles"),
            output_tensor=result.get("output_array"),
        )

    def run_precision(self, op, experiment, shape, dtype, vendor) -> PrecisionResult:
        result = run_cannsim(
            op.op_name, op.repo, vendor,
            soc=experiment.target_soc, cann=experiment.cann, dtype=dtype,
        )
        if result.get("status") != "OK":
            return PrecisionResult(
                cos_sim=None, max_abs_err=None, rmse=None, verdict="FAILED",
            )

        gen_output = result.get("output_array")
        gen_input = result.get("input_array")
        golden = compute_golden(op.op_name, gen_input) if gen_input is not None else None

        if gen_output is not None and golden is not None:
            metrics = compute_metrics(gen_output, golden)
        else:
            metrics = {}

        cos_sim = metrics.get("cos_sim")
        if cos_sim is None:
            verdict = "FAILED"
        elif cos_sim >= 0.9999:
            verdict = "PASS"
        elif cos_sim >= 0.999:
            verdict = "PASS_MARGINAL"
        elif cos_sim >= 0.99:
            verdict = "MARGINAL"
        else:
            verdict = "FAIL"

        return PrecisionResult(
            cos_sim=cos_sim,
            max_abs_err=metrics.get("max_abs_err"),
            rmse=metrics.get("rmse"),
            verdict=verdict,
        )
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd /mnt/workspace/code/opensource_skill && python -m pytest tests/fusion_ops/test_backends.py -v`
Expected: All tests PASS

- [ ] **Step 5: Commit**

```bash
git add scripts/fusion_ops/experiment/backends/cannsim_backend.py tests/fusion_ops/test_backends.py
git commit -m "feat(experiment): implement cannsim eval backend"
```

---

### Task 3: PyTorch Backend (910b)

**Files:**
- Modify: `scripts/fusion_ops/experiment/backends/pytorch_backend.py`
- Modify: `tests/fusion_ops/test_backends.py`

- [ ] **Step 1: Write tests for pytorch backend**

Add to `tests/fusion_ops/test_backends.py`:

```python
class TestPytorchBackend:
    def test_build_success(self):
        from scripts.fusion_ops.experiment.backends.pytorch_backend import PytorchBackend
        backend = PytorchBackend()
        op = OpEntry(op_name="leaky_relu", repo="ops-nn", category="activation",
                     pattern="elementwise", complexity=1, kernel_mode="membase")
        exp = MagicMock()
        exp.cann = Path("/fake/cann")
        exp.target_soc = "ascend910b"

        with patch("scripts.fusion_ops.experiment.backends.pytorch_backend.subprocess.run") as mock_run:
            mock_run.return_value = MagicMock(returncode=0, stderr="")
            with patch("scripts.fusion_ops.experiment.backends.pytorch_backend._find_run_pkg") as mock_pkg:
                mock_pkg.return_value = Path("/fake/pkg.run")
                with patch("scripts.fusion_ops.experiment.backends.pytorch_backend._install_pkg") as mock_inst:
                    mock_inst.return_value = True
                    result = backend.build(op, exp)
        assert result.success is True

    def test_generate_bench_script(self):
        """Test that the benchmark script template renders correctly."""
        from scripts.fusion_ops.experiment.backends.pytorch_backend import _generate_bench_script
        script = _generate_bench_script(
            op_name="leaky_relu",
            shape=[4, 1024],
            dtype="fp16",
            n_warmup=10,
            n_iter=100,
        )
        assert "torch.randn" in script
        assert "leaky_relu" in script
        assert "torch.npu.synchronize" in script
        assert "fp16" in script or "float16" in script
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd /mnt/workspace/code/opensource_skill && python -m pytest tests/fusion_ops/test_backends.py::TestPytorchBackend -v`
Expected: FAIL — `NotImplementedError` or `ImportError`

- [ ] **Step 3: Implement pytorch_backend.py**

```python
# scripts/fusion_ops/experiment/backends/pytorch_backend.py
"""PyTorch eval backend for ascend910b real-device testing."""

import json
import os
import subprocess
import tempfile
from pathlib import Path

from .base import BuildResult, EvalBackend, PerfResult, PrecisionResult
from ..manifest import Experiment, OpEntry

from scripts.fusion_ops.config import cfg

WORKSPACE = cfg.workspace_root

DTYPE_MAP = {
    "fp16": "torch.float16",
    "fp32": "torch.float32",
    "bf16": "torch.bfloat16",
}


def _find_run_pkg(repo_path: Path) -> Path | None:
    """Find the most recent .run package in build_out/."""
    pkgs = sorted(repo_path.glob("build_out/*.run"),
                  key=lambda p: p.stat().st_mtime, reverse=True)
    return pkgs[0] if pkgs else None


def _install_pkg(pkg_path: Path, cann: Path) -> bool:
    """Install .run package to CANN path."""
    cmd = f"bash {pkg_path} --install-path={cann} --quiet"
    proc = subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=120)
    return proc.returncode == 0


def _generate_bench_script(
    op_name: str,
    shape: list[int],
    dtype: str,
    n_warmup: int = 10,
    n_iter: int = 100,
) -> str:
    """Generate a PyTorch benchmark script for a single operator."""
    torch_dtype = DTYPE_MAP.get(dtype, "torch.float32")
    shape_str = ", ".join(str(s) for s in shape)

    return f'''\
import json
import sys
import torch
import torch_npu

torch.npu.set_device(0)

shape = ({shape_str},)
dtype = {torch_dtype}

x = torch.randn(shape, dtype=dtype, device="npu")

# Warmup
for _ in range({n_warmup}):
    y = torch.ops.aclnn.{op_name}(x)
torch.npu.synchronize()

# Benchmark
start_event = torch.npu.Event(enable_timing=True)
end_event = torch.npu.Event(enable_timing=True)
start_event.record()
for _ in range({n_iter}):
    y = torch.ops.aclnn.{op_name}(x)
end_event.record()
torch.npu.synchronize()

elapsed_ms = start_event.elapsed_time(end_event) / {n_iter}

# Precision: single run with output
x2 = torch.randn(shape, dtype=dtype, device="npu")
y2 = torch.ops.aclnn.{op_name}(x2)
torch.npu.synchronize()

result = {{
    "status": "OK",
    "elapsed_ms": elapsed_ms,
    "input": x2.cpu().numpy().tolist(),
    "output": y2.cpu().numpy().tolist(),
}}
json.dump(result, sys.stdout)
'''


def _run_bench_script(script: str, cann: Path, timeout: int = 120) -> dict:
    """Execute a PyTorch benchmark script and parse JSON output."""
    env = {**os.environ, "ASCEND_HOME_PATH": str(cann)}

    with tempfile.NamedTemporaryFile(mode="w", suffix=".py", delete=False) as f:
        f.write(script)
        script_path = f.name

    try:
        proc = subprocess.run(
            ["python", script_path],
            capture_output=True, text=True, timeout=timeout, env=env,
        )
        if proc.returncode != 0:
            return {"status": "FAILED", "error": (proc.stderr or "")[-500:]}
        return json.loads(proc.stdout)
    except subprocess.TimeoutExpired:
        return {"status": "TIMEOUT"}
    except (json.JSONDecodeError, Exception) as e:
        return {"status": "FAILED", "error": str(e)}
    finally:
        Path(script_path).unlink(missing_ok=True)


class PytorchBackend(EvalBackend):
    """ascend910b evaluation via PyTorch + torch_npu."""

    def build(self, op: OpEntry, experiment: Experiment) -> BuildResult:
        repo_path = WORKSPACE / op.repo
        cann = experiment.cann
        soc = experiment.target_soc

        cmd = (f"bash build.sh --pkg --soc={soc} --ops={op.op_name} "
               f"--vendor_name=ai_generated -j16")
        env = {**os.environ, "ASCEND_HOME_PATH": str(cann)}
        proc = subprocess.run(
            cmd, shell=True, cwd=str(repo_path),
            capture_output=True, text=True, timeout=600, env=env,
        )
        if proc.returncode != 0:
            return BuildResult(success=False, output=(proc.stderr or "")[-500:])

        pkg = _find_run_pkg(repo_path)
        if not pkg:
            return BuildResult(success=False, output="No .run package in build_out/")

        if not _install_pkg(pkg, cann):
            return BuildResult(success=False, output="Install failed")

        return BuildResult(success=True, output="Build + install OK")

    def run_perf(self, op, experiment, shape, dtype, vendor) -> PerfResult:
        import numpy as np
        script = _generate_bench_script(op.op_name, shape, dtype)
        result = _run_bench_script(script, experiment.cann)

        if result.get("status") != "OK":
            return PerfResult(
                status=result.get("status", "FAILED"),
                elapsed_ms=None, cycles=None, output_tensor=None,
            )

        output_list = result.get("output")
        output_tensor = np.array(output_list) if output_list else None

        return PerfResult(
            status="OK",
            elapsed_ms=result.get("elapsed_ms"),
            cycles=None,  # no cycle count on real device
            output_tensor=output_tensor,
        )

    def run_precision(self, op, experiment, shape, dtype, vendor) -> PrecisionResult:
        import numpy as np
        from ..precision import compute_golden, compute_metrics

        script = _generate_bench_script(op.op_name, shape, dtype, n_warmup=1, n_iter=1)
        result = _run_bench_script(script, experiment.cann)

        if result.get("status") != "OK":
            return PrecisionResult(
                cos_sim=None, max_abs_err=None, rmse=None, verdict="FAILED",
            )

        np_dtype = {"fp16": np.float16, "fp32": np.float32, "bf16": np.float32}
        output = np.array(result["output"], dtype=np_dtype.get(dtype, np.float32))
        input_arr = np.array(result["input"], dtype=np_dtype.get(dtype, np.float32))
        golden = compute_golden(op.op_name, input_arr)

        if golden is not None:
            metrics = compute_metrics(output, golden)
        else:
            metrics = {}

        cos_sim = metrics.get("cos_sim")
        if cos_sim is None:
            verdict = "FAILED"
        elif cos_sim >= 0.9999:
            verdict = "PASS"
        elif cos_sim >= 0.999:
            verdict = "PASS_MARGINAL"
        elif cos_sim >= 0.99:
            verdict = "MARGINAL"
        else:
            verdict = "FAIL"

        return PrecisionResult(
            cos_sim=cos_sim,
            max_abs_err=metrics.get("max_abs_err"),
            rmse=metrics.get("rmse"),
            verdict=verdict,
        )
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd /mnt/workspace/code/opensource_skill && python -m pytest tests/fusion_ops/test_backends.py -v`
Expected: All tests PASS

- [ ] **Step 5: Commit**

```bash
git add scripts/fusion_ops/experiment/backends/pytorch_backend.py tests/fusion_ops/test_backends.py
git commit -m "feat(experiment): implement PyTorch eval backend for 910b"
```

---

### Task 4: Manifest Builder

**Files:**
- Create: `scripts/fusion_ops/experiment/manifest_builder.py`
- Create: `tests/fusion_ops/test_manifest_builder.py`

- [ ] **Step 1: Write tests for manifest builder**

```python
# tests/fusion_ops/test_manifest_builder.py
import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from scripts.fusion_ops.experiment.manifest_builder import (
    filter_catalog,
    build_manifest,
    DEFAULT_TEST_MATRICES,
)

# Minimal catalog fixture
MINI_CATALOG = {
    "metadata": {"total_operators": 3},
    "operators": {
        "leaky_relu": {
            "repo": "ops-nn", "category": "activation",
            "pattern_type": "elementwise", "target_socs": ["ascend950", "ascend910b"],
            "dtypes": ["fp16", "fp32"], "inputs": [{"name": "x"}], "outputs": [{"name": "y"}],
        },
        "softmax_v2": {
            "repo": "ops-nn", "category": "activation",
            "pattern_type": "reduction", "target_socs": ["ascend950"],
            "dtypes": ["fp16", "fp32"], "inputs": [{"name": "x"}], "outputs": [{"name": "y"}],
        },
        "cholesky": {
            "repo": "ops-math", "category": "math",
            "pattern_type": "advanced", "target_socs": ["ascend950"],
            "dtypes": ["fp32"], "inputs": [{"name": "x"}], "outputs": [{"name": "y"}],
        },
    },
}


class TestFilterCatalog:
    def test_filter_by_platform(self):
        ops = filter_catalog(MINI_CATALOG, platform="ascend910b")
        names = [o["op_name"] for o in ops]
        assert "leaky_relu" in names
        assert "softmax_v2" not in names  # only ascend950

    def test_filter_by_pattern(self):
        ops = filter_catalog(MINI_CATALOG, patterns=["elementwise"])
        names = [o["op_name"] for o in ops]
        assert "leaky_relu" in names
        assert "cholesky" not in names

    def test_filter_by_repo(self):
        ops = filter_catalog(MINI_CATALOG, repos=["ops-math"])
        names = [o["op_name"] for o in ops]
        assert "cholesky" in names
        assert "leaky_relu" not in names

    def test_no_filters_returns_all(self):
        ops = filter_catalog(MINI_CATALOG)
        assert len(ops) == 3


class TestBuildManifest:
    def test_build_basic_manifest(self):
        manifest = build_manifest(
            catalog=MINI_CATALOG,
            experiment_id="test_v1",
            platform="ascend950",
            backend="claude",
        )
        assert manifest["experiment_id"] == "test_v1"
        assert manifest["target_soc"] == "ascend950"
        assert len(manifest["operators"]) >= 1

    def test_kernel_mode_inferred(self):
        manifest = build_manifest(
            catalog=MINI_CATALOG,
            experiment_id="test_910b",
            platform="ascend910b",
            backend="claude",
        )
        for op in manifest["operators"]:
            assert op["kernel_mode"] == "membase"

    def test_test_matrix_by_pattern(self):
        """Different patterns should get different default shapes."""
        assert DEFAULT_TEST_MATRICES["elementwise"] != DEFAULT_TEST_MATRICES["advanced"]
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd /mnt/workspace/code/opensource_skill && python -m pytest tests/fusion_ops/test_manifest_builder.py -v`
Expected: FAIL — `ModuleNotFoundError`

- [ ] **Step 3: Implement manifest_builder.py**

```python
# scripts/fusion_ops/experiment/manifest_builder.py
"""Build experiment manifests from operator_catalog.json with filters."""

from __future__ import annotations

import json
from pathlib import Path

from scripts.fusion_ops.config import cfg

CATALOG_PATH = (
    cfg.project_root / "teams" / "ascendc-fusion-ops-team"
    / "references" / "operator_catalog.json"
)

DEFAULT_TEST_MATRICES = {
    "elementwise": {
        "shapes": [[1, 256], [4, 1024], [16, 4096], [64, 8192]],
        "dtypes": ["fp16", "fp32"],
    },
    "reduction": {
        "shapes": [[4, 1024], [16, 4096], [1, 8, 256, 256]],
        "dtypes": ["fp16", "fp32"],
    },
    "normalization": {
        "shapes": [[4, 1024], [16, 4096], [2, 16, 1024]],
        "dtypes": ["fp16", "fp32"],
    },
    "advanced": {
        "shapes": [[4, 1024], [16, 4096]],
        "dtypes": ["fp32"],
    },
}

# Fallback for unknown patterns
_DEFAULT_MATRIX = {
    "shapes": [[4, 1024], [16, 4096]],
    "dtypes": ["fp16", "fp32"],
}


def load_catalog(path: Path | None = None) -> dict:
    """Load operator_catalog.json."""
    p = path or CATALOG_PATH
    with open(p) as f:
        return json.load(f)


def filter_catalog(
    catalog: dict,
    platform: str | None = None,
    patterns: list[str] | None = None,
    repos: list[str] | None = None,
    complexity_range: tuple[int, int] | None = None,
) -> list[dict]:
    """Filter operators from catalog by criteria.

    Returns list of dicts with op_name, repo, category, pattern_type, etc.
    """
    results = []
    for op_name, info in catalog["operators"].items():
        # Platform filter
        if platform:
            socs = [s.lower() for s in info.get("target_socs", [])]
            if platform.lower() not in socs:
                continue

        # Pattern filter
        if patterns:
            if info.get("pattern_type", "") not in patterns:
                continue

        # Repo filter
        if repos:
            if info.get("repo", "") not in repos:
                continue

        # Complexity filter (if catalog has it)
        if complexity_range:
            c = info.get("complexity", 0)
            if c < complexity_range[0] or c > complexity_range[1]:
                continue

        results.append({"op_name": op_name, **info})

    return results


def build_manifest(
    catalog: dict,
    experiment_id: str,
    platform: str,
    backend: str,
    patterns: list[str] | None = None,
    repos: list[str] | None = None,
    complexity_range: tuple[int, int] | None = None,
    cann: str = "$ASCEND_HOME_PATH",
    model: str = "",
    description: str = "",
) -> dict:
    """Build a complete experiment manifest from catalog + filters."""
    ops = filter_catalog(catalog, platform=platform, patterns=patterns,
                         repos=repos, complexity_range=complexity_range)

    kernel_mode = "membase" if "910b" in platform.lower() else "regbase"

    operator_entries = []
    for op in ops:
        operator_entries.append({
            "op_name": op["op_name"],
            "repo": op["repo"],
            "category": op["category"],
            "pattern": op.get("pattern_type", "elementwise"),
            "complexity": op.get("complexity", 0),
            "kernel_mode": kernel_mode,
        })

    # Pick test matrix from most common pattern, or use default
    pattern_counts: dict[str, int] = {}
    for op in operator_entries:
        p = op["pattern"]
        pattern_counts[p] = pattern_counts.get(p, 0) + 1
    dominant = max(pattern_counts, key=pattern_counts.get) if pattern_counts else "elementwise"
    test_matrix = DEFAULT_TEST_MATRICES.get(dominant, _DEFAULT_MATRIX)

    if not description:
        description = (
            f"{len(operator_entries)} operators on {platform} "
            f"({', '.join(sorted(pattern_counts.keys()))})"
        )

    return {
        "experiment_id": experiment_id,
        "description": description,
        "backend": backend,
        "cann": cann,
        "target_soc": platform,
        "model": model,
        "operators": operator_entries,
        "test_matrix": test_matrix,
        "scoring": {
            "milestones": {
                "M0_spec": {"points": 5, "condition": "post_spec gate passed"},
                "M1_design": {"points": 5, "condition": "post_design gate passed"},
                "M2_code": {"points": 10, "condition": "post_implement gate passed"},
                "M3_compile": {"points": 20, "condition": "post_compile gate passed"},
                "M4_precision": {"points": 35, "condition": "worst cos_sim >= 0.999"},
                "M5_perf_ok": {"points": 15, "condition": "avg cycle ratio < 1.50x"},
                "M6_perf_good": {"points": 10, "condition": "avg cycle ratio < 1.05x"},
            },
            "max_score": 100,
        },
        "thresholds": {
            "experiment_pass": 60,
            "operator_pass": 40,
            "target_avg_score": 75,
        },
    }
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd /mnt/workspace/code/opensource_skill && python -m pytest tests/fusion_ops/test_manifest_builder.py -v`
Expected: All tests PASS

- [ ] **Step 5: Commit**

```bash
git add scripts/fusion_ops/experiment/manifest_builder.py tests/fusion_ops/test_manifest_builder.py
git commit -m "feat(experiment): add manifest builder with catalog filtering"
```

---

### Task 5: Qualifier

**Files:**
- Create: `scripts/fusion_ops/experiment/qualifier.py`
- Create: `tests/fusion_ops/test_qualifier.py`

- [ ] **Step 1: Write tests for qualifier**

```python
# tests/fusion_ops/test_qualifier.py
import json
import sys
from pathlib import Path
from unittest.mock import patch, MagicMock

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from scripts.fusion_ops.experiment.qualifier import (
    qualify_operator,
    qualify_manifest,
    QualifyResult,
)
from scripts.fusion_ops.experiment.manifest import OpEntry


class TestQualifyResult:
    def test_qualified(self):
        r = QualifyResult(
            op_name="leaky_relu", status="qualified",
            compile_ok=True, perf_baseline={"cycles": 100},
        )
        assert r.is_qualified

    def test_disqualified(self):
        r = QualifyResult(
            op_name="bad", status="disqualified",
            compile_ok=False, perf_baseline=None, reason="compile failed",
        )
        assert not r.is_qualified


class TestQualifyOperator:
    def test_code_not_found(self, tmp_path):
        """If source dir doesn't exist, disqualify immediately."""
        op = OpEntry(op_name="nonexistent", repo="ops-nn", category="activation",
                     pattern="elementwise", complexity=0, kernel_mode="regbase")
        with patch("scripts.fusion_ops.experiment.qualifier.WORKSPACE", tmp_path):
            result = qualify_operator(op, platform="ascend950", cann=Path("/fake"))
        assert result.status == "disqualified"
        assert "not found" in result.reason

    def test_compile_failure(self, tmp_path):
        """If build fails, disqualify."""
        op = OpEntry(op_name="myop", repo="ops-nn", category="activation",
                     pattern="elementwise", complexity=0, kernel_mode="regbase")
        # Create fake source dir
        op_dir = tmp_path / "ops-nn" / "activation" / "myop"
        op_dir.mkdir(parents=True)
        (op_dir / "kernel.cpp").write_text("int main() {}")

        with patch("scripts.fusion_ops.experiment.qualifier.WORKSPACE", tmp_path):
            with patch("subprocess.run") as mock_run:
                mock_run.return_value = MagicMock(returncode=1, stderr="error")
                result = qualify_operator(op, platform="ascend950", cann=Path("/fake"))
        assert result.status == "disqualified"
        assert result.compile_ok is False


class TestQualifyManifest:
    def test_summary_counts(self):
        """qualify_manifest returns correct counts."""
        results = [
            QualifyResult("a", "qualified", True, {"cycles": 1}),
            QualifyResult("b", "disqualified", False, None, "compile"),
            QualifyResult("c", "qualified", True, {"cycles": 2}),
        ]
        with patch("scripts.fusion_ops.experiment.qualifier.qualify_operator",
                    side_effect=results):
            ops = [
                OpEntry("a", "ops-nn", "act", "ew", 0, "regbase"),
                OpEntry("b", "ops-nn", "act", "ew", 0, "regbase"),
                OpEntry("c", "ops-nn", "act", "ew", 0, "regbase"),
            ]
            summary = qualify_manifest(ops, platform="ascend950", cann=Path("/f"))
        assert summary["total_scanned"] == 3
        assert summary["qualified"] == 2
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd /mnt/workspace/code/opensource_skill && python -m pytest tests/fusion_ops/test_qualifier.py -v`
Expected: FAIL — `ModuleNotFoundError`

- [ ] **Step 3: Implement qualifier.py**

```python
# scripts/fusion_ops/experiment/qualifier.py
"""Baseline pre-scan: verify operators can compile and produce performance data."""

from __future__ import annotations

import os
import subprocess
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from .manifest import OpEntry
from .backends.base import EvalBackend

from scripts.fusion_ops.config import cfg

WORKSPACE = cfg.workspace_root


@dataclass
class QualifyResult:
    op_name: str
    status: str  # "qualified" / "disqualified"
    compile_ok: bool
    perf_baseline: dict | None
    reason: str = ""

    @property
    def is_qualified(self) -> bool:
        return self.status == "qualified"

    def to_dict(self) -> dict:
        d = {
            "status": self.status,
            "compile": self.compile_ok,
            "perf_baseline": self.perf_baseline,
        }
        if self.reason:
            d["reason"] = self.reason
        return d


def qualify_operator(
    op: OpEntry,
    platform: str,
    cann: Path,
    baseline_shape: list[int] | None = None,
    baseline_dtype: str = "fp16",
) -> QualifyResult:
    """Check if an operator's original code can compile and run."""
    repo_path = WORKSPACE / op.repo
    op_dir = repo_path / op.category / op.op_name

    # Step 1: Code existence
    impl_files = list(op_dir.rglob("*.cpp")) + list(op_dir.rglob("*.h"))
    if not op_dir.is_dir() or not impl_files:
        return QualifyResult(
            op.op_name, "disqualified", False, None,
            reason=f"Source not found: {op_dir}",
        )

    # Step 2: Compile check
    soc = platform if platform[0].isupper() else platform.capitalize()
    cmd = (f"bash build.sh --pkg --soc={soc} --ops={op.op_name} -j16")
    env = {**os.environ, "ASCEND_HOME_PATH": str(cann)}
    try:
        proc = subprocess.run(
            cmd, shell=True, cwd=str(repo_path),
            capture_output=True, text=True, timeout=600, env=env,
        )
    except subprocess.TimeoutExpired:
        return QualifyResult(
            op.op_name, "disqualified", False, None,
            reason="compile timeout",
        )

    if proc.returncode != 0:
        return QualifyResult(
            op.op_name, "disqualified", False, None,
            reason=f"compile failed: {(proc.stderr or '')[-200:]}",
        )

    # Step 3: Performance baseline
    if baseline_shape is None:
        baseline_shape = [4, 1024]

    backend = EvalBackend.create(platform)
    # Create a minimal experiment-like object for the backend
    from .manifest import Experiment, TestMatrix
    mini_exp = Experiment(
        experiment_id="qualify", description="", backend="",
        cann=cann, target_soc=platform, operators=[], scoring={},
        thresholds={}, test_matrix=TestMatrix(shapes=[], dtypes=[]),
    )

    try:
        # For qualifier, we use the original vendor
        vendor_map = {
            "ops-math": "custom_math_math",
            "ops-nn": "custom_nn",
            "ops-cv": "custom_cv_cv",
            "ops-transformer": "custom_nn_nn",
        }
        vendor = vendor_map.get(op.repo, "custom_nn")
        perf = backend.run_perf(op, mini_exp, baseline_shape, baseline_dtype, vendor)

        if perf.status != "OK":
            return QualifyResult(
                op.op_name, "disqualified", True, None,
                reason=f"perf check failed: {perf.status}",
            )

        baseline = {"shape": baseline_shape, "dtype": baseline_dtype}
        if perf.cycles is not None:
            baseline["cycles"] = perf.cycles
        if perf.elapsed_ms is not None:
            baseline["elapsed_ms"] = perf.elapsed_ms

        return QualifyResult(op.op_name, "qualified", True, baseline)

    except Exception as e:
        return QualifyResult(
            op.op_name, "disqualified", True, None,
            reason=f"perf check exception: {e}",
        )


def qualify_manifest(
    operators: list[OpEntry],
    platform: str,
    cann: Path,
) -> dict:
    """Run qualification on a list of operators, return summary dict."""
    results: list[QualifyResult] = []
    for op in operators:
        print(f"  Qualifying {op.op_name}...")
        r = qualify_operator(op, platform, cann)
        results.append(r)
        status_str = "OK" if r.is_qualified else f"SKIP ({r.reason})"
        print(f"    {r.op_name}: {status_str}")

    qualified_count = sum(1 for r in results if r.is_qualified)

    return {
        "qualified_at": datetime.now().isoformat(),
        "platform": platform,
        "total_scanned": len(results),
        "qualified": qualified_count,
        "operators": {r.op_name: r.to_dict() for r in results},
    }
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd /mnt/workspace/code/opensource_skill && python -m pytest tests/fusion_ops/test_qualifier.py -v`
Expected: All tests PASS

- [ ] **Step 5: Commit**

```bash
git add scripts/fusion_ops/experiment/qualifier.py tests/fusion_ops/test_qualifier.py
git commit -m "feat(experiment): add operator qualification pre-scan"
```

---

### Task 6: Refactor evaluator.py to use backends

**Files:**
- Modify: `scripts/fusion_ops/experiment/evaluator.py`
- Modify: `scripts/fusion_ops/experiment/manifest.py`

- [ ] **Step 1: Extend manifest.py with invoke_mode field**

Add `invoke_mode` to `OpEntry` in `manifest.py:9-16`:

```python
@dataclass
class OpEntry:
    op_name: str
    repo: str
    category: str
    pattern: str = "elementwise"
    complexity: int = 0
    kernel_mode: str = "regbase"
    invoke_mode: str = "full"  # "full" or "direct"
```

- [ ] **Step 2: Refactor evaluator.py to use EvalBackend**

Replace direct cannsim calls in `evaluate_operator()` with backend delegation. Key changes:

1. Remove imports of `cannsim.run_cannsim` and `cannsim.sync_vendor_files`
2. Add import: `from .backends import EvalBackend`
3. Replace `_build_and_install()` call with `backend.build()`
4. Replace cannsim loop with `backend.run_perf()` / `backend.run_precision()`
5. Remove `_build_and_install()`, `_compare_perf()`, `_compare_precision()`, `_summarize_perf()` — logic now in backends

The refactored `evaluate_operator()` becomes:

```python
def evaluate_operator(
    op: OpEntry,
    experiment: Experiment,
    gen_result: dict | None = None,
) -> dict:
    """Run full evaluation pipeline for a single operator."""
    op_output = OUTPUT_DIR / op.op_name
    op_output.mkdir(parents=True, exist_ok=True)

    result = {"op_name": op.op_name, "repo": op.repo, "category": op.category}
    result["trace"] = (gen_result or {}).get("trace")

    print(f"\n{'='*60}")
    print(f"  Evaluating: {op.op_name}")
    print(f"{'='*60}")

    # --- Phase 1: Static gates ---
    print("\n[Phase 1] Static gates...")
    result["gates"] = _run_gates(op, experiment)

    if not result["gates"].get("post_implement", {}).get("passed", False):
        print("  BLOCKED at post_implement. Scoring partial result.")
        result["precision"] = None
        result["performance"] = None
        result["test_results"] = []
        result["score_result"] = compute_score(result)
        return result

    # --- Phase 2: Build via backend ---
    backend = EvalBackend.create(experiment.target_soc)
    print("\n[Phase 2] Build & install...")
    build_result = backend.build(op, experiment)

    if not build_result.success:
        print(f"  BUILD FAILED: {build_result.output}")
        result["gates"]["post_compile"] = {"passed": False, "output": build_result.output}
        result["precision"] = None
        result["performance"] = None
        result["test_results"] = []
        result["score_result"] = compute_score(result)
        return result

    result["gates"]["post_compile"] = {"passed": True, "output": build_result.output}

    # --- Phase 3+4+5: Test matrix via backend ---
    original_vendor_map = {
        "ops-math": "custom_math_math",
        "ops-nn": "custom_nn",
        "ops-cv": "custom_cv_cv",
        "ops-transformer": "custom_nn_nn",
    }
    original_vendor = original_vendor_map.get(op.repo, "custom_nn")
    ai_vendor = f"ai_generated_{op.repo.replace('ops-', '')}"

    test_results = []
    perf_results = []
    precision_results = []

    print(f"\n[Phase 3-5] Eval x {len(experiment.test_cases)} test cases...")
    for shape, dtype in experiment.test_cases:
        label = f"{shape}x{dtype}"
        print(f"\n  [{label}]")

        # Performance
        orig_perf = backend.run_perf(op, experiment, shape, dtype, original_vendor)
        gen_perf = backend.run_perf(op, experiment, shape, dtype, ai_vendor)

        perf = {
            "original_cycles": orig_perf.cycles,
            "generated_cycles": gen_perf.cycles,
            "original_ms": orig_perf.elapsed_ms,
            "generated_ms": gen_perf.elapsed_ms,
            "shape": shape,
            "dtype": dtype,
        }
        # Compute ratio (cycles for cannsim, ms for pytorch)
        if orig_perf.cycles and gen_perf.cycles and orig_perf.cycles > 0:
            perf["ratio"] = round(gen_perf.cycles / orig_perf.cycles, 3)
        elif orig_perf.elapsed_ms and gen_perf.elapsed_ms and orig_perf.elapsed_ms > 0:
            perf["ratio"] = round(gen_perf.elapsed_ms / orig_perf.elapsed_ms, 3)
        else:
            perf["ratio"] = None
        perf_results.append(perf)

        # Precision
        gen_prec = backend.run_precision(op, experiment, shape, dtype, ai_vendor)
        prec = {
            "shape": shape, "dtype": dtype,
            "generated_vs_golden": {
                "cos_sim": gen_prec.cos_sim,
                "max_abs_err": gen_prec.max_abs_err,
                "rmse": gen_prec.rmse,
            },
            "verdict": gen_prec.verdict,
        }
        precision_results.append(prec)

        test_results.append({"shape": shape, "dtype": dtype, "performance": perf, "precision": prec})

    result["test_results"] = test_results
    result["precision"] = _summarize_precision(precision_results)
    result["performance"] = _summarize_perf(perf_results)
    result["score_result"] = compute_score(result)

    print(f"\n  Score: {result['score_result']['score']}/100")
    return result


def _summarize_perf(results: list[dict]) -> dict:
    ratios = [r["ratio"] for r in results if r.get("ratio") is not None]
    if not ratios:
        return {"avg_ratio": None, "test_count": 0}
    return {
        "avg_ratio": round(sum(ratios) / len(ratios), 3),
        "best_ratio": round(min(ratios), 3),
        "worst_ratio": round(max(ratios), 3),
        "test_count": len(ratios),
    }


def _summarize_precision(results: list[dict]) -> dict:
    cos_sims = []
    for r in results:
        gvg = r.get("generated_vs_golden", {})
        cs = gvg.get("cos_sim")
        if cs is not None:
            cos_sims.append(cs)
    if not cos_sims:
        return {"worst_cos_sim": None, "avg_cos_sim": None, "test_count": 0}
    return {
        "worst_cos_sim": min(cos_sims),
        "avg_cos_sim": sum(cos_sims) / len(cos_sims),
        "best_cos_sim": max(cos_sims),
        "test_count": len(cos_sims),
    }
```

- [ ] **Step 3: Verify existing tests still pass (if any)**

Run: `cd /mnt/workspace/code/opensource_skill && python -m pytest tests/fusion_ops/ -v`
Expected: All tests PASS

- [ ] **Step 4: Commit**

```bash
git add scripts/fusion_ops/experiment/evaluator.py scripts/fusion_ops/experiment/manifest.py
git commit -m "refactor(experiment): evaluator delegates to backend abstraction"
```

---

### Task 7: CLI — qualify subcommand

**Files:**
- Modify: `scripts/fusion_ops/experiment/__main__.py`

- [ ] **Step 1: Add qualify subcommand to CLI**

Add to `__main__.py` after existing `cmd_status`:

```python
def cmd_qualify(args):
    """Pre-scan operators: compile check + performance baseline."""
    import json as _json
    from .manifest_builder import load_catalog, filter_catalog, build_manifest
    from .qualifier import qualify_manifest
    from .manifest import OpEntry

    if args.manifest:
        # Manifest mode: qualify operators from existing manifest
        from .manifest import Experiment
        exp = Experiment.load(Path(args.manifest))
        operators = list(exp.operators)
        platform = exp.target_soc
    else:
        # Filter mode: build from catalog
        catalog = load_catalog()
        patterns = args.pattern.split(",") if args.pattern else None
        repos = args.repo.split(",") if args.repo else None
        complexity_range = None
        if args.complexity:
            parts = args.complexity.split("-")
            complexity_range = (int(parts[0]), int(parts[-1]))

        filtered = filter_catalog(catalog, platform=args.platform,
                                  patterns=patterns, repos=repos,
                                  complexity_range=complexity_range)
        operators = [
            OpEntry(op_name=o["op_name"], repo=o["repo"],
                    category=o["category"],
                    pattern=o.get("pattern_type", "elementwise"),
                    complexity=o.get("complexity", 0),
                    kernel_mode="membase" if "910b" in (args.platform or "") else "regbase")
            for o in filtered
        ]
        platform = args.platform or "ascend950"

    cann = Path(os.environ.get("ASCEND_HOME_PATH", "/usr/local/Ascend/ascend-toolkit/latest"))

    print(f"Qualifying {len(operators)} operators on {platform}...")
    summary = qualify_manifest(operators, platform, cann)

    out_path = Path(args.out or f"qualified_{platform}.json")
    with open(out_path, "w") as f:
        _json.dump(summary, f, indent=2, ensure_ascii=False)
    print(f"\nResults: {summary['qualified']}/{summary['total_scanned']} qualified")
    print(f"Written to {out_path}")
```

And add the argparse subparser in `main()`:

```python
    p_qualify = sub.add_parser("qualify", help="Pre-scan operators for baseline qualification")
    p_qualify.add_argument("manifest", nargs="?", default=None,
                           help="Manifest file (manifest mode) or omit for filter mode")
    p_qualify.add_argument("--platform", default=None, help="Target platform (filter mode)")
    p_qualify.add_argument("--pattern", default=None, help="Comma-separated patterns")
    p_qualify.add_argument("--repo", default=None, help="Comma-separated repos")
    p_qualify.add_argument("--complexity", default=None, help="Range e.g. 0-2")
    p_qualify.add_argument("--out", default=None, help="Output path for qualified.json")
```

Add to dispatch dict: `"qualify": cmd_qualify,`

- [ ] **Step 2: Test CLI parses correctly**

Run: `cd /mnt/workspace/code/opensource_skill && python -m scripts.fusion_ops.experiment qualify --help`
Expected: Shows help with platform/pattern/repo/complexity/out options

- [ ] **Step 3: Commit**

```bash
git add scripts/fusion_ops/experiment/__main__.py
git commit -m "feat(experiment): add qualify CLI subcommand"
```

---

## Phase 2: History + Resume

### Task 8: History — version storage

**Files:**
- Create: `scripts/fusion_ops/experiment/history.py`
- Create: `tests/fusion_ops/test_history.py`

- [ ] **Step 1: Write tests for history**

```python
# tests/fusion_ops/test_history.py
import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from scripts.fusion_ops.experiment.history import (
    create_run_id,
    capture_system_snapshot,
    save_run,
    load_index,
    compare_runs,
)


class TestRunId:
    def test_format(self):
        run_id = create_run_id("regbase9")
        assert run_id.startswith("regbase9_")
        # Should contain timestamp
        assert len(run_id) > len("regbase9_")


class TestSystemSnapshot:
    def test_captures_git_info(self, tmp_path):
        # Create a fake git repo
        (tmp_path / ".git").mkdir()
        snapshot = capture_system_snapshot(project_root=tmp_path)
        assert "git_commit" in snapshot
        assert "snapshot_at" in snapshot
        assert "key_files_hash" in snapshot


class TestSaveAndLoad:
    def test_save_creates_directory(self, tmp_path):
        run_data = {
            "run_id": "test_001",
            "experiment_id": "test",
            "platform": "ascend950",
            "avg_score": 75.0,
            "operator_count": 3,
        }
        save_run(run_data, experiments_dir=tmp_path)
        assert (tmp_path / "test_001").is_dir()
        assert (tmp_path / "index.json").is_file()

        idx = load_index(tmp_path)
        assert len(idx["runs"]) == 1
        assert idx["runs"][0]["run_id"] == "test_001"

    def test_append_to_existing_index(self, tmp_path):
        for i in range(3):
            save_run({"run_id": f"r{i}", "experiment_id": "e", "platform": "p",
                       "avg_score": i * 10, "operator_count": 1},
                     experiments_dir=tmp_path)
        idx = load_index(tmp_path)
        assert len(idx["runs"]) == 3


class TestCompareRuns:
    def test_compare_scores(self, tmp_path):
        # Create two run directories with summary files
        for run_id, score in [("r1", 60), ("r2", 75)]:
            run_dir = tmp_path / run_id
            run_dir.mkdir()
            summary = {
                "avg_score": score,
                "operator_count": 2,
                "scores": {"leaky_relu": score, "elu": score},
                "funnel": {"M3_compile": 2, "M4_precision": 1},
            }
            (run_dir / "experiment_summary.json").write_text(json.dumps(summary))
            (run_dir / "system_snapshot.json").write_text(json.dumps({
                "git_commit": f"abc{run_id}", "key_files_hash": {},
            }))

        diff = compare_runs("r1", "r2", experiments_dir=tmp_path)
        assert diff["score_delta"] == 15
        assert diff["run_1"]["avg_score"] == 60
        assert diff["run_2"]["avg_score"] == 75
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd /mnt/workspace/code/opensource_skill && python -m pytest tests/fusion_ops/test_history.py -v`
Expected: FAIL — `ModuleNotFoundError`

- [ ] **Step 3: Implement history.py**

```python
# scripts/fusion_ops/experiment/history.py
"""Experiment version storage and cross-run comparison."""

from __future__ import annotations

import hashlib
import json
import subprocess
from datetime import datetime
from pathlib import Path

from scripts.fusion_ops.config import cfg

OUTPUT_DIR = cfg.output_dir
EXPERIMENTS_DIR = OUTPUT_DIR / "experiments"

# Key files to hash for version snapshot
KEY_FILES = [
    "teams/ascendc-fusion-ops-team/CLAUDE.md",
    "agents/ascendc-fusion-ops/ascendc-fusion-ops-implementer.md",
    "docs/knowledge/compiled/pitfalls_950_regbase.md",
    "docs/knowledge/compiled/pitfalls_common.md",
    "docs/knowledge/compiled/hardware_950_regbase.md",
    "docs/knowledge/compiled/api_whitelist_index_950_regbase.md",
]


def create_run_id(experiment_id: str) -> str:
    """Generate a unique run ID: {experiment_id}_{timestamp}."""
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    return f"{experiment_id}_{ts}"


def capture_system_snapshot(project_root: Path | None = None) -> dict:
    """Capture current system version info."""
    root = project_root or cfg.project_root
    snapshot = {"snapshot_at": datetime.now().isoformat()}

    # Git info
    try:
        commit = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            capture_output=True, text=True, cwd=str(root),
        ).stdout.strip()
        branch = subprocess.run(
            ["git", "rev-parse", "--abbrev-ref", "HEAD"],
            capture_output=True, text=True, cwd=str(root),
        ).stdout.strip()
        dirty = subprocess.run(
            ["git", "status", "--porcelain"],
            capture_output=True, text=True, cwd=str(root),
        ).stdout.strip()
        snapshot["git_commit"] = commit
        snapshot["git_branch"] = branch
        snapshot["git_dirty"] = len(dirty) > 0
    except Exception:
        snapshot["git_commit"] = "unknown"
        snapshot["git_branch"] = "unknown"
        snapshot["git_dirty"] = False

    # Key files hash
    hashes = {}
    for rel_path in KEY_FILES:
        full = root / rel_path
        if full.is_file():
            h = hashlib.sha256(full.read_bytes()).hexdigest()[:8]
            hashes[rel_path] = h
    snapshot["key_files_hash"] = hashes

    return snapshot


def save_run(
    run_data: dict,
    experiments_dir: Path | None = None,
) -> Path:
    """Save a run's metadata to experiments directory and update index."""
    exp_dir = experiments_dir or EXPERIMENTS_DIR
    exp_dir.mkdir(parents=True, exist_ok=True)

    run_id = run_data["run_id"]
    run_dir = exp_dir / run_id
    run_dir.mkdir(parents=True, exist_ok=True)

    # Update index
    index_path = exp_dir / "index.json"
    if index_path.is_file():
        with open(index_path) as f:
            index = json.load(f)
    else:
        index = {"runs": []}

    # Append entry
    entry = {
        "run_id": run_id,
        "experiment_id": run_data.get("experiment_id", ""),
        "timestamp": datetime.now().isoformat(),
        "platform": run_data.get("platform", ""),
        "operator_count": run_data.get("operator_count", 0),
        "avg_score": run_data.get("avg_score", 0),
        "git_commit": run_data.get("git_commit", ""),
        "tags": run_data.get("tags", []),
    }
    index["runs"].append(entry)

    with open(index_path, "w") as f:
        json.dump(index, f, indent=2, ensure_ascii=False)

    return run_dir


def load_index(experiments_dir: Path | None = None) -> dict:
    """Load the experiment index."""
    exp_dir = experiments_dir or EXPERIMENTS_DIR
    index_path = exp_dir / "index.json"
    if not index_path.is_file():
        return {"runs": []}
    with open(index_path) as f:
        return json.load(f)


def compare_runs(
    run_id_1: str,
    run_id_2: str,
    experiments_dir: Path | None = None,
) -> dict:
    """Compare two experiment runs. Returns diff dict."""
    exp_dir = experiments_dir or EXPERIMENTS_DIR

    def _load_run(run_id):
        run_dir = exp_dir / run_id
        summary_path = run_dir / "experiment_summary.json"
        snapshot_path = run_dir / "system_snapshot.json"
        summary = json.loads(summary_path.read_text()) if summary_path.is_file() else {}
        snapshot = json.loads(snapshot_path.read_text()) if snapshot_path.is_file() else {}
        return {"summary": summary, "snapshot": snapshot}

    r1 = _load_run(run_id_1)
    r2 = _load_run(run_id_2)

    s1 = r1["summary"]
    s2 = r2["summary"]

    # Score deltas
    avg1 = s1.get("avg_score", 0)
    avg2 = s2.get("avg_score", 0)

    # Per-operator deltas
    scores1 = s1.get("scores", {})
    scores2 = s2.get("scores", {})
    all_ops = sorted(set(scores1.keys()) | set(scores2.keys()))
    op_deltas = {}
    regressions = []
    for op in all_ops:
        v1 = scores1.get(op, 0)
        v2 = scores2.get(op, 0)
        delta = v2 - v1
        op_deltas[op] = {"v1": v1, "v2": v2, "delta": delta}
        if delta < 0:
            regressions.append(op)

    # Changed files
    h1 = r1["snapshot"].get("key_files_hash", {})
    h2 = r2["snapshot"].get("key_files_hash", {})
    changed_files = [k for k in set(h1) | set(h2) if h1.get(k) != h2.get(k)]

    return {
        "run_1": {"run_id": run_id_1, "avg_score": avg1,
                  "git_commit": r1["snapshot"].get("git_commit", "?")},
        "run_2": {"run_id": run_id_2, "avg_score": avg2,
                  "git_commit": r2["snapshot"].get("git_commit", "?")},
        "score_delta": round(avg2 - avg1, 1),
        "op_deltas": op_deltas,
        "regressions": regressions,
        "changed_files": changed_files,
    }


def render_comparison_md(diff: dict) -> str:
    """Render comparison as Markdown."""
    r1 = diff["run_1"]
    r2 = diff["run_2"]

    lines = [
        f"# Experiment Comparison: {r1['run_id']} vs {r2['run_id']}",
        "",
        "## Score Overview",
        f"| Metric | {r1['run_id']} ({r1['git_commit']}) | {r2['run_id']} ({r2['git_commit']}) | Delta |",
        "|--------|---|---|---|",
        f"| Avg Score | {r1['avg_score']} | {r2['avg_score']} | {diff['score_delta']:+.1f} |",
        "",
    ]

    if diff["changed_files"]:
        lines += ["## Changed System Files", ""]
        for f in diff["changed_files"]:
            lines.append(f"- {f}")
        lines.append("")

    lines += [
        "## Per-Operator Delta",
        "| Operator | v1 | v2 | Delta | Regression? |",
        "|----------|----|----|-------|-------------|",
    ]
    for op, d in diff["op_deltas"].items():
        reg = "YES" if op in diff["regressions"] else ""
        lines.append(f"| {op} | {d['v1']} | {d['v2']} | {d['delta']:+d} | {reg} |")

    lines.append("")
    return "\n".join(lines)
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd /mnt/workspace/code/opensource_skill && python -m pytest tests/fusion_ops/test_history.py -v`
Expected: All tests PASS

- [ ] **Step 5: Commit**

```bash
git add scripts/fusion_ops/experiment/history.py tests/fusion_ops/test_history.py
git commit -m "feat(experiment): add experiment history storage and comparison"
```

---

### Task 9: Resume — checkpoint-based resume

**Files:**
- Create: `scripts/fusion_ops/experiment/resume.py`
- Create: `tests/fusion_ops/test_resume.py`

- [ ] **Step 1: Write tests for resume**

```python
# tests/fusion_ops/test_resume.py
import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from scripts.fusion_ops.experiment.resume import Progress


class TestProgress:
    def test_create_new(self, tmp_path):
        p = Progress.create(
            run_id="r1",
            operator_names=["a", "b", "c"],
            run_dir=tmp_path,
        )
        assert p.status == "running"
        assert p.pending_ops == ["a", "b", "c"]
        assert p.completed_ops == []

    def test_mark_completed(self, tmp_path):
        p = Progress.create(run_id="r1", operator_names=["a", "b"], run_dir=tmp_path)
        p.mark_completed("a")
        assert "a" in p.completed_ops
        assert "a" not in p.pending_ops

    def test_mark_failed(self, tmp_path):
        p = Progress.create(run_id="r1", operator_names=["a", "b"], run_dir=tmp_path)
        p.mark_failed("a", "compile error")
        assert p.failed_ops == {"a": "compile error"}
        assert "a" not in p.pending_ops

    def test_save_and_load(self, tmp_path):
        p = Progress.create(run_id="r1", operator_names=["a", "b", "c"], run_dir=tmp_path)
        p.mark_completed("a")
        p.save()

        p2 = Progress.load(tmp_path)
        assert p2.completed_ops == ["a"]
        assert p2.pending_ops == ["b", "c"]

    def test_is_resumable(self, tmp_path):
        p = Progress.create(run_id="r1", operator_names=["a"], run_dir=tmp_path)
        assert p.is_resumable

        p.mark_completed("a")
        p.finish()
        assert not p.is_resumable

    def test_get_remaining_ops(self, tmp_path):
        p = Progress.create(run_id="r1", operator_names=["a", "b", "c"], run_dir=tmp_path)
        p.mark_completed("a")
        p.mark_failed("b", "err")
        assert p.get_remaining() == ["c"]
        assert p.get_remaining(include_failed=True) == ["b", "c"]
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd /mnt/workspace/code/opensource_skill && python -m pytest tests/fusion_ops/test_resume.py -v`
Expected: FAIL — `ModuleNotFoundError`

- [ ] **Step 3: Implement resume.py**

```python
# scripts/fusion_ops/experiment/resume.py
"""Checkpoint-based resume for experiment runs."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path


class Progress:
    """Tracks experiment progress for resume capability."""

    def __init__(
        self,
        run_id: str,
        status: str,
        phase: str,
        completed_ops: list[str],
        failed_ops: dict[str, str],
        pending_ops: list[str],
        current_op: str | None,
        generation_done: bool,
        started_at: str,
        run_dir: Path,
    ):
        self.run_id = run_id
        self.status = status
        self.phase = phase
        self.completed_ops = completed_ops
        self.failed_ops = failed_ops
        self.pending_ops = pending_ops
        self.current_op = current_op
        self.generation_done = generation_done
        self.started_at = started_at
        self._run_dir = run_dir

    @classmethod
    def create(
        cls,
        run_id: str,
        operator_names: list[str],
        run_dir: Path,
    ) -> Progress:
        """Create a new progress tracker."""
        p = cls(
            run_id=run_id,
            status="running",
            phase="generate",
            completed_ops=[],
            failed_ops={},
            pending_ops=list(operator_names),
            current_op=None,
            generation_done=False,
            started_at=datetime.now().isoformat(),
            run_dir=run_dir,
        )
        p.save()
        return p

    @classmethod
    def load(cls, run_dir: Path) -> Progress:
        """Load progress from a run directory."""
        path = run_dir / "progress.json"
        with open(path) as f:
            data = json.load(f)
        return cls(
            run_id=data["run_id"],
            status=data["status"],
            phase=data.get("phase", "evaluate"),
            completed_ops=data.get("completed_ops", []),
            failed_ops=data.get("failed_ops", {}),
            pending_ops=data.get("pending_ops", []),
            current_op=data.get("current_op"),
            generation_done=data.get("generation_done", False),
            started_at=data.get("started_at", ""),
            run_dir=run_dir,
        )

    def save(self):
        """Persist progress to disk."""
        self._run_dir.mkdir(parents=True, exist_ok=True)
        path = self._run_dir / "progress.json"
        with open(path, "w") as f:
            json.dump(self.to_dict(), f, indent=2)

    def to_dict(self) -> dict:
        return {
            "run_id": self.run_id,
            "status": self.status,
            "phase": self.phase,
            "started_at": self.started_at,
            "completed_ops": self.completed_ops,
            "failed_ops": self.failed_ops,
            "pending_ops": self.pending_ops,
            "current_op": self.current_op,
            "generation_done": self.generation_done,
        }

    def set_current(self, op_name: str):
        self.current_op = op_name
        self.save()

    def mark_completed(self, op_name: str):
        if op_name in self.pending_ops:
            self.pending_ops.remove(op_name)
        if op_name not in self.completed_ops:
            self.completed_ops.append(op_name)
        self.failed_ops.pop(op_name, None)
        self.current_op = None
        self.save()

    def mark_failed(self, op_name: str, reason: str):
        if op_name in self.pending_ops:
            self.pending_ops.remove(op_name)
        self.failed_ops[op_name] = reason
        self.current_op = None
        self.save()

    def finish(self):
        self.status = "completed"
        self.current_op = None
        self.save()

    @property
    def is_resumable(self) -> bool:
        return self.status in ("running", "interrupted")

    def get_remaining(self, include_failed: bool = False) -> list[str]:
        """Get operators that still need processing."""
        remaining = list(self.pending_ops)
        if include_failed:
            remaining = list(self.failed_ops.keys()) + remaining
        # If current_op was interrupted, re-add it
        if self.current_op and self.current_op not in remaining:
            remaining.insert(0, self.current_op)
        return remaining
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd /mnt/workspace/code/opensource_skill && python -m pytest tests/fusion_ops/test_resume.py -v`
Expected: All tests PASS

- [ ] **Step 5: Commit**

```bash
git add scripts/fusion_ops/experiment/resume.py tests/fusion_ops/test_resume.py
git commit -m "feat(experiment): add checkpoint-based resume logic"
```

---

### Task 10: CLI — history, compare, resume subcommands

**Files:**
- Modify: `scripts/fusion_ops/experiment/__main__.py`

- [ ] **Step 1: Add history, compare, resume subcommands**

Add to `__main__.py`:

```python
def cmd_history(args):
    """List experiment run history."""
    from .history import load_index
    index = load_index()
    runs = index.get("runs", [])

    if args.experiment_id:
        runs = [r for r in runs if r.get("experiment_id") == args.experiment_id]

    if not runs:
        print("No experiment runs found.")
        return

    print(f"{'Run ID':<40} {'Score':>6} {'Ops':>4} {'Commit':<8} {'Timestamp'}")
    print("-" * 90)
    for r in runs:
        print(f"{r['run_id']:<40} {r.get('avg_score', 0):>6.1f} "
              f"{r.get('operator_count', 0):>4} {r.get('git_commit', '?'):<8} "
              f"{r.get('timestamp', '?')}")


def cmd_compare(args):
    """Compare two experiment runs."""
    from .history import compare_runs, render_comparison_md
    diff = compare_runs(args.run1, args.run2)
    md = render_comparison_md(diff)
    print(md)

    # Also save to file
    from scripts.fusion_ops.config import cfg
    out = cfg.output_dir / "experiments" / f"compare_{args.run1}_vs_{args.run2}.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(md)
    print(f"\nSaved to {out}")


def cmd_resume(args):
    """Resume an interrupted experiment run."""
    from .resume import Progress
    from .manifest import Experiment
    from .evaluator import evaluate_operator
    from .report import write_operator_report, write_experiment_summary

    exp_dir = OUTPUT_DIR / "experiments" / args.run_id
    progress = Progress.load(exp_dir)

    if not progress.is_resumable:
        print(f"Run {args.run_id} is already {progress.status}. Nothing to resume.")
        return

    # Load manifest
    manifest_path = exp_dir / "manifest.json"
    if not manifest_path.is_file():
        print(f"No manifest.json in {exp_dir}")
        return
    exp = Experiment.load(manifest_path)

    remaining = progress.get_remaining(include_failed=args.skip_failed)
    op_map = {o.op_name: o for o in exp.operators}

    print(f"Resuming {args.run_id}: {len(remaining)} operators remaining")

    all_results = []
    for op_name in remaining:
        op = op_map.get(op_name)
        if not op:
            print(f"  [{op_name}] Not in manifest, skipping")
            continue

        progress.set_current(op_name)
        try:
            result = evaluate_operator(op, exp)
            write_operator_report(result, OUTPUT_DIR / op_name)
            all_results.append(result)
            progress.mark_completed(op_name)
        except Exception as e:
            progress.mark_failed(op_name, str(e))
            print(f"  [{op_name}] FAILED: {e}")

    progress.finish()

    if all_results:
        write_experiment_summary(exp, all_results)
    print(f"\nResume complete. {len(progress.completed_ops)} completed, "
          f"{len(progress.failed_ops)} failed.")
```

Add argparse subparsers in `main()`:

```python
    p_history = sub.add_parser("history", help="List experiment run history")
    p_history.add_argument("--experiment-id", default=None)

    p_compare = sub.add_parser("compare", help="Compare two experiment runs")
    p_compare.add_argument("run1", help="First run ID")
    p_compare.add_argument("run2", help="Second run ID")

    p_resume = sub.add_parser("resume", help="Resume interrupted experiment")
    p_resume.add_argument("run_id", help="Run ID to resume")
    p_resume.add_argument("--skip-failed", action="store_true",
                          help="Also retry previously failed operators")
```

Add to dispatch: `"history": cmd_history, "compare": cmd_compare, "resume": cmd_resume,`

- [ ] **Step 2: Test CLI parses correctly**

Run:
```bash
cd /mnt/workspace/code/opensource_skill
python -m scripts.fusion_ops.experiment history --help
python -m scripts.fusion_ops.experiment compare --help
python -m scripts.fusion_ops.experiment resume --help
```
Expected: Each shows help text with correct arguments

- [ ] **Step 3: Commit**

```bash
git add scripts/fusion_ops/experiment/__main__.py
git commit -m "feat(experiment): add history, compare, resume CLI subcommands"
```

---

## Phase 3: Sandbox Isolation

### Task 11: Sandbox — git worktree isolation

**Files:**
- Create: `scripts/fusion_ops/experiment/sandbox.py`
- Create: `tests/fusion_ops/test_sandbox.py`

- [ ] **Step 1: Write tests for sandbox**

```python
# tests/fusion_ops/test_sandbox.py
import os
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch, MagicMock

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from scripts.fusion_ops.experiment.sandbox import Sandbox


class TestSandboxCreate:
    def test_creates_sandbox_dir(self, tmp_path):
        """Sandbox.create() creates the sandbox root directory."""
        # Create a minimal git repo for testing
        repo_dir = tmp_path / "ops-nn"
        repo_dir.mkdir()
        subprocess.run(["git", "init"], cwd=str(repo_dir), capture_output=True)
        subprocess.run(["git", "commit", "--allow-empty", "-m", "init"],
                       cwd=str(repo_dir), capture_output=True)

        # Create a fake operator file
        op_dir = repo_dir / "activation" / "leaky_relu"
        op_dir.mkdir(parents=True)
        (op_dir / "kernel.cpp").write_text("// impl")
        (op_dir / "kernel.h").write_text("// header")
        subprocess.run(["git", "add", "-A"], cwd=str(repo_dir), capture_output=True)
        subprocess.run(["git", "commit", "-m", "add op"], cwd=str(repo_dir), capture_output=True)

        sandbox_root = tmp_path / "sandbox"
        with patch("scripts.fusion_ops.experiment.sandbox.WORKSPACE", tmp_path):
            sb = Sandbox(run_id="test", repos=["ops-nn"], sandbox_root=sandbox_root)
            sb.create()

        sandbox_repo = sandbox_root / "ops-nn"
        assert sandbox_repo.is_dir()

        # Operator implementation files should be stripped
        sandbox_op = sandbox_repo / "activation" / "leaky_relu"
        cpp_files = list(sandbox_op.rglob("*.cpp"))
        h_files = list(sandbox_op.rglob("*.h"))
        assert len(cpp_files) == 0
        assert len(h_files) == 0

        # Cleanup
        sb.cleanup()
        assert not sandbox_root.exists()


class TestSandboxCollect:
    def test_collect_copies_files(self, tmp_path):
        """collect() copies generated files back to main repo."""
        # Setup: sandbox has generated files
        sandbox_root = tmp_path / "sandbox"
        sandbox_op = sandbox_root / "ops-nn" / "activation" / "new_op"
        sandbox_op.mkdir(parents=True)
        (sandbox_op / "kernel.cpp").write_text("// generated")

        # Target in main workspace
        main_op = tmp_path / "ops-nn" / "activation" / "new_op"

        with patch("scripts.fusion_ops.experiment.sandbox.WORKSPACE", tmp_path):
            sb = Sandbox(run_id="test", repos=["ops-nn"], sandbox_root=sandbox_root)
            sb.collect("new_op", "ops-nn", "activation")

        assert (main_op / "kernel.cpp").is_file()
        assert (main_op / "kernel.cpp").read_text() == "// generated"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd /mnt/workspace/code/opensource_skill && python -m pytest tests/fusion_ops/test_sandbox.py -v`
Expected: FAIL — `ModuleNotFoundError`

- [ ] **Step 3: Implement sandbox.py**

```python
# scripts/fusion_ops/experiment/sandbox.py
"""Git worktree-based sandbox isolation for operator generation."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

from scripts.fusion_ops.config import cfg

WORKSPACE = cfg.workspace_root

# File extensions to strip from operator directories
STRIP_EXTENSIONS = {".cpp", ".h", ".py", ".cuh"}

# Top-level files/dirs to preserve (build infrastructure)
INFRA_NAMES = {
    "build.sh", "CMakeLists.txt", "cmake", "scripts",
    ".git", ".gitignore", "README.md", "LICENSE",
}


class Sandbox:
    """Isolated workspace via git worktree for clean-room generation."""

    def __init__(
        self,
        run_id: str,
        repos: list[str],
        sandbox_root: Path | None = None,
    ):
        self.run_id = run_id
        self.repos = repos
        self.sandbox_root = sandbox_root or Path(f"/tmp/experiment_{run_id}")
        self._worktrees: list[tuple[Path, Path]] = []  # (main_repo, worktree_path)

    def create(self) -> Path:
        """Create isolated worktree for each repo, strip operator code."""
        self.sandbox_root.mkdir(parents=True, exist_ok=True)

        for repo in self.repos:
            main_repo = WORKSPACE / repo
            wt_path = self.sandbox_root / repo

            if not (main_repo / ".git").exists() and not main_repo.is_dir():
                print(f"  [sandbox] Skipping {repo}: not a git repo")
                continue

            # Create worktree
            cmd = ["git", "worktree", "add", str(wt_path), "HEAD", "--detach"]
            result = subprocess.run(
                cmd, cwd=str(main_repo),
                capture_output=True, text=True,
            )
            if result.returncode != 0:
                print(f"  [sandbox] Failed to create worktree for {repo}: {result.stderr}")
                continue

            self._worktrees.append((main_repo, wt_path))

            # Strip operator implementation files
            self._strip_operator_code(wt_path)

        return self.sandbox_root

    def _strip_operator_code(self, repo_path: Path):
        """Remove operator implementation files, keep build infrastructure."""
        stripped = 0
        for item in repo_path.iterdir():
            if item.name in INFRA_NAMES or not item.is_dir():
                continue
            # This is a category directory (activation/, math/, etc.)
            for op_dir in item.iterdir():
                if not op_dir.is_dir():
                    continue
                for f in op_dir.rglob("*"):
                    if f.is_file() and f.suffix in STRIP_EXTENSIONS:
                        f.unlink()
                        stripped += 1
        print(f"  [sandbox] Stripped {stripped} implementation files from {repo_path.name}")

    def repo_path(self, repo: str) -> Path:
        """Get the sandbox path for a repo."""
        return self.sandbox_root / repo

    def collect(self, op_name: str, repo: str, category: str):
        """Copy generated operator from sandbox back to main workspace."""
        sandbox_op = self.sandbox_root / repo / category / op_name
        target_op = WORKSPACE / repo / category / op_name

        if not sandbox_op.is_dir():
            print(f"  [sandbox] No generated files for {op_name} in {sandbox_op}")
            return

        target_op.mkdir(parents=True, exist_ok=True)
        # Copy all files from sandbox op to main workspace
        for f in sandbox_op.rglob("*"):
            if f.is_file():
                rel = f.relative_to(sandbox_op)
                dest = target_op / rel
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(f, dest)

        print(f"  [sandbox] Collected {op_name} → {target_op}")

    def clean_output(self, op_name: str):
        """Clean output directory for a specific operator within sandbox."""
        output_dir = self.sandbox_root / "output" / op_name
        if output_dir.is_dir():
            shutil.rmtree(output_dir)

    def cleanup(self):
        """Remove all worktrees and the sandbox directory."""
        for main_repo, wt_path in self._worktrees:
            try:
                subprocess.run(
                    ["git", "worktree", "remove", str(wt_path), "--force"],
                    cwd=str(main_repo), capture_output=True, text=True,
                )
            except Exception:
                pass

        if self.sandbox_root.exists():
            shutil.rmtree(self.sandbox_root, ignore_errors=True)

        self._worktrees.clear()
        print(f"  [sandbox] Cleaned up {self.sandbox_root}")
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd /mnt/workspace/code/opensource_skill && python -m pytest tests/fusion_ops/test_sandbox.py -v`
Expected: All tests PASS

- [ ] **Step 5: Commit**

```bash
git add scripts/fusion_ops/experiment/sandbox.py tests/fusion_ops/test_sandbox.py
git commit -m "feat(experiment): add git worktree sandbox isolation"
```

---

### Task 12: CLI — isolate subcommand

**Files:**
- Modify: `scripts/fusion_ops/experiment/__main__.py`

- [ ] **Step 1: Add isolate subcommand**

Add to `__main__.py`:

```python
def cmd_isolate(args):
    """Manage sandbox isolation environments."""
    from .sandbox import Sandbox

    if args.action == "create":
        repos = args.repos.split(",")
        sb = Sandbox(run_id=args.name or "manual", repos=repos,
                     sandbox_root=Path(args.out) if args.out else None)
        path = sb.create()
        print(f"Sandbox created at {path}")

    elif args.action == "collect":
        sb = Sandbox(run_id="", repos=[], sandbox_root=Path(args.sandbox))
        repo, category = args.target.rsplit("/", 2)[-2:]  # e.g. ops-nn/activation
        sb.collect(args.op, repo, category)

    elif args.action == "cleanup":
        sb = Sandbox(run_id="", repos=[], sandbox_root=Path(args.sandbox))
        sb.cleanup()
```

Add argparse:

```python
    p_isolate = sub.add_parser("isolate", help="Manage sandbox isolation environments")
    p_isolate.add_argument("action", choices=["create", "collect", "cleanup"])
    p_isolate.add_argument("--repos", default="ops-math,ops-nn,ops-cv,ops-transformer",
                           help="Comma-separated repos to include")
    p_isolate.add_argument("--out", default=None, help="Sandbox output path")
    p_isolate.add_argument("--name", default=None, help="Sandbox name")
    p_isolate.add_argument("--sandbox", default=None, help="Existing sandbox path")
    p_isolate.add_argument("--op", default=None, help="Operator name (for collect)")
    p_isolate.add_argument("--target", default=None, help="Target repo/category (for collect)")
```

Add to dispatch: `"isolate": cmd_isolate,`

- [ ] **Step 2: Test CLI parses correctly**

Run: `cd /mnt/workspace/code/opensource_skill && python -m scripts.fusion_ops.experiment isolate --help`
Expected: Shows help with create/collect/cleanup actions

- [ ] **Step 3: Commit**

```bash
git add scripts/fusion_ops/experiment/__main__.py
git commit -m "feat(experiment): add isolate CLI subcommand"
```

---

### Task 13: Integration — wire sandbox into generator

**Files:**
- Modify: `scripts/fusion_ops/experiment/generator.py`

- [ ] **Step 1: Add sandbox support to generator**

Modify `generate_ai_version()` in `generator.py` to accept an optional `sandbox` parameter:

```python
def generate_ai_version(
    op: OpEntry, experiment: Experiment,
    sandbox: "Sandbox | None" = None,
) -> dict:
    """Run single-session CLI to generate AI version of operator.

    If sandbox is provided, runs the session in the sandbox directory
    and collects results afterwards.
    """
    from scripts.fusion_ops.generate.pipeline import (
        PipelineConfig, _hide_original, _restore_original,
    )
    from scripts.fusion_ops.experiment.opencode_runner import run_opencode_session

    config = PipelineConfig(
        backend=experiment.backend,
        cann_path=str(experiment.cann),
        target_soc=experiment.target_soc,
        kernel_mode=op.kernel_mode or None,
        hide_original=sandbox is None,  # No need to hide if using sandbox
        anti_reference=True,
        skip_compile=experiment.skip_compile,
    )

    # Only hide original if not using sandbox
    if not sandbox:
        try:
            if config.hide_original:
                _hide_original(op.op_name, op.repo, op.category)
        except Exception as e:
            print(f"  [warn] _hide_original failed for {op.op_name}: {e}")

    # Determine working directory
    cwd = None
    if sandbox:
        cwd = str(sandbox.repo_path(op.repo))
        sandbox.clean_output(op.op_name)

    print(f"  Running session for {op.op_name}...")
    try:
        result = run_opencode_session(
            op.op_name,
            config=config,
            repo=op.repo,
            category=op.category,
            model=experiment.model or None,
        )
    except Exception as e:
        print(f"  [error] Session crashed for {op.op_name}: {e}")
        from scripts.fusion_ops.generate.pipeline import PipelineResult, StepResult
        result = PipelineResult(
            op_name=op.op_name,
            status="FAILED",
            failed_stage="session",
            steps=[StepResult(
                stage="session", success=False,
                errors=[f"CRASH: {e}"], duration=0, log_file="",
            )],
            duration=0,
        )
    finally:
        if sandbox:
            sandbox.collect(op.op_name, op.repo, op.category)
        elif config.hide_original:
            try:
                _restore_original(op.op_name)
            except Exception as e:
                print(f"  [warn] _restore_original failed for {op.op_name}: {e}")

    gen = {
        "status": result.status,
        "failed_stage": result.failed_stage,
        "steps": [
            {"stage": s.stage, "success": s.success, "duration": s.duration,
             "errors": s.errors, "log_file": s.log_file}
            for s in result.steps
        ],
        "duration": result.duration,
    }

    return gen
```

Also modify `_generate_one()` in `__main__.py` to pass sandbox:

```python
def _generate_one(op, exp, sandbox=None):
    """Generate AI version for a single operator (runs in thread pool)."""
    from .generator import snapshot_original, generate_ai_version

    op_output = OUTPUT_DIR / op.op_name
    snapshot_original(op, op_output)
    gen_result = generate_ai_version(op, exp, sandbox=sandbox)
    return op, gen_result
```

- [ ] **Step 2: Verify no import errors**

Run: `cd /mnt/workspace/code/opensource_skill && python -c "from scripts.fusion_ops.experiment.generator import generate_ai_version; print('OK')"`
Expected: `OK`

- [ ] **Step 3: Commit**

```bash
git add scripts/fusion_ops/experiment/generator.py scripts/fusion_ops/experiment/__main__.py
git commit -m "feat(experiment): wire sandbox into generator for isolated execution"
```

---

### Task 14: Integration — wire history + resume into cmd_run

**Files:**
- Modify: `scripts/fusion_ops/experiment/__main__.py`

- [ ] **Step 1: Integrate history and progress tracking into cmd_run**

Update `cmd_run()` to:
1. Create a run_id and run directory
2. Save manifest snapshot and system snapshot
3. Track progress via Progress
4. Save to history on completion

Key additions at the start of `cmd_run()`:

```python
    from .history import create_run_id, capture_system_snapshot, save_run
    from .resume import Progress

    run_id = create_run_id(exp.experiment_id)
    exp_dir = OUTPUT_DIR / "experiments" / run_id
    exp_dir.mkdir(parents=True, exist_ok=True)

    # Save manifest snapshot
    import shutil
    shutil.copy2(Path(args.manifest), exp_dir / "manifest.json")

    # Save system snapshot
    snapshot = capture_system_snapshot()
    snapshot["model"] = exp.model
    snapshot["backend"] = exp.backend
    with open(exp_dir / "system_snapshot.json", "w") as f:
        json.dump(snapshot, f, indent=2)

    # Init progress
    op_names = [op.op_name for op in ops]
    progress = Progress.create(run_id, op_names, exp_dir)
```

Wrap the evaluation loop with progress tracking:

```python
    for op in ops:
        progress.set_current(op.op_name)
        try:
            # ... existing evaluation logic ...
            progress.mark_completed(op.op_name)
        except Exception as e:
            progress.mark_failed(op.op_name, str(e))
```

After completion, save to history:

```python
    progress.finish()
    save_run({
        "run_id": run_id,
        "experiment_id": exp.experiment_id,
        "platform": exp.target_soc,
        "operator_count": len(ops),
        "avg_score": summary.get("avg_score", 0) if summary else 0,
        "git_commit": snapshot.get("git_commit", ""),
    })
    print(f"\nRun saved as: {run_id}")
```

- [ ] **Step 2: Verify CLI still works**

Run: `cd /mnt/workspace/code/opensource_skill && python -m scripts.fusion_ops.experiment run --help`
Expected: Shows help (unchanged from before)

- [ ] **Step 3: Commit**

```bash
git add scripts/fusion_ops/experiment/__main__.py
git commit -m "feat(experiment): integrate history and progress tracking into cmd_run"
```

---

### Task 15: Final verification — run all tests

**Files:** None (verification only)

- [ ] **Step 1: Run all experiment tests**

Run: `cd /mnt/workspace/code/opensource_skill && python -m pytest tests/fusion_ops/test_manifest_builder.py tests/fusion_ops/test_qualifier.py tests/fusion_ops/test_backends.py tests/fusion_ops/test_history.py tests/fusion_ops/test_resume.py tests/fusion_ops/test_sandbox.py -v`
Expected: All tests PASS

- [ ] **Step 2: Run full test suite to check for regressions**

Run: `cd /mnt/workspace/code/opensource_skill && python -m pytest tests/fusion_ops/ -v`
Expected: All tests PASS (including existing tests)

- [ ] **Step 3: Verify all CLI commands parse**

Run:
```bash
cd /mnt/workspace/code/opensource_skill
python -m scripts.fusion_ops.experiment qualify --help
python -m scripts.fusion_ops.experiment history --help
python -m scripts.fusion_ops.experiment compare --help
python -m scripts.fusion_ops.experiment resume --help
python -m scripts.fusion_ops.experiment isolate --help
```
Expected: All show help text

- [ ] **Step 4: Commit any fixes from verification**

```bash
git add -u
git commit -m "fix: address issues found during final verification"
```
