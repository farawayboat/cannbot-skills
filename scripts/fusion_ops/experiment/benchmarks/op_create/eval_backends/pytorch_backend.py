"""PyTorch + torch_npu backend for op_create benchmarking on Ascend910b."""

from __future__ import annotations

import json
import os
import subprocess
import tempfile
from pathlib import Path
from typing import TYPE_CHECKING

import numpy as np

from scripts.fusion_ops.config import cfg
from scripts.fusion_ops.experiment.benchmarks.op_create.eval_backends.base import (
    BuildResult,
    EvalBackend,
    PerfResult,
    PrecisionResult,
)
from scripts.fusion_ops.experiment.benchmarks.op_create.precision import (
    compute_golden,
    compute_metrics,
)

if TYPE_CHECKING:
    from scripts.fusion_ops.experiment.manifest import Experiment, OpEntry


WORKSPACE = cfg.workspace_root

DTYPE_MAP: dict[str, str] = {
    "fp16": "torch.float16",
    "fp32": "torch.float32",
    "bf16": "torch.bfloat16",
}

NP_DTYPE_MAP: dict[str, type] = {
    "fp16": np.float16,
    "fp32": np.float32,
    "bf16": np.float32,
}

_PASS_THRESHOLD = 0.9999
_PASS_MARGINAL_THRESHOLD = 0.999
_MARGINAL_THRESHOLD = 0.99

_WARMUP_ITERS = 10
_BENCH_ITERS = 100


