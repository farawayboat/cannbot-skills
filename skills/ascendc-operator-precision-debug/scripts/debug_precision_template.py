#!/usr/bin/env python3
# Copyright (c) 2026 Huawei Technologies Co., Ltd.
# Licensed under the CANN Open Software License Agreement Version 2.0.
"""AscendC 算子精度调试分析模板。
使用方式：复制到 csrc/ops/<op_name>/test/debug_<op_name>_precision.py，
替换所有 {{PLACEHOLDER}} 后运行。
"""

import glob
import logging
import os
import sys

import torch
import torch_npu

_LOG = logging.getLogger(__name__)


def _ensure_ascend_kernel() -> None:
    try:
        import ascend_kernel  # noqa: F401
    except ImportError as exc:
        script_dir = os.path.dirname(os.path.abspath(__file__))
        project_root = os.path.join(script_dir, "..", "..", "..", "..")
        lib_pattern = os.path.join(
            project_root, "python/ascend_kernel/ascend_kernel/lib/*.so"
        )
        lib_files = glob.glob(lib_pattern)
        if lib_files:
            torch.ops.load_library(lib_files[0])
        else:
            _LOG.error("Cannot find ascend_kernel library")
            raise ImportError("Cannot find ascend_kernel library") from exc


_ensure_ascend_kernel()

device = torch.device("npu:0")

# ========== 配置区 — 按实际算子修改 ==========
OP_NAME = "{{OP_NAME}}"
FAIL_SHAPE = ({{FAIL_SHAPE}})  # 填入失败的 shape，如 (4, 128, 256)
FAIL_DTYPE = torch.float16  # 填入失败的 dtype
INPUT_LOW = {{INPUT_LOW}}  # 输入域下界, 如 0.0
INPUT_HIGH = {{INPUT_HIGH}}  # 输入域上界, 如 10.0

THRESHOLD = {
    torch.float16: 1e-3,
    torch.float32: 1e-5,
    torch.bfloat16: 1e-2,
}


def npu_call(x):
    """NPU 算子调用 — 替换为实际调用"""
    return torch.ops.npu.{{OP_NAME}}(x)


def cpu_ref(x, dtype):
    """CPU 参考实现 — 替换为实际参考"""
    return torch.{{OP_NAME}}(x.cpu().float()).to(dtype)


def gen_input(shape, dtype, mode="random"):
    if mode == "random":
        return (
            torch.rand(shape, dtype=torch.float32, device=device)
            * (INPUT_HIGH - INPUT_LOW)
            + INPUT_LOW
        ).to(dtype)
    if mode == "ones":
        return torch.ones(shape, dtype=dtype, device=device) * (INPUT_LOW + 1.0)
    if mode == "arange":
        n = 1
        for s in shape:
            n *= s
        return (
            torch.arange(n, dtype=torch.float32, device=device).reshape(shape)
            / n
            * (INPUT_HIGH - INPUT_LOW)
            + INPUT_LOW
        ).to(dtype)
    raise ValueError(f"unknown mode: {mode}")


def analyze(npu_out, cpu_out, tag=""):
    npu_cpu = npu_out.cpu().float()
    ref = cpu_out.float()
    abs_err = (npu_cpu - ref).abs()
    rel_err = abs_err / ref.abs().clamp(min=1e-12)

    _LOG.info("\n%s", "=" * 50)
    _LOG.info("  %s  shape=%s  dtype=%s", tag, tuple(npu_out.shape), npu_out.dtype)
    _LOG.info("%s", "=" * 50)
    _LOG.info("  MaxAbsErr : %.6e", abs_err.max().item())
    _LOG.info("  MeanAbsErr: %.6e", abs_err.mean().item())
    _LOG.info("  MaxRelErr : %.6e", rel_err.max().item())
    _LOG.info("  MeanRelErr: %.6e", rel_err.mean().item())

    cos_sim = torch.nn.functional.cosine_similarity(
        npu_cpu.flatten().unsqueeze(0), ref.flatten().unsqueeze(0)
    ).item()
    _LOG.info("  CosineSim : %.8f", cos_sim)

    all_zero = (npu_cpu == 0).all().item()
    has_nan = torch.isnan(npu_cpu).any().item()
    has_inf = torch.isinf(npu_cpu).any().item()
    if all_zero:
        _LOG.warning("  输出全零!")
    if has_nan:
        _LOG.warning("  输出含 NaN!")
    if has_inf:
        _LOG.warning("  输出含 Inf!")

    thr = THRESHOLD.get(FAIL_DTYPE, 1e-3)
    fail_mask = abs_err > thr
    if not fail_mask.any():
        _LOG.info("  所有元素在阈值 %s 内", thr)
        return

    total = abs_err.numel()
    fail_count = fail_mask.sum().item()
    _LOG.info(
        "\n  错误元素: %s/%s (%.2f%%)", fail_count, total, 100 * fail_count / total
    )

    flat_fails = fail_mask.flatten().nonzero().squeeze(-1)
    first = flat_fails[0].item()
    coord = torch.nonzero(fail_mask)[0].tolist()
    _LOG.info("  首错线性下标: %s  多维坐标: %s", first, coord)
    _LOG.info(
        "    NPU=%.6e  REF=%.6e  AbsErr=%.6e",
        npu_cpu.flatten()[first].item(),
        ref.flatten()[first].item(),
        abs_err.flatten()[first].item(),
    )

    if flat_fails.numel() > 2:
        diffs = flat_fails[1:] - flat_fails[:-1]
        uniq = diffs.unique()
        if uniq.numel() <= 5:
            _LOG.info("  错误间隔: %s → 可能存在周期性!", uniq.tolist())


def _run_main_scenarios() -> None:
    x = gen_input(FAIL_SHAPE, FAIL_DTYPE, "random")
    out = npu_call(x)
    ref = cpu_ref(x, FAIL_DTYPE)
    analyze(out, ref, tag="[随机输入]")

    for mode in ("ones", "arange"):
        xi = gen_input(FAIL_SHAPE, FAIL_DTYPE, mode)
        oi = npu_call(xi)
        ri = cpu_ref(xi, FAIL_DTYPE)
        analyze(oi, ri, tag=f"[{mode}输入]")

    small_shapes = [(32,), (256,), (1024,), (4096,)]
    for ss in small_shapes:
        try:
            xs = gen_input(ss, FAIL_DTYPE, "random")
            os_ = npu_call(xs)
            rs = cpu_ref(xs, FAIL_DTYPE)
            analyze(os_, rs, tag=f"[shape={ss}]")
        except Exception as e:
            _LOG.warning("shape=%s 执行失败: %s", ss, e)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    _LOG.info("===== %s 精度调试 =====\n", OP_NAME)
    _run_main_scenarios()
    _LOG.info("\n===== 分析完成 =====")
