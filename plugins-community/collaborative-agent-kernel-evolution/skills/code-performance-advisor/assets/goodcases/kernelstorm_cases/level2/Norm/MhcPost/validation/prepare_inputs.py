# ----------------------------------------------------------------------------------------------------------
# Copyright (c) 2026 Huawei Technologies Co., Ltd.
# This program is free software, you can redistribute it and/or modify it under the terms and conditions of
# CANN Open Software License Agreement Version 2.0 (the "License").
# Please refer to the License for details. You may not use this file except in compliance with the License.
# THIS SOFTWARE IS PROVIDED ON AN "AS IS" BASIS, WITHOUT WARRANTIES OF ANY KIND, EITHER EXPRESS OR IMPLIED,
# INCLUDING BUT NOT LIMITED TO NON-INFRINGEMENT, MERCHANTABILITY, OR FITNESS FOR A PARTICULAR PURPOSE.
# See LICENSE in the root of the software repository for the full text of the License.
# ----------------------------------------------------------------------------------------------------------

import ast
import os
import torch


def _ensure_current_npu_context(device):
    """Optionally align current NPU device/context with `device`.

    In profiling-based harnesses, changing device/context inside prepare_inputs
    can create stream/context mismatches. Disabled by default.
    Enable via env: AICG_PREPARE_INPUTS_SET_DEVICE=1
    """

    if os.environ.get("AICG_PREPARE_INPUTS_SET_DEVICE", "0") not in {"1", "true", "TRUE", "yes", "YES"}:
        return

    try:
        if device is None:
            return
        dev = device if isinstance(device, torch.device) else torch.device(device)
        if getattr(dev, "type", None) != "npu":
            return
        if dev.index is None:
            return
        torch.npu.set_device(dev.index)
    except Exception:
        return


def _parse_int(value, default: int) -> int:
    try:
        if value is None:
            return int(default)
        if isinstance(value, str) and value.strip() == "":
            return int(default)
        return int(value)
    except Exception:
        return int(default)


def _parse_dtype(value, default: str):
    dtype_str = value if (value is not None and str(value).strip() != "") else default
    return getattr(torch, str(dtype_str))


def _parse_input_type(value, default: str = "rand") -> str:
    s = str(value) if value is not None else default
    s = s.strip()
    return s if s else default


def _create_tensor(shape, *, device, dtype, kind: str):
    """Create tensor robustly for NPU/perf capture.

    When target is NPU, create on CPU first then transfer via .to(device).
    """
    # NOTE: For mixed precision cases (e.g., bfloat16 inputs), some PyTorch
    # builds/environments can be flaky when directly creating random tensors in
    # bf16/fp16 on CPU. We generate in float32 then cast.
    try:
        if kind == "rand":
            base = torch.randn(shape, dtype=torch.float32)
            t = base.to(dtype)
        elif kind == "ones":
            t = torch.ones(shape, dtype=dtype)
        elif kind == "zeros":
            t = torch.zeros(shape, dtype=dtype)
        else:
            raise ValueError(f"unknown tensor kind: {kind}")
    except Exception:
        # Conservative fallback: always build in float32 and cast.
        if kind == "rand":
            base = torch.randn(shape, dtype=torch.float32)
        elif kind == "ones":
            base = torch.ones(shape, dtype=torch.float32)
        elif kind == "zeros":
            base = torch.zeros(shape, dtype=torch.float32)
        else:
            raise
        t = base.to(dtype)

    if device is None:
        return t.contiguous()

    dev = device if isinstance(device, torch.device) else torch.device(device)
    if getattr(dev, "type", None) == "npu":
        _ensure_current_npu_context(dev)

    return t.contiguous().to(dev, non_blocking=False)


def get_inputs(param, device=None):
    """Generate inputs for mhc_post.

    Expected columns in test_cases.csv (all optional; defaults provided):
    - batch_size, seq_len, hc, dim
    - x_dtype, residual_dtype, post_dtype, comb_dtype
    - input_type: rand|ones|zeros
    """
    _ensure_current_npu_context(device)

    batch_size = _parse_int(param.get("batch_size"), 2)
    seq_len = _parse_int(param.get("seq_len"), 4096)
    hc = _parse_int(param.get("hc"), 4)
    dim = _parse_int(param.get("dim"), 2048)

    input_type = _parse_input_type(param.get("input_type"), "rand")

    x_dtype = _parse_dtype(param.get("x_dtype"), "bfloat16")
    residual_dtype = _parse_dtype(param.get("residual_dtype"), "bfloat16")
    post_dtype = _parse_dtype(param.get("post_dtype"), "bfloat16")
    comb_dtype = _parse_dtype(param.get("comb_dtype"), "float32")

    x = _create_tensor((batch_size, seq_len, dim), device=device, dtype=x_dtype, kind=input_type)
    residual = _create_tensor((batch_size, seq_len, hc, dim), device=device, dtype=residual_dtype, kind=input_type)
    post = _create_tensor((batch_size, seq_len, hc), device=device, dtype=post_dtype, kind=input_type)
    comb = _create_tensor((batch_size, seq_len, hc, hc), device=device, dtype=comb_dtype, kind=input_type)

    # NOTE: must return a list/tuple of positional args
    return [x, residual, post, comb]


def get_init_inputs(param, device=None):
    _ensure_current_npu_context(device)
    return []
