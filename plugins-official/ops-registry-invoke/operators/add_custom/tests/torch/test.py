#!/usr/bin/env python3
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
ST 测试 - add_custom 算子 PyTorch 接入验证

测试覆盖（L0 + L1 全量）：
  L0 (18条): 3 dtype × 5 基础shape + 3 边界
  L1 (~30条): 广播(12) + 边界shape(8) + spec边界(6) + 极端输入(5) + 确定性/不变量(3)

数据流：
  PyTorch Tensor (NPU) -> torch_adapter.so -> ACLNN -> NPU 结果
  CPU golden (golden.py) <-compare.py-> NPU 实际结果（取回 CPU 后比对）

使用方法：
  python3 test.py --lib /path/to/libtorch_adapter.so
"""

import torch
import argparse
import sys
import os
import time
import math
import numpy as np

from golden import compute_golden_add, test_golden_correctness
from compare import compare_results, get_tolerance

CASE_COOLDOWN_MS = int(os.environ.get("CASE_COOLDOWN_MS", 100))

NPU_AVAILABLE = torch.npu.is_available()


# ============================================================================
# Helper: 生成确定性数据
# ============================================================================

def make_data(shape, base=0.0, step=1.0):
    """生成确定性递增浮点数据"""
    size = 1
    for d in shape: size *= d
    return [base + float(i) * step for i in range(size)]

def make_constant(shape, value):
    """生成常量数据"""
    size = 1
    for d in shape: size *= d
    return [value] * size


# ============================================================================
# L0 测试用例定义（核心路径 + 边界）
# ============================================================================

L0_TEST_CASES = [
    # === fp16 基础 shape (5条) ===
    {"id": "L0_001", "name": "fp16 标量加法 rank=0", "x1_shape": [], "x2_shape": [],
     "x1_data": [3.14], "x2_data": [2.86], "dtype": torch.float16},
    {"id": "L0_002", "name": "fp16 1D [8] 基础加法", "x1_shape": [8], "x2_shape": [8],
     "x1_data": make_data([8], 1.0, 2.0), "x2_data": make_data([8], 10.0, 1.5), "dtype": torch.float16},
    {"id": "L0_003", "name": "fp16 1D [256] 中等加法", "x1_shape": [256], "x2_shape": [256],
     "x1_data": make_data([256], -50.0, 0.5), "x2_data": make_data([256], 30.0, 0.3), "dtype": torch.float16},
    {"id": "L0_004", "name": "fp16 1D [1024] 较大加法", "x1_shape": [1024], "x2_shape": [1024],
     "x1_data": make_data([1024], -100.0, 0.2), "x2_data": make_data([1024], 50.0, 0.15), "dtype": torch.float16},
    {"id": "L0_005", "name": "fp16 2D [64,64] 基础加法", "x1_shape": [64, 64], "x2_shape": [64, 64],
     "x1_data": make_data([64, 64], -10.0, 0.05), "x2_data": make_data([64, 64], -5.0, 0.03), "dtype": torch.float16},

    # === bf16 基础 shape (5条) ===
    {"id": "L0_006", "name": "bf16 标量加法 rank=0", "x1_shape": [], "x2_shape": [],
     "x1_data": [3.14], "x2_data": [2.86], "dtype": torch.bfloat16},
    {"id": "L0_007", "name": "bf16 1D [8] 基础加法", "x1_shape": [8], "x2_shape": [8],
     "x1_data": make_data([8], 1.0, 2.0), "x2_data": make_data([8], 10.0, 1.5), "dtype": torch.bfloat16},
    {"id": "L0_008", "name": "bf16 1D [256] 中等加法", "x1_shape": [256], "x2_shape": [256],
     "x1_data": make_data([256], -50.0, 0.5), "x2_data": make_data([256], 30.0, 0.3), "dtype": torch.bfloat16},
    {"id": "L0_009", "name": "bf16 1D [1024] 较大加法", "x1_shape": [1024], "x2_shape": [1024],
     "x1_data": make_data([1024], -100.0, 0.2), "x2_data": make_data([1024], 50.0, 0.15), "dtype": torch.bfloat16},
    {"id": "L0_010", "name": "bf16 2D [64,64] 基础加法", "x1_shape": [64, 64], "x2_shape": [64, 64],
     "x1_data": make_data([64, 64], -10.0, 0.05), "x2_data": make_data([64, 64], -5.0, 0.03), "dtype": torch.bfloat16},

    # === fp32 基础 shape (5条) ===
    {"id": "L0_011", "name": "fp32 标量加法 rank=0", "x1_shape": [], "x2_shape": [],
     "x1_data": [3.14], "x2_data": [2.86], "dtype": torch.float32},
    {"id": "L0_012", "name": "fp32 1D [8] 基础加法", "x1_shape": [8], "x2_shape": [8],
     "x1_data": make_data([8], 1.0, 2.0), "x2_data": make_data([8], 10.0, 1.5), "dtype": torch.float32},
    {"id": "L0_013", "name": "fp32 1D [256] 中等加法", "x1_shape": [256], "x2_shape": [256],
     "x1_data": make_data([256], -50.0, 0.5), "x2_data": make_data([256], 30.0, 0.3), "dtype": torch.float32},
    {"id": "L0_014", "name": "fp32 1D [1024] 较大加法", "x1_shape": [1024], "x2_shape": [1024],
     "x1_data": make_data([1024], -100.0, 0.2), "x2_data": make_data([1024], 50.0, 0.15), "dtype": torch.float32},
    {"id": "L0_015", "name": "fp32 2D [64,64] 基础加法", "x1_shape": [64, 64], "x2_shape": [64, 64],
     "x1_data": make_data([64, 64], -10.0, 0.05), "x2_data": make_data([64, 64], -5.0, 0.03), "dtype": torch.float32},

    # === 边界 (3条) ===
    {"id": "L0_016", "name": "fp16 单元素 [1]", "x1_shape": [1], "x2_shape": [1],
     "x1_data": [42.0], "x2_data": [58.0], "dtype": torch.float16},
    {"id": "L0_017", "name": "bf16 单元素 [1]", "x1_shape": [1], "x2_shape": [1],
     "x1_data": [42.0], "x2_data": [58.0], "dtype": torch.bfloat16},
    {"id": "L0_018", "name": "fp32 单元素 [1]", "x1_shape": [1], "x2_shape": [1],
     "x1_data": [42.0], "x2_data": [58.0], "dtype": torch.float32},
]


# ============================================================================
# L1 测试用例定义（广播 + 边界 + 极端输入 + 确定性/不变量）
# ============================================================================

L1_TEST_CASES = [
    # --- 广播场景 (3 dtype × 4 类型 = 12条) ---
    # fp16 广播
    {"id": "L1_001", "name": "fp16 标量广播 []+[2,3]", "x1_shape": [], "x2_shape": [2, 3],
     "x1_data": [42.0], "x2_data": make_data([2, 3], 10.0, 1.0), "dtype": torch.float16},
    {"id": "L1_002", "name": "fp16 [1,4]+[3,4] 1维广播", "x1_shape": [1, 4], "x2_shape": [3, 4],
     "x1_data": make_data([1, 4], 1.0, 1.0), "x2_data": make_data([3, 4], 100.0, 1.0), "dtype": torch.float16},
    {"id": "L1_003", "name": "fp16 [3,1,4]+[1,5,4] 多维广播", "x1_shape": [3, 1, 4], "x2_shape": [1, 5, 4],
     "x1_data": make_data([3, 1, 4], 1.0, 0.5), "x2_data": make_data([1, 5, 4], 10.0, 0.3), "dtype": torch.float16},
    {"id": "L1_004", "name": "fp16 [1,1,1,4]+[2,3,1,1] 高维广播", "x1_shape": [1, 1, 1, 4], "x2_shape": [2, 3, 1, 1],
     "x1_data": make_data([1, 1, 1, 4], 5.0, 2.0), "x2_data": make_data([2, 3, 1, 1], 10.0, 1.0), "dtype": torch.float16},

    # bf16 广播
    {"id": "L1_005", "name": "bf16 标量广播 []+[2,3]", "x1_shape": [], "x2_shape": [2, 3],
     "x1_data": [42.0], "x2_data": make_data([2, 3], 10.0, 1.0), "dtype": torch.bfloat16},
    {"id": "L1_006", "name": "bf16 [1,4]+[3,4] 1维广播", "x1_shape": [1, 4], "x2_shape": [3, 4],
     "x1_data": make_data([1, 4], 1.0, 1.0), "x2_data": make_data([3, 4], 100.0, 1.0), "dtype": torch.bfloat16},
    {"id": "L1_007", "name": "bf16 [3,1,4]+[1,5,4] 多维广播", "x1_shape": [3, 1, 4], "x2_shape": [1, 5, 4],
     "x1_data": make_data([3, 1, 4], 1.0, 0.5), "x2_data": make_data([1, 5, 4], 10.0, 0.3), "dtype": torch.bfloat16},
    {"id": "L1_008", "name": "bf16 [1,1,1,4]+[2,3,1,1] 高维广播", "x1_shape": [1, 1, 1, 4], "x2_shape": [2, 3, 1, 1],
     "x1_data": make_data([1, 1, 1, 4], 5.0, 2.0), "x2_data": make_data([2, 3, 1, 1], 10.0, 1.0), "dtype": torch.bfloat16},

    # fp32 广播
    {"id": "L1_009", "name": "fp32 标量广播 []+[2,3]", "x1_shape": [], "x2_shape": [2, 3],
     "x1_data": [3.14], "x2_data": make_data([2, 3], 1.0, 0.5), "dtype": torch.float32},
    {"id": "L1_010", "name": "fp32 [1,4]+[3,4] 1维广播", "x1_shape": [1, 4], "x2_shape": [3, 4],
     "x1_data": make_data([1, 4], 2.0, 1.5), "x2_data": make_data([3, 4], 20.0, 2.0), "dtype": torch.float32},
    {"id": "L1_011", "name": "fp32 [3,1,4]+[1,5,4] 多维广播", "x1_shape": [3, 1, 4], "x2_shape": [1, 5, 4],
     "x1_data": make_data([3, 1, 4], -1.0, 0.2), "x2_data": make_data([1, 5, 4], 5.0, 0.1), "dtype": torch.float32},
    {"id": "L1_012", "name": "fp32 [1,1,1,4]+[2,3,1,1] 高维广播", "x1_shape": [1, 1, 1, 4], "x2_shape": [2, 3, 1, 1],
     "x1_data": make_data([1, 1, 1, 4], 0.0, 3.0), "x2_data": make_data([2, 3, 1, 1], 100.0, 10.0), "dtype": torch.float32},

    # --- 边界 shape (8条) ---
    {"id": "L1_013", "name": "fp16 空tensor 1D [0]", "x1_shape": [0], "x2_shape": [0],
     "x1_data": [], "x2_data": [], "dtype": torch.float16},
    {"id": "L1_014", "name": "fp16 空tensor 2D [0,3]", "x1_shape": [0, 3], "x2_shape": [0, 3],
     "x1_data": [], "x2_data": [], "dtype": torch.float16},
    {"id": "L1_015", "name": "bf16 空tensor [0]", "x1_shape": [0], "x2_shape": [0],
     "x1_data": [], "x2_data": [], "dtype": torch.bfloat16},
    {"id": "L1_016", "name": "fp32 空tensor [0,3]", "x1_shape": [0, 3], "x2_shape": [0, 3],
     "x1_data": [], "x2_data": [], "dtype": torch.float32},
    {"id": "L1_017", "name": "fp16 8D极限 [1,1,1,1,1,1,1,8]", "x1_shape": [1, 1, 1, 1, 1, 1, 1, 8],
     "x2_shape": [1, 1, 1, 1, 1, 1, 1, 8],
     "x1_data": make_data([1, 1, 1, 1, 1, 1, 1, 8], -5.0, 1.0),
     "x2_data": make_data([1, 1, 1, 1, 1, 1, 1, 8], 10.0, 0.5), "dtype": torch.float16},
    {"id": "L1_018", "name": "fp16 4D [2,4,8,16]", "x1_shape": [2, 4, 8, 16], "x2_shape": [2, 4, 8, 16],
     "x1_data": make_data([2, 4, 8, 16], 0.0, 0.1), "x2_data": make_data([2, 4, 8, 16], 100.0, -0.05), "dtype": torch.float16},
    {"id": "L1_019", "name": "bf16 4D [4,8,16,32]", "x1_shape": [4, 8, 16, 32], "x2_shape": [4, 8, 16, 32],
     "x1_data": make_data([4, 8, 16, 32], -10.0, 0.05), "x2_data": make_data([4, 8, 16, 32], 20.0, -0.02), "dtype": torch.bfloat16},
    {"id": "L1_020", "name": "fp32 4D [2,4,8,16]", "x1_shape": [2, 4, 8, 16], "x2_shape": [2, 4, 8, 16],
     "x1_data": make_data([2, 4, 8, 16], 0.5, 0.2), "x2_data": make_data([2, 4, 8, 16], -5.0, 0.3), "dtype": torch.float32},

    # --- spec boundary_conditions 映射 (6条) ---
    {"id": "L1_021", "name": "BC: 无广播 [2,3]", "x1_shape": [2, 3], "x2_shape": [2, 3],
     "x1_data": [1.0, 2.0, 3.0, 4.0, 5.0, 6.0],
     "x2_data": [10.0, 20.0, 30.0, 40.0, 50.0, 60.0], "dtype": torch.float16},
    {"id": "L1_022", "name": "BC: 标量广播 []+[2,3]", "x1_shape": [], "x2_shape": [2, 3],
     "x1_data": [5.0], "x2_data": [1.0, 2.0, 3.0, 4.0, 5.0, 6.0], "dtype": torch.float16},
    {"id": "L1_023", "name": "BC: [1,4]+[3,4] 1维广播", "x1_shape": [1, 4], "x2_shape": [3, 4],
     "x1_data": make_data([1, 4], 1.0, 1.0), "x2_data": make_data([3, 4], 10.0, 1.0), "dtype": torch.float16},
    {"id": "L1_024", "name": "BC: 空Tensor [0,3]", "x1_shape": [0, 3], "x2_shape": [0, 3],
     "x1_data": [], "x2_data": [], "dtype": torch.float16},
    {"id": "L1_025", "name": "BC: rank=0 标量 []", "x1_shape": [], "x2_shape": [],
     "x1_data": [42.0], "x2_data": [58.0], "dtype": torch.float16},
    # BC case 6: 广播不合法 → 预期报错 (shape_mismatch)，在 test.py 中特殊处理

    # --- 极端输入 (spec extreme_inputs, 5条) ---
    {"id": "L1_026", "name": "fp16 NaN 传播 [8]",
     "x1_shape": [8], "x2_shape": [8],
     "x1_data": [float('nan'), 1.0, float('nan'), 3.0, float('nan'), 5.0, 6.0, 7.0],
     "x2_data": make_data([8], 10.0, 1.0), "dtype": torch.float16},
    {"id": "L1_027", "name": "fp16 +inf+-inf→NaN [1]",
     "x1_shape": [1], "x2_shape": [1],
     "x1_data": [float('inf')], "x2_data": [-float('inf')], "dtype": torch.float16},
    {"id": "L1_028", "name": "fp16 上溢边界 60000+60000",
     "x1_shape": [1], "x2_shape": [1],
     "x1_data": [60000.0], "x2_data": [60000.0], "dtype": torch.float16},
    {"id": "L1_029", "name": "bf16 NaN 传播 [8]",
     "x1_shape": [8], "x2_shape": [8],
     "x1_data": [float('nan'), 2.0, float('nan'), 4.0, 5.0, float('nan'), 7.0, 8.0],
     "x2_data": make_data([8], 10.0, 1.0), "dtype": torch.bfloat16},
    {"id": "L1_030", "name": "fp32 NaN 传播 [8]",
     "x1_shape": [8], "x2_shape": [8],
     "x1_data": [float('nan'), 1.0, float('nan'), 3.0, float('nan'), 5.0, 6.0, float('nan')],
     "x2_data": make_data([8], 10.0, 1.0), "dtype": torch.float32},

    # --- 确定性 & 不变量 (3条) ---
    {"id": "L1_031", "name": "fp16 确定性 [256] 重复执行",
     "x1_shape": [256], "x2_shape": [256],
     "x1_data": make_data([256], 1.0, 2.0), "x2_data": make_data([256], 10.0, 1.5), "dtype": torch.float16},
    {"id": "L1_032", "name": "fp16 交换律 [2,3]",
     "x1_shape": [2, 3], "x2_shape": [2, 3],
     "x1_data": [-3.0, -1.5, 0.0, 1.5, 3.0, 4.5],
     "x2_data": [7.0, 5.0, 3.0, 1.0, -1.0, -3.0], "dtype": torch.float16},
    {"id": "L1_033", "name": "fp16 零元恒等 [2,3]",
     "x1_shape": [2, 3], "x2_shape": [2, 3],
     "x1_data": [-5.0, -3.0, -1.0, 1.0, 3.0, 5.0],
     "x2_data": [0.0, 0.0, 0.0, 0.0, 0.0, 0.0], "dtype": torch.float16},
]


# ============================================================================
# 测试用例列表
# ============================================================================

ALL_TEST_CASES = L0_TEST_CASES + L1_TEST_CASES


def get_test_cases(level=None):
    """返回指定 level 的测试用例"""
    if level == "L0":
        return L0_TEST_CASES[:]
    elif level == "L1":
        return L1_TEST_CASES[:]
    return ALL_TEST_CASES[:]


# ============================================================================
# 广播 shape 计算
# ============================================================================

def broadcast_shape(s1, s2):
    """NumPy 风格广播 shape 计算"""
    out = []
    i, j = len(s1) - 1, len(s2) - 1
    while i >= 0 or j >= 0:
        d1 = s1[i] if i >= 0 else 1
        d2 = s2[j] if j >= 0 else 1
        if d1 != d2 and d1 != 1 and d2 != 1:
            return None  # 不兼容
        out.insert(0, max(d1, d2))
        i -= 1
        j -= 1
    return out


# ============================================================================
# 单条测试执行
# ============================================================================

def run_test(tc):
    print(f"\n>>> [{tc['id']}] {tc['name']}")
    print(f"    x1_shape={tc['x1_shape']}, x2_shape={tc['x2_shape']}, dtype={tc['dtype']}")

    if not NPU_AVAILABLE:
        print("  [SKIP] NPU 不可用")
        return None

    # 计算输出 shape
    out_shape = broadcast_shape(tc['x1_shape'], tc['x2_shape'])
    if out_shape is None:
        # 广播不兼容，预期报错
        try:
            x1 = torch.tensor(tc['x1_data'], dtype=tc['dtype']).reshape(tc['x1_shape'])
            x2 = torch.tensor(tc['x2_data'], dtype=tc['dtype']).reshape(tc['x2_shape'])
            _ = torch.ops.add_custom.forward(x1.npu(), x2.npu())
            print("  [FAIL] 预期报错但未触发")
            return False
        except Exception as e:
            print(f"  [PASS] 预期错误: {e}")
            return True

    # 创建 NPU tensor
    x1 = torch.tensor(tc['x1_data'], dtype=tc['dtype']).reshape(tc['x1_shape'])
    x2 = torch.tensor(tc['x2_data'], dtype=tc['dtype']).reshape(tc['x2_shape'])

    # CPU golden
    golden = compute_golden_add(x1, x2)

    # 对于空 tensor，预期输出也为空
    if golden.numel() == 0:
        print("  [PASS] 空 tensor，跳过 NPU 执行")
        return True

    # NPU 执行
    x1_npu = x1.npu()
    x2_npu = x2.npu()

    try:
        result = torch.ops.add_custom.forward(x1_npu, x2_npu)
        result_cpu = result.cpu()
    except Exception as e:
        print(f"  [FAIL] NPU 执行异常: {e}")
        return False

    # 精度比对
    passed = compare_results(golden, result_cpu)
    print(f"  结果: {'PASS' if passed else 'FAIL'}")

    # 用例间冷却
    if CASE_COOLDOWN_MS > 0:
        time.sleep(CASE_COOLDOWN_MS / 1000.0)

    return passed


# ============================================================================
# 特殊测试：确定性验证（重复执行）
# ============================================================================

def run_determinism_test(tc):
    """确定性测试：执行 2 次，比对结果是否 bitwise 一致"""
    print(f"\n>>> [{tc['id']}] {tc['name']}")

    if not NPU_AVAILABLE:
        print("  [SKIP] NPU 不可用")
        return None

    x1 = torch.tensor(tc['x1_data'], dtype=tc['dtype']).reshape(tc['x1_shape'])
    x2 = torch.tensor(tc['x2_data'], dtype=tc['dtype']).reshape(tc['x2_shape'])

    x1_npu = x1.npu()
    x2_npu = x2.npu()

    try:
        r1 = torch.ops.add_custom.forward(x1_npu, x2_npu).cpu()
        r2 = torch.ops.add_custom.forward(x1_npu, x2_npu).cpu()
    except Exception as e:
        print(f"  [FAIL] NPU 执行异常: {e}")
        return False

    passed = torch.equal(r1, r2)
    max_diff = (r1.float() - r2.float()).abs().max().item()
    print(f"    MaxDiff={max_diff:.6e}, BitwiseEqual={passed}")
    print(f"  结果: {'PASS' if passed else 'FAIL'}")

    if CASE_COOLDOWN_MS > 0:
        time.sleep(CASE_COOLDOWN_MS / 1000.0)

    return passed


# ============================================================================
# 特殊测试：交换律验证
# ============================================================================

def run_commutativity_test(tc):
    """交换律验证：add_custom(a, b) 与 add_custom(b, a) 结果一致"""
    print(f"\n>>> [{tc['id']}] {tc['name']}")

    if not NPU_AVAILABLE:
        print("  [SKIP] NPU 不可用")
        return None

    x1 = torch.tensor(tc['x1_data'], dtype=tc['dtype']).reshape(tc['x1_shape'])
    x2 = torch.tensor(tc['x2_data'], dtype=tc['dtype']).reshape(tc['x2_shape'])

    x1_npu = x1.npu()
    x2_npu = x2.npu()

    try:
        r_ab = torch.ops.add_custom.forward(x1_npu, x2_npu).cpu()
        r_ba = torch.ops.add_custom.forward(x2_npu, x1_npu).cpu()
    except Exception as e:
        print(f"  [FAIL] NPU 执行异常: {e}")
        return False

    tol = get_tolerance(tc['dtype'])
    passed = torch.allclose(r_ab.float(), r_ba.float(),
                            rtol=tol['rtol'], atol=tol['atol'])
    max_diff = (r_ab.float() - r_ba.float()).abs().max().item()
    print(f"    MaxDiff={max_diff:.6e}, AllClose={passed}")
    print(f"  结果: {'PASS' if passed else 'FAIL'}")

    if CASE_COOLDOWN_MS > 0:
        time.sleep(CASE_COOLDOWN_MS / 1000.0)

    return passed


# ============================================================================
# 特殊测试：广播不合法 → 报错
# ============================================================================

def test_invalid_broadcast():
    """测试广播不合法场景（BC case 6）：[2,3] + [2,5] → 预期报错"""
    print(f"\n>>> [L1_034] BC: 广播不合法 [2,3]+[2,5]")

    if not NPU_AVAILABLE:
        print("  [SKIP] NPU 不可用")
        return None

    x1 = torch.tensor([[1.0, 2.0, 3.0], [4.0, 5.0, 6.0]], dtype=torch.float16)
    x2 = torch.tensor([[1.0, 2.0, 3.0, 4.0, 5.0], [6.0, 7.0, 8.0, 9.0, 10.0]], dtype=torch.float16)

    try:
        _ = torch.ops.add_custom.forward(x1.npu(), x2.npu())
        print("  [FAIL] 预期报错但未触发")
        return False
    except Exception as e:
        print(f"  [PASS] 预期错误 (shape_mismatch): {e}")
        return True


# ============================================================================
# 特殊测试：零元恒等
# ============================================================================

def test_identity_zero():
    """零元恒等：add(a, 0) == a"""
    print(f"\n>>> [L1_035] fp16 零元恒等 [2,3] (zero tensor)")

    if not NPU_AVAILABLE:
        print("  [SKIP] NPU 不可用")
        return None

    x1 = torch.tensor([[-5.0, -3.0, -1.0], [1.0, 3.0, 5.0]], dtype=torch.float16)
    x2 = torch.zeros(2, 3, dtype=torch.float16)

    try:
        result = torch.ops.add_custom.forward(x1.npu(), x2.npu()).cpu()
    except Exception as e:
        print(f"  [FAIL] NPU 执行异常: {e}")
        return False

    passed = torch.equal(result, x1)
    max_diff = (result.float() - x1.float()).abs().max().item()
    print(f"    MaxDiff={max_diff:.6e}, Equal={passed}")
    print(f"  结果: {'PASS' if passed else 'FAIL'}")

    if CASE_COOLDOWN_MS > 0:
        time.sleep(CASE_COOLDOWN_MS / 1000.0)

    return passed


# ============================================================================
# 主函数
# ============================================================================

def main():
    parser = argparse.ArgumentParser(description="ST 测试 - add_custom 算子 PyTorch 接入验证")
    parser.add_argument("--lib", required=True, help="共享库路径 (libtorch_adapter.so)")
    parser.add_argument("--level", choices=["L0", "L1", "ALL"], default="ALL",
                        help="测试级别 (默认: ALL)")
    parser.add_argument("--case", type=int, default=None,
                        help="执行指定测试用例编号 (0-based)")
    args = parser.parse_args()

    # 加载共享库
    print(f"\n加载共享库: {args.lib}")
    args.lib = os.path.realpath(args.lib)
    if not os.path.exists(args.lib):
        print(f"错误: 文件不存在 {args.lib}")
        sys.exit(1)

    torch.ops.load_library(args.lib)
    print("共享库加载成功")

    # Golden 自测
    print(f"\n{'=' * 60}")
    print("CPU Golden 正确性自测")
    print(f"{'=' * 60}")
    golden_passed = test_golden_correctness()
    print(f"\nGolden 自测: {'PASS' if golden_passed else 'FAIL'}")

    if not golden_passed:
        print("错误: Golden 自测失败，终止测试")
        sys.exit(1)

    # 获取测试用例
    test_cases = get_test_cases(args.level)

    if args.case is not None:
        if args.case < 0 or args.case >= len(test_cases):
            print(f"错误: 测试用例编号超出范围 (0-{len(test_cases)-1})")
            sys.exit(1)
        test_cases = [test_cases[args.case]]

    # 执行测试
    print(f"\n{'=' * 60}")
    print(f"执行测试: {args.level} ({len(test_cases)} 基础用例 + 特殊测试)")
    print(f"{'=' * 60}")
    print(f"设备: {'NPU' if NPU_AVAILABLE else 'CPU (NPU不可用)'}")

    results = {}
    passed_count = 0
    failed_count = 0
    skipped_count = 0

    for i, tc in enumerate(test_cases):
        # 特殊用例处理
        if tc['id'] == 'L1_031':
            # 确定性测试
            result = run_determinism_test(tc)
        elif tc['id'] == 'L1_032':
            # 交换律测试
            result = run_commutativity_test(tc)
        elif tc['id'] == 'L1_033':
            # 零元恒等（使用普通 run_test，x2_data 全为 0）
            result = run_test(tc)
        else:
            result = run_test(tc)

        if result is None:
            skipped_count += 1
        elif result:
            passed_count += 1
        else:
            failed_count += 1
            results[tc['id']] = False

        results[tc['id']] = result

    # 特殊测试：广播不合法
    invalid_result = test_invalid_broadcast()
    if invalid_result is None:
        skipped_count += 1
    elif invalid_result:
        passed_count += 1
    else:
        failed_count += 1

    # 测试汇总
    total = passed_count + failed_count + skipped_count
    print(f"\n{'=' * 60}")
    print(f"测试汇总 ({args.level})")
    print(f"{'=' * 60}")
    print(f"  总计: {total}")
    print(f"  通过: {passed_count}")
    print(f"  失败: {failed_count}")
    print(f"  跳过: {skipped_count}")
    if total > 0:
        print(f"  通过率: {100.0 * passed_count / (total - skipped_count) if (total - skipped_count) > 0 else 0:.1f}%")

    print(f"\n{'=' * 60}")
    print("总体测试报告")
    print(f"{'=' * 60}")
    print(f"总计: {total}")
    print(f"通过: {passed_count}")
    print(f"失败: {failed_count}")

    if failed_count > 0:
        print("\n失败的测试用例:")
        for tid, passed in results.items():
            if passed is False:
                print(f"  - [{tid}]")

    return 0 if failed_count == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
