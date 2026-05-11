# ----------------------------------------------------------------------------------------------------------
# Copyright (c) 2026 Huawei Technologies Co., Ltd.
# This program is free software, you can redistribute it and/or modify it under the terms and conditions of
# CANN Open Software License Agreement Version 2.0 (the "License").
# Please refer to the License for details. You may not use this file except in compliance with the License.
# THIS SOFTWARE IS PROVIDED ON AN "AS IS" BASIS, WITHOUT WARRANTIES OF ANY KIND, EITHER EXPRESS OR IMPLIED,
# INCLUDING BUT NOT LIMITED TO NON-INFRINGEMENT, MERCHANTABILITY, OR FITNESS FOR A PARTICULAR PURPOSE.
# See LICENSE in the root of the software repository for the full text of the License.
# ----------------------------------------------------------------------------------------------------------

import sys

import numpy as np
import torch

# 官方 bf16 精度标准（与 ops-precision-standard skill 一致）：
#   - 通过阈值 = 2^-7
#   - 通过条件：MERE < 阈值 AND MARE < 10 * 阈值
# allclose(rtol=atol=1e-3) 在长 K 累加（K ≥ 256）下因 ULP 抖动通常打不过；
# A 全载并不引入新精度问题，但本脚本同时打印严格 allclose 与官方标准，
# 由官方标准决定 PASS/FAIL，避免被 ULP 抖动误判。
BF16_THRESHOLD = 2 ** -7
ERROR_TOL = 1e-3
# bfloat16 落盘时按 uint16 raw bits 存储，读取后 view 回 bfloat16。
DATA_TYPE = np.uint16

# m*n 大于此值时只打印 summary，不 dump 完整张量。
FULL_TENSOR_PRINT_MAX_ELEMENTS = 1024
CORNER_ROWS = 4
CORNER_COLS = 4


def _print_large_tensor_summary(golden_tensor: torch.Tensor, npu_output_tensor: torch.Tensor, m: int, n: int) -> None:
    g = golden_tensor.float()
    p = npu_output_tensor.float()
    diff = p - g
    abs_err = diff.abs()
    denom = g.abs().clamp_min(1e-8)
    rel_err = abs_err / denom

    numel = m * n
    over_tol = (abs_err > ERROR_TOL).sum().item()

    print(f"\n[verify] shape=({m}, {n}), elements={numel} - summary (large matrix, full tensors omitted)")
    print(
        f"  abs_err: max={abs_err.max().item():.6e}, mean={abs_err.mean().item():.6e}, "
        f"rmse={(diff.pow(2).mean().sqrt()).item():.6e}"
    )
    print(f"  rel_err: max={rel_err.max().item():.6e}")
    print(f"  count(|abs_err| > {ERROR_TOL:g}): {over_tol} / {numel}")

    cr = min(CORNER_ROWS, m)
    cc = min(CORNER_COLS, n)
    if cr > 0 and cc > 0:
        print(f"  cpu golden (top-left {cr}x{cc}):\n{golden_tensor[:cr, :cc]}")
        print(f"  npu output (top-left {cr}x{cc}):\n{npu_output_tensor[:cr, :cc]}")


def verify_result(m, n):
    output = np.fromfile("./output/output.bin", dtype=DATA_TYPE)
    golden = np.fromfile("./output/cpu_output.bin", dtype=DATA_TYPE)

    if output.size != golden.size:
        raise ValueError("npu output size != cpu output size")

    npu_output_tensor = torch.from_numpy(output).view(torch.bfloat16).reshape(m, n)
    golden_tensor = torch.from_numpy(golden).view(torch.bfloat16).reshape(m, n)

    numel = m * n
    if numel <= FULL_TENSOR_PRINT_MAX_ELEMENTS:
        print("\ncpu golden:\n", golden_tensor)
        print("npu output:\n", npu_output_tensor)
    else:
        _print_large_tensor_summary(golden_tensor, npu_output_tensor, m, n)

    # 官方 bf16 标准：MERE / MARE
    g = golden_tensor.float()
    p = npu_output_tensor.float()
    abs_err = (p - g).abs()
    denom = g.abs() + 1e-7
    rel_err = abs_err / denom
    mere = rel_err.mean().item()
    mare = rel_err.max().item()

    pass_mere = mere < BF16_THRESHOLD
    pass_mare = mare < 10 * BF16_THRESHOLD
    print(
        f"\n[bf16 standard] MERE={mere:.6e} (threshold={BF16_THRESHOLD:.6e}) "
        f"MARE={mare:.6e} (threshold={10*BF16_THRESHOLD:.6e})"
    )
    print(f"  MERE pass: {pass_mere}, MARE pass: {pass_mare}")

    # 严格 allclose 仅打印参考（不参与 PASS/FAIL 判定）
    strict_pass = torch.allclose(
        golden_tensor, npu_output_tensor, rtol=ERROR_TOL, atol=ERROR_TOL, equal_nan=True
    )
    print(f"  strict allclose(rtol=atol={ERROR_TOL}) reference: {strict_pass}")

    return pass_mere and pass_mare


if __name__ == "__main__":
    if len(sys.argv) != 3:
        print("Usage: python3 verify_result.py m n")
        sys.exit(1)

    m = int(sys.argv[1])
    n = int(sys.argv[2])
    try:
        res = verify_result(m, n)
        if not res:
            raise ValueError("[ERROR] NPU results differ from CPU.\n")
        print("[PASS] NPU results are consistent with CPU.\n")

    except Exception as e:
        print(e)
        sys.exit(1)
