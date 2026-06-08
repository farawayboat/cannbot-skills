# ----------------------------------------------------------------------------------------------------------
# Copyright (c) 2026 Huawei Technologies Co., Ltd.
# This program is free software, you can redistribute it and/or modify it under the terms and conditions of
# CANN Open Software License Agreement Version 2.0 (the "License").
# Please refer to the License for details. You may not use this file except in compliance with the License.
# THIS SOFTWARE IS PROVIDED ON AN "AS IS" BASIS, WITHOUT WARRANTIES OF ANY KIND, EITHER EXPRESS OR IMPLIED,
# INCLUDING BUT NOT LIMITED TO NON-INFRINGEMENT, MERCHANTABILITY, OR FITNESS FOR A PARTICULAR PURPOSE.
# See LICENSE in the root of the software repository for the full text of the License.
# ----------------------------------------------------------------------------------------------------------
"""
CPU Golden 计算模块 - matmul_bf16

提供算子参考实现的 CPU 端计算，用于精度比对。

Golden 策略 (TEST.md §5, spec.yaml math_semantics.reference_oracle):
  - oracle: torch.matmul
  - 输入以 bfloat16 生成
  - 计算路径: bf16 → f32 上转换 → torch.matmul(f32) → f32 结果 cast 回 bf16
  - 这与算子实现路径一致 (L0C fp32 累加 + Fixpipe 输出 cast 回 bf16)

transB 语义:
  - transB=true (唯一支持): 数学运算为 C = A × B (标准矩阵乘法)
  - transB=false (不支持): 仅路由验证
  - golden 对两种情况均为 torch.matmul(x1, x2)
"""

import torch
import math


def compute_golden_matmul(x1: torch.Tensor, x2: torch.Tensor) -> torch.Tensor:
    """
    计算 BF16 矩阵乘法的 golden 结果: C = A × B

    实现路径 (与算子 L0C fp32 累加路径一致):
      1. bf16 输入 → f32 上转换
      2. torch.matmul(f32) 精度计算
      3. f32 结果 → bf16 下转换

    参数:
        x1: 左矩阵 A, shape (M, K) 或 (B, M, K), dtype=bfloat16
        x2: 右矩阵 B, shape (K, N) 或 (B, K, N), dtype=bfloat16

    返回:
        输出矩阵 C, shape (M, N) 或 (B, M, N), dtype=bfloat16

    注意:
        transB=true 和 transB=false 的 golden 结果均为 torch.matmul(x1, x2),
        因为 transB 是数据布局标志而非数学转置标志。
    """
    # bf16 → f32 上转换 (保证累加精度, 与算子 L0C fp32 累加一致)
    x1_f32 = x1.float()
    x2_f32 = x2.float()

    # f32 精度矩阵乘法
    result_f32 = torch.matmul(x1_f32, x2_f32)

    # f32 → bf16 下转换 (与算子 Fixpipe 输出 cast 回 bf16 一致)
    result_bf16 = result_f32.bfloat16()

    return result_bf16


# ============================================================================
# 特殊数据生成辅助函数
# ============================================================================

def generate_bf16_data(shape, low, high, seed=42, dtype=torch.bfloat16):
    """
    生成 BF16 随机数据

    参数:
        shape: tensor shape
        low, high: 值范围 (low==high 时为定点值)
        seed: 随机种子
        dtype: 数据类型

    返回:
        torch.Tensor on CPU
    """
    if low == high:
        # 定点值: 所有元素相同
        return torch.full(shape, low, dtype=dtype)
    else:
        # 使用 float32 生成随机数再转 bf16, 避免 bf16 直接 randn 精度问题
        gen = torch.Generator().manual_seed(seed)
        data_f32 = torch.empty(shape, dtype=torch.float32).uniform_(low, high, generator=gen)
        return data_f32.bfloat16()


def inject_nan_one_element(tensor, seed=999):
    """注入 1 个 NaN 元素到 tensor"""
    if tensor.numel() == 0:
        return tensor
    gen = torch.Generator().manual_seed(seed)
    pos = torch.randint(0, tensor.numel(), (1,), generator=gen).item()
    tensor_flat = tensor.flatten()
    tensor_flat[pos] = torch.tensor(float('nan'), dtype=tensor.dtype)
    return tensor_flat.reshape(tensor.shape)


def inject_inf_one_element(tensor, seed=998):
    """注入 1 个 Inf 元素到 tensor"""
    if tensor.numel() == 0:
        return tensor
    gen = torch.Generator().manual_seed(seed)
    pos = torch.randint(0, tensor.numel(), (1,), generator=gen).item()
    tensor_flat = tensor.flatten()
    tensor_flat[pos] = torch.tensor(float('inf'), dtype=tensor.dtype)
    return tensor_flat.reshape(tensor.shape)