class PytorchBackend(EvalBackend):
    """Evaluation backend for Ascend910b operators using PyTorch + torch_npu."""

    def __init__(self, experiment: "Experiment") -> None:
        super().__init__(experiment)

    def build(self, op: "OpEntry") -> BuildResult:
        repo_path = cfg.repos.get(op.repo, WORKSPACE / op.repo)
        soc = self.experiment.target_soc
        cann = self.experiment.cann

        cmd = (
            f"bash build.sh --pkg"
            f" --soc={soc}"
            f" --ops={op.op_name}"
            f" --vendor_name=ai_generated"
            f" -j16"
        )
        env = {**os.environ, "ASCEND_HOME_PATH": str(cann)}

        try:
            proc = subprocess.run(
                cmd,
                shell=True,
                cwd=str(repo_path),
                capture_output=True,
                text=True,
                timeout=600,
                env=env,
            )
        except subprocess.TimeoutExpired:
            return BuildResult(success=False, log="Build timed out after 600s")

        log = ((proc.stdout or "") + (proc.stderr or ""))[-2000:]
        if proc.returncode != 0:
            return BuildResult(success=False, log=log)

        return BuildResult(success=True, log=log)

    def run_perf(self, op: "OpEntry", shape: list, dtype: str) -> PerfResult:
        script = self._generate_bench_script(op_name=op.op_name, shape=shape, dtype=dtype)
        raw = self._run_bench_script(script)

        if raw["status"] != "OK":
            return PerfResult(shape=shape, dtype=dtype, status=raw["status"], elapsed_ms=None)

        return PerfResult(shape=shape, dtype=dtype, status="OK", elapsed_ms=raw.get("elapsed_ms"))

    def run_precision(self, op: "OpEntry", shape: list, dtype: str) -> PrecisionResult:
        script = self._generate_bench_script(op_name=op.op_name, shape=shape, dtype=dtype)
        raw = self._run_bench_script(script)

        if raw["status"] != "OK":
            return PrecisionResult(verdict="FAIL", shape=shape, dtype=dtype)

        np_dtype = NP_DTYPE_MAP.get(dtype, np.float32)
        output_arr = np.array(raw.get("output", []), dtype=np_dtype)
        input_arr = np.array(raw.get("input", []), dtype=np_dtype)

        golden = compute_golden(op.op_name, input_arr)
        if golden is None:
            return PrecisionResult(verdict="FAIL", shape=shape, dtype=dtype)

        metrics = compute_metrics(output_arr, golden)
        cos_sim = metrics.get("cos_sim", 0.0)

        if cos_sim >= _PASS_THRESHOLD:
            verdict = "PASS"
        elif cos_sim >= _PASS_MARGINAL_THRESHOLD:
            verdict = "PASS_MARGINAL"
        elif cos_sim >= _MARGINAL_THRESHOLD:
            verdict = "MARGINAL"
        else:
            verdict = "FAIL"

        return PrecisionResult(
            verdict=verdict,
            generated_vs_golden=metrics,
            shape=shape,
            dtype=dtype,
        )

    def _generate_bench_script(self, op_name: str, shape: list, dtype: str) -> str:
        torch_dtype = DTYPE_MAP.get(dtype, "torch.float32")
        shape_repr = repr(shape)

        script = f'''\
import json
import sys
import torch
import torch_npu  # noqa: F401

WARMUP = {_WARMUP_ITERS}
ITERS = {_BENCH_ITERS}
SHAPE = {shape_repr}
DTYPE = {torch_dtype}
OP_NAME = {op_name!r}

op_fn = None

_SIMPLE_OPS = {{
    "rsqrt": lambda x: torch.rsqrt(x),
    "sqrt": lambda x: torch.sqrt(x),
    "sin": lambda x: torch.sin(x),
    "log": lambda x: torch.log(x),
    "square": lambda x: x * x,
    "relu": lambda x: torch.relu(x),
    "sigmoid": lambda x: torch.sigmoid(x),
    "gelu": lambda x: torch.nn.functional.gelu(x),
    "elu": lambda x: torch.nn.functional.elu(x),
    "silu": lambda x: torch.nn.functional.silu(x),
    "leaky_relu": lambda x: torch.nn.functional.leaky_relu(x),
    "softmax": lambda x: torch.softmax(x, dim=-1),
    "squared_relu": lambda x: torch.relu(x) ** 2,
    "rms_norm": lambda x: torch_npu.npu_rms_norm(x, torch.ones(x.shape[-1], dtype=x.dtype, device=x.device))[0],
}}
op_fn = _SIMPLE_OPS.get(OP_NAME)

if op_fn is None:
    npu_fn = getattr(torch_npu, f"npu_{{OP_NAME}}", None)
    if npu_fn is not None:
        def _wrap_npu(x, _fn=npu_fn):
            result = _fn(x)
            return result[0] if isinstance(result, (tuple, list)) else result
        op_fn = _wrap_npu

if op_fn is None:
    fn_fn = getattr(torch.nn.functional, OP_NAME, None)
    if fn_fn is not None:
        op_fn = fn_fn

if op_fn is None:
    torch_fn = getattr(torch, OP_NAME, None)
    if callable(torch_fn):
        op_fn = torch_fn

if op_fn is None:
    print(json.dumps({{"status": "FAILED", "error": f"No callable found for op: {{OP_NAME}}"}}))
    sys.exit(1)

device = "npu:0"
x = torch.randn(SHAPE, dtype=DTYPE, device=device)

for _ in range(WARMUP):
    _ = op_fn(x)
torch.npu.synchronize()

start_evt = torch.npu.Event(enable_timing=True)
end_evt = torch.npu.Event(enable_timing=True)

start_evt.record()
for _ in range(ITERS):
    out = op_fn(x)
end_evt.record()
torch.npu.synchronize()

elapsed_ms = start_evt.elapsed_time(end_evt)

x_list = x.cpu().float().flatten().tolist()
out_list = out.cpu().float().flatten().tolist()

print(json.dumps({{
    "status": "OK",
    "elapsed_ms": elapsed_ms,
    "input": x_list,
    "output": out_list,
}}))
'''
        return script

    def _run_bench_script(self, script: str) -> dict:
        tmp_path: str | None = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="w",
                suffix=".py",
                delete=False,
                prefix="pytorch_bench_",
            ) as f:
                f.write(script)
                tmp_path = f.name

            try:
                proc = subprocess.run(
                    ["python", tmp_path],
                    capture_output=True,
                    text=True,
                    timeout=120,
                )
            except subprocess.TimeoutExpired:
                return {"status": "TIMEOUT"}

            if proc.returncode != 0:
                return {"status": "FAILED", "error": (proc.stderr or "")[-1000:]}

            try:
                data = json.loads(proc.stdout.strip())
            except (json.JSONDecodeError, ValueError) as exc:
                return {
                    "status": "FAILED",
                    "error": f"JSON parse error: {exc}. stdout={proc.stdout[:500]!r}",
                }

            return data
        finally:
            if tmp_path is not None:
                _safe_unlink(tmp_path)


def _safe_unlink(path: str) -> None:
    try:
        Path(path).unlink()
    except OSError:
        pass
