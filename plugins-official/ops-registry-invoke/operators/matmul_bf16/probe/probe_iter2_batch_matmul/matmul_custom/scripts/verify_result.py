#!/usr/bin/python3
# coding=utf-8
# ----------------------------------------------------------------------------------------------------------
# Copyright (c) 2026 Huawei Technologies Co., Ltd.
# BMM (Batch MatMul) BF16 精度验证脚本
# 读取 (batch, M, N) 输出并与 golden torch.bmm 比对
# 容差: rtol=2e-2, atol=2e-2 (spec bf16 标准)
# ----------------------------------------------------------------------------------------------------------

import sys
import numpy as np
import torch

# spec.yaml 精度标准: bf16 rtol=2e-2, atol=2e-2
RTOL = 2e-2
ATOL = 2e-2
DATA_TYPE = np.uint16


def verify_bmm_result(m, n, batch=1):
    """
    验证 BMM 输出:
    - output.bin: (batch, M, N) bf16
    - cpu_output.bin: (batch, M, N) bf16 golden
    """
    output_size = batch * m * n
    output = np.fromfile("./output/output.bin", dtype=DATA_TYPE)
    golden = np.fromfile("./output/cpu_output.bin", dtype=DATA_TYPE)

    if output.size != golden.size:
        raise ValueError(f"NPU output size ({output.size}) != CPU output size ({golden.size})")

    npu_output_tensor = torch.from_numpy(output).view(torch.bfloat16).reshape(batch, m, n)
    golden_tensor = torch.from_numpy(golden).view(torch.bfloat16).reshape(batch, m, n)

    print(f"\n[verify] BMM shape=({batch}, {m}, {n}), total elements={output_size}")
    print(f"  rtol={RTOL}, atol={ATOL}")

    # 逐元素比对
    diff = npu_output_tensor.float() - golden_tensor.float()
    abs_err = diff.abs()
    denom = golden_tensor.float().abs().clamp_min(1e-8)
    rel_err = abs_err / denom

    print(f"  abs_err: max={abs_err.max().item():.6e}, mean={abs_err.mean().item():.6e}")
    print(f"  rel_err: max={rel_err.max().item():.6e}")

    # 逐 batch 统计
    for b in range(batch):
        batch_abs = abs_err[b].max().item()
        batch_rel = rel_err[b].max().item()
        print(f"  batch[{b}]: max_abs_err={batch_abs:.6e}, max_rel_err={batch_rel:.6e}")

    # 打印部分数据
    cr = min(4, m)
    cc = min(4, n)
    for b in range(min(2, batch)):
        print(f"  golden batch[{b}] top-left {cr}x{cc}:")
        print(f"    {golden_tensor[b, :cr, :cc]}")
        print(f"  npu batch[{b}] top-left {cr}x{cc}:")
        print(f"    {npu_output_tensor[b, :cr, :cc]}")

    # torch.allclose 验证
    result = torch.allclose(golden_tensor, npu_output_tensor, rtol=RTOL, atol=ATOL, equal_nan=True)

    # 自定义逐元素检查（更严格）
    over_tol_count = (abs_err > ATOL).sum().item()
    over_rtol_count = ((abs_err > RTOL * denom.abs()).sum().item())
    print(f"  count(|abs_err| > {ATOL}): {over_tol_count} / {output_size}")
    print(f"  count(|abs_err| > rtol*|golden|): {over_rtol_count} / {output_size}")

    return result


if __name__ == "__main__":
    if len(sys.argv) < 3:
        print("Usage: python3 verify_result.py M N [batch]")
        sys.exit(1)

    m = int(sys.argv[1])
    n = int(sys.argv[2])
    batch = int(sys.argv[3]) if len(sys.argv) >= 4 else 1

    try:
        res = verify_bmm_result(m, n, batch=batch)
        if not res:
            raise ValueError("[ERROR] NPU results differ from CPU (rtol/atol exceeded).\n")
        print(f"\n[PASS] BMM NPU results are consistent with CPU (B={batch}, M={m}, N={n}).\n")
    except Exception as e:
        print(e)
        sys.exit(1)