def fill_bf16_min_normal(shape, dtype=torch.bfloat16):
    """填充 bf16 最小正规数 (~1.175e-38)"""
    # bf16 min normal: 0x0080 → ~1.175e-38
    # 在 PyTorch 中用 torch.finfo(torch.bfloat16).tiny
    min_normal = torch.finfo(torch.bfloat16).tiny
    return torch.full(shape, min_normal, dtype=dtype)


def fill_bf16_max_normal(shape, dtype=torch.bfloat16):
    """填充 bf16 最大正规数 (~3.389e38)"""
    # bf16 max normal: 0x7F7F → ~3.389e38
    max_normal = torch.finfo(torch.bfloat16).max
    return torch.full(shape, max_normal, dtype=dtype)


# ============================================================================
# Golden 正确性自测
# ============================================================================

def test_golden_correctness() -> bool:
    """验证 golden 函数本身的正确性"""
    test_cases = [
        {
            "name": "2x2 单位矩阵乘法",
            "x1": torch.tensor([[1.0, 0.0], [0.0, 1.0]], dtype=torch.bfloat16),
            "x2": torch.tensor([[1.0, 2.0], [3.0, 4.0]], dtype=torch.bfloat16),
            "expected": torch.tensor([[1.0, 2.0], [3.0, 4.0]], dtype=torch.bfloat16),
        },
        {
            "name": "2x3 x 3x2 非对称 shape",
            "x1": torch.tensor([[1.0, 2.0, 3.0], [4.0, 5.0, 6.0]], dtype=torch.bfloat16),
            "x2": torch.tensor([[1.0, 0.0], [0.0, 1.0], [0.0, 0.0]], dtype=torch.bfloat16),
            "expected": torch.tensor([[1.0, 2.0], [4.0, 5.0]], dtype=torch.bfloat16),
        },
        {
            "name": "零矩阵乘法 (zero_propagation)",
            "x1": torch.zeros(16, 16, dtype=torch.bfloat16),
            "x2": generate_bf16_data((16, 16), -1.0, 1.0, 100),
            "expect_zero": True,  # 期望输出全零
        },
        {
            "name": "3D batch matmul",
            "x1": torch.tensor([
                [[1.0, 0.0], [0.0, 1.0]],  # batch 0: I
                [[0.0, 1.0], [1.0, 0.0]],  # batch 1: swap
            ], dtype=torch.bfloat16),
            "x2": torch.tensor([
                [[2.0, 3.0], [4.0, 5.0]],  # batch 0
                [[6.0, 7.0], [8.0, 9.0]],  # batch 1
            ], dtype=torch.bfloat16),
            "expected": torch.tensor([
                [[2.0, 3.0], [4.0, 5.0]],
                [[8.0, 9.0], [6.0, 7.0]],
            ], dtype=torch.bfloat16),
        },
        {
            "name": "大K定点值 accumulator 验证 (缩小K=64)",
            "x1": torch.full((1, 64), 0.001, dtype=torch.bfloat16),
            "x2": torch.full((64, 1), 0.001, dtype=torch.bfloat16),
            # 期望: C ≈ 64 * 0.001 * 0.001 = 0.000064
            "expected_approx": 64 * 0.001 * 0.001,
        },
    ]

    all_passed = True
    for tc in test_cases:
        result = compute_golden_matmul(tc["x1"], tc["x2"])

        if "expect_zero" in tc:
            # zero_propagation: 验证输出全零
            passed = torch.all(result == 0).item()
            print(f"  {tc['name']}: {'PASS' if passed else 'FAIL'} (zero_propagation)")
        elif "expected_approx" in tc:
            # 近似值验证 (bf16 精度范围内)
            expected_val = tc["expected_approx"]
            actual_val = result.item()
            rel_err = abs(actual_val - expected_val) / (abs(expected_val) + 1e-7)
            passed = rel_err < 0.02 or abs(actual_val - expected_val) < 0.02
            print(f"  {tc['name']}: expected≈{expected_val:.6f}, actual={actual_val:.6f}, "
                  f"rel_err={rel_err:.2e} — {'PASS' if passed else 'FAIL'}")
        else:
            # 精确比对 (bf16 精度范围内)
            expected = tc["expected"]
            # bf16 比对: 使用 rtol=0.02, atol=0.02 (spec.yaml)
            passed = torch.allclose(result, expected, rtol=0.02, atol=0.02)
            if not passed:
                max_diff = (result.float() - expected.float()).abs().max().item()
                print(f"  {tc['name']}: FAIL (max_diff={max_diff:.6e})")
            else:
                print(f"  {tc['name']}: PASS")

        all_passed = all_passed and passed

    return all_passed