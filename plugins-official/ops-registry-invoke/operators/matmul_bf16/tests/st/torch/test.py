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
ST 测试 - matmul_bf16 ACLNN 两段式接口 PyTorch 接入验证

测试设计依据: operators/matmul_bf16/docs/TEST.md
精度标准来源: spec.yaml numerical_tolerance.per_dtype
  - bfloat16: rtol=0.02, atol=0.02, metric=max_relative

数据流:
  PyTorch Tensor (NPU) -> torch_adapter.so -> ACLNN -> NPU 结果
  CPU golden (golden.py) <-compare.py-> NPU 实际结果 (取回 CPU 后比对)

transB 语义:
  - transB=true (默认, 唯一支持): C = A × B (标准矩阵乘法)
  - transB=false (已知限制): 仅路由验证, 期望返回错误

使用方法:
  python3 test.py --lib /path/to/libtorch_adapter.so
  python3 test.py --lib libtorch_adapter.so --case 0
  python3 test.py --lib libtorch_adapter.so --level L0
  python3 test.py --lib libtorch_adapter.so --determinism
"""

import torch
import argparse
import sys
import os
import time
import copy

from golden import (
    compute_golden_matmul, test_golden_correctness,
    generate_bf16_data, inject_nan_one_element, inject_inf_one_element,
    fill_bf16_min_normal, fill_bf16_max_normal
)
from compare import compare_results, compare_nan_propagation, compare_zero_propagation

CASE_COOLDOWN_MS = int(os.environ.get("CASE_COOLDOWN_MS", 100))


# ============================================================================
# 测试用例定义
# ============================================================================

# --- L0 用例 (16条, 来自 TEST.md §8.3) ---
# 全部 transB=true (唯一支持路径)

L0_TEST_CASES = [
    {
        "id": "L0_001", "name": "2D最小shape 对称范围",
        "x1_shape": (16, 16), "x2_shape": (16, 16),
        "x1_range": (-1, 1), "x2_range": (0.01, 1), "seed": 1001,
        "transpose_b": True, "special": None,
    },
    {
        "id": "L0_002", "name": "3D最小shape 正值范围",
        "x1_shape": (2, 16, 16), "x2_shape": (2, 16, 16),
        "x1_range": (0.01, 1), "x2_range": (0, 0.001), "seed": 1002,
        "transpose_b": True, "special": None,
    },
    {
        "id": "L0_003", "name": "2D 极小×大范围",
        "x1_shape": (16, 16), "x2_shape": (16, 16),
        "x1_range": (0, 0.001), "x2_range": (10, 1000), "seed": 1003,
        "transpose_b": True, "special": None,
    },
    {
        "id": "L0_004", "name": "2D 负值×宽范围",
        "x1_shape": (16, 16), "x2_shape": (16, 16),
        "x1_range": (-10, -2), "x2_range": (-100, 100), "seed": 1004,
        "transpose_b": True, "special": None,
    },
    {
        "id": "L0_005", "name": "2D 正值×负极小",
        "x1_shape": (16, 16), "x2_shape": (16, 16),
        "x1_range": (1, 2), "x2_range": (-0.01, -0.001), "seed": 1005,
        "transpose_b": True, "special": None,
    },
    {
        "id": "L0_006", "name": "2D x1定点all_same(0.001)",
        "x1_shape": (16, 16), "x2_shape": (16, 16),
        "x1_range": (0.001, 0.001), "x2_range": (-1, 1), "seed": 1006,
        "transpose_b": True, "special": "all_same_x1",
    },
    {
        "id": "L0_007", "name": "2D 极小正值×正值",
        "x1_shape": (16, 16), "x2_shape": (16, 16),
        "x1_range": (0.001, 0.01), "x2_range": (1, 2), "seed": 1007,
        "transpose_b": True, "special": None,
    },
    {
        "id": "L0_008", "name": "2D 非对称K=32 大×极小",
        "x1_shape": (16, 32), "x2_shape": (32, 16),
        "x1_range": (10, 1000), "x2_range": (-0.001, 0), "seed": 1008,
        "transpose_b": True, "special": None,
    },
    {
        "id": "L0_009", "name": "2D 非对称K=32 负值×负值",
        "x1_shape": (16, 32), "x2_shape": (32, 16),
        "x1_range": (-2, -1), "x2_range": (-2, -1), "seed": 1009,
        "transpose_b": True, "special": None,
    },
    {
        "id": "L0_010", "name": "2D 非对称K=32 宽×定点(0.001)",
        "x1_shape": (16, 32), "x2_shape": (32, 16),
        "x1_range": (-100, 100), "x2_range": (0.001, 0.001), "seed": 1010,
        "transpose_b": True, "special": "all_same_x2",
    },
    {
        "id": "L0_011", "name": "2D 大M=32 大N=32 负极小×正值",
        "x1_shape": (32, 16), "x2_shape": (16, 32),
        "x1_range": (-0.01, -0.001), "x2_range": (2, 10), "seed": 1011,
        "transpose_b": True, "special": None,
    },
    {
        "id": "L0_012", "name": "2D 大M=32 大N=32 极小×极小",
        "x1_shape": (32, 16), "x2_shape": (16, 32),
        "x1_range": (-0.001, 0), "x2_range": (0.001, 0.01), "seed": 1012,
        "transpose_b": True, "special": None,
    },
    {
        "id": "L0_013", "name": "2D 大N=32 小×大负",
        "x1_shape": (16, 16), "x2_shape": (16, 32),
        "x1_range": (-0.01, 0.01), "x2_range": (-10, -2), "seed": 1013,
        "transpose_b": True, "special": None,
    },
    {
        "id": "L0_014", "name": "2D 大N=32 正值×全零→全零",
        "x1_shape": (16, 16), "x2_shape": (16, 32),
        "x1_range": (2, 10), "x2_range": (0, 0), "seed": 1014,
        "transpose_b": True, "special": "all_zero_x2",
    },
    {
        "id": "L0_015", "name": "2D 大shape 128×128 负值",
        "x1_shape": (128, 128), "x2_shape": (128, 64),
        "x1_range": (-1, -0.01), "x2_range": (-1, -0.01), "seed": 1015,
        "transpose_b": True, "special": None,
    },
    {
        "id": "L0_016", "name": "2D 大shape 256×256 全零×小范围",
        "x1_shape": (256, 256), "x2_shape": (256, 256),
        "x1_range": (0, 0), "x2_range": (-0.01, 0.01), "seed": 1016,
        "transpose_b": True, "special": "all_zero_x1",
    },
]


# --- L1 extreme 输入用例 (5条, TEST.md §8.4.1) ---
# spec.yaml extreme_inputs[] 逐项覆盖

L1_EXTREME_TEST_CASES = [
    {
        "id": "L1_EXT_001", "name": "NaN注入 x1 — produces_nan",
        "x1_shape": (32, 32), "x2_shape": (32, 32),
        "x1_range": (-1, 1), "x2_range": (-1, 1), "seed": 3001,
        "transpose_b": True, "special": "nan_one_element_x1",
        "compare_mode": "nan_propagation",
    },
    {
        "id": "L1_EXT_002", "name": "全零 zero_propagation invariant",
        "x1_shape": (32, 32), "x2_shape": (32, 32),
        "x1_range": (0, 0), "x2_range": (0, 0), "seed": 3002,
        "transpose_b": True, "special": "all_zero_both",
        "compare_mode": "zero_propagation",
    },
    {
        "id": "L1_EXT_003", "name": "大K维 all_same(0.001) fp32 accumulator验证",
        "x1_shape": (1, 4096), "x2_shape": (4096, 1),
        "x1_range": (0.001, 0.001), "x2_range": (0.001, 0.001), "seed": 3003,
        "transpose_b": True, "special": "all_same_both",
    },
    {
        "id": "L1_EXT_004", "name": "Inf注入 x1 — overflow",
        "x1_shape": (32, 32), "x2_shape": (32, 32),
        "x1_range": (-1, 1), "x2_range": (-1, 1), "seed": 3004,
        "transpose_b": True, "special": "inf_one_element_x1",
    },
    {
        "id": "L1_EXT_005", "name": "混合极值 bf16_min×bf16_max",
        "x1_shape": (32, 32), "x2_shape": (32, 32),
        "x1_range": (0, 0), "x2_range": (0, 0), "seed": 3005,
        "transpose_b": True, "special": "bf16_min_max",
    },
]


# --- L1 shape 多样性用例 (6条, TEST.md §8.4.2) ---
# 覆盖非对齐、大shape、极端M/N/K组合

L1_SHAPE_DIVERSITY_TEST_CASES = [
    {
        "id": "L1_SHAPE_001", "name": "非对齐 (17,33)×(33,65)→(17,65) transB=true",
        "x1_shape": (17, 33), "x2_shape": (33, 65),
        "x1_range": (-1, 1), "x2_range": (-1, 1), "seed": 4001,
        "transpose_b": True, "special": None,
    },
    {
        "id": "L1_SHAPE_002", "name": "大shape (1024,1024)×(1024,64) transB=true",
        "x1_shape": (1024, 1024), "x2_shape": (1024, 64),
        "x1_range": (-0.01, 0.01), "x2_range": (-0.01, 0.01), "seed": 4003,
        "transpose_b": True, "special": None,
    },
    {
        "id": "L1_SHAPE_003", "name": "小M大N (16,128)×(128,512)→(16,512) transB=true",
        "x1_shape": (16, 128), "x2_shape": (128, 512),
        "x1_range": (0.01, 1), "x2_range": (-1, 1), "seed": 4005,
        "transpose_b": True, "special": None,
    },
    {
        "id": "L1_SHAPE_004", "name": "大M小N (512,128)×(128,16)→(512,16) transB=true",
        "x1_shape": (512, 128), "x2_shape": (128, 16),
        "x1_range": (-1, 1), "x2_range": (-1, 1), "seed": 4007,
        "transpose_b": True, "special": None,
    },
    {
        "id": "L1_SHAPE_005", "name": "中等均衡 (64,128)×(128,256)→(64,256) transB=true",
        "x1_shape": (64, 128), "x2_shape": (128, 256),
        "x1_range": (-0.5, 0.5), "x2_range": (-1, 1), "seed": 4009,
        "transpose_b": True, "special": None,
    },
    {
        "id": "L1_SHAPE_006", "name": "大K中等M/N (128,2048)×(2048,64) transB=true",
        "x1_shape": (128, 2048), "x2_shape": (2048, 64),
        "x1_range": (-0.01, 0.01), "x2_range": (-0.01, 0.01), "seed": 4011,
        "transpose_b": True, "special": None,
    },
]


# --- L1 regular parametric 用例 (shape × value_range 组合) ---
# 生成更多 L1 用例以覆盖因子组合

L1_REGULAR_SHAPES = [
    # 2D shapes (M, K) × (K, N) → (M, N)
    (16, 16), (16, 32), (16, 64), (16, 128),
    (32, 16), (32, 32), (32, 64), (32, 128),
    (64, 16), (64, 32), (64, 64), (64, 128),
    (128, 16), (128, 32), (128, 64), (128, 128),
    (256, 16), (256, 32), (256, 64), (256, 128),
    # 3D shapes (B, M, K) × (B, K, N) → (B, M, N)
    (2, 16, 16), (2, 16, 32), (2, 32, 16), (2, 32, 32),
    (4, 16, 16), (4, 16, 32), (4, 32, 16), (4, 32, 32),
    (8, 16, 16), (8, 16, 32), (8, 32, 16), (8, 32, 32),
]

L1_REGULAR_VALUE_RANGES = [
    {"x1": (-1, 1), "x2": (-1, 1)},
    {"x1": (0.01, 1), "x2": (0.01, 1)},
    {"x1": (-1, -0.01), "x2": (-1, -0.01)},
    {"x1": (-0.01, 0.01), "x2": (-0.01, 0.01)},
    {"x1": (0.001, 0.01), "x2": (-2, -1)},
    {"x1": (-2, -1), "x2": (0.001, 0.01)},
    {"x1": (0, 0.001), "x2": (10, 1000)},
    {"x1": (1, 2), "x2": (0.001, 0.01)},
    {"x1": (0.001, 0.001), "x2": (-1, 1)},  # x1 定点
    {"x1": (-1, 1), "x2": (0.001, 0.001)},  # x2 定点
]


def generate_l1_regular_cases():
    """生成 L1 regular parametric 用例 (shape × value_range 组合)"""
    cases = []
    case_num = 0
    for shape in L1_REGULAR_SHAPES:
        for vr_idx, vr in enumerate(L1_REGULAR_VALUE_RANGES):
            case_num += 1
            if len(shape) == 2:
                M, K = shape
                x1_shape = (M, K)
                x2_shape = (K, K)  # 默认 N=K (方形), 后续会替换
            else:
                B, M, K = shape
                x1_shape = (B, M, K)
                x2_shape = (B, K, K)

            # 为非方形 N 维度, 使用部分 shape
            # 选取 N = K / 2 或 K * 2 (避免太多组合)
            N_choices = [K]  # 方形
            if K >= 32:
                N_choices.append(K // 2)
            if K <= 128:
                N_choices.append(K * 2)

            for N in N_choices:
                if len(shape) == 2:
                    x1_s = (M, K)
                    x2_s = (K, N)
                else:
                    B, M, K = shape
                    x1_s = (B, M, K)
                    x2_s = (B, K, N)

                cases.append({
                    "id": f"L1_REG_{case_num:03d}",
                    "name": f"2D/3D regular {x1_s}×{x2_s} vr={vr_idx}",
                    "x1_shape": x1_s,
                    "x2_shape": x2_s,
                    "x1_range": vr["x1"],
                    "x2_range": vr["x2"],
                    "seed": 5000 + case_num,
                    "transpose_b": True,
                    "special": None,
                })
    return cases


# --- L1 transB=false 路由验证用例 (已知限制, 期望 ACLNN 错误) ---
# 仅包含代表性 shape, 不做全量覆盖

L1_TRANSB_FALSE_ROUTE_CASES = [
    {
        "id": "L1_TBF_001", "name": "2D最小shape transB=false [路由验证]",
        "x1_shape": (16, 16), "x2_shape": (16, 16),
        "x1_range": (-1, 1), "x2_range": (0.01, 1), "seed": 2001,
        "transpose_b": False, "special": None,
        "expect_error": True,
    },
    {
        "id": "L1_TBF_002", "name": "3D最小shape transB=false [路由验证]",
        "x1_shape": (2, 16, 16), "x2_shape": (2, 16, 16),
        "x1_range": (0.01, 1), "x2_range": (0, 0.001), "seed": 2002,
        "transpose_b": False, "special": None,
        "expect_error": True,
    },
    {
        "id": "L1_TBF_003", "name": "2D非对称K=32 transB=false [路由验证]",
        "x1_shape": (16, 32), "x2_shape": (32, 16),
        "x1_range": (-2, -1), "x2_range": (-2, -1), "seed": 2003,
        "transpose_b": False, "special": None,
        "expect_error": True,
    },
]


# --- 确定性测试用例 (TEST.md §7) ---
# spec.yaml determinism: required=true, bitwise_reproducible=false

DETERMINISM_TEST_CASES = [
    {
        "id": "DET_001", "name": "确定性 2D (32,32)×(32,32)",
        "x1_shape": (32, 32), "x2_shape": (32, 32),
        "x1_range": (-1, 1), "x2_range": (-1, 1), "seed": 6001,
        "transpose_b": True, "special": None,
    },
    {
        "id": "DET_002", "name": "确定性 3D (4,32,64)×(4,64,32)",
        "x1_shape": (4, 32, 64), "x2_shape": (4, 64, 32),
        "x1_range": (-0.5, 0.5), "x2_range": (-0.5, 0.5), "seed": 6002,
        "transpose_b": True, "special": None,
    },
]


# ============================================================================
# 数据生成
# ============================================================================

def generate_input_data(tc):
    """
    根据 tc 参数生成 x1, x2 输入数据 (CPU bf16 tensor)

    处理 special 模式:
      - None: 正常随机数据
      - all_same_x1/all_same_x2/all_same_both: 定点值 (low==high)
      - all_zero_x1/all_zero_x2/all_zero_both: 全零
      - nan_one_element_x1: 注入1个NaN到x1
      - inf_one_element_x1: 注入1个Inf到x1
      - bf16_min_max: x1填充bf16_min_normal, x2填充bf16_max_normal
    """
    special = tc.get("special", None)

    if special == "bf16_min_max":
        x1 = fill_bf16_min_normal(tc["x1_shape"])
        x2 = fill_bf16_max_normal(tc["x2_shape"])
        return x1, x2

    # 生成基础数据
    x1_low, x1_high = tc["x1_range"]
    x2_low, x2_high = tc["x2_range"]

    # 特殊模式调整范围
    if special in ("all_zero_x1", "all_zero_x2", "all_zero_both"):
        if special in ("all_zero_x1", "all_zero_both"):
            x1_low, x1_high = 0, 0
        if special in ("all_zero_x2", "all_zero_both"):
            x2_low, x2_high = 0, 0

    x1 = generate_bf16_data(tc["x1_shape"], x1_low, x1_high, tc["seed"])
    x2 = generate_bf16_data(tc["x2_shape"], x2_low, x2_high, tc["seed"] + 1)

    # 注入特殊值
    if special == "nan_one_element_x1":
        x1 = inject_nan_one_element(x1, seed=999)
    elif special == "inf_one_element_x1":
        x1 = inject_inf_one_element(x1, seed=998)

    return x1, x2


# ============================================================================
# 单条测试执行
# ============================================================================

def run_test(tc, lib_loaded=True):
    """
    执行单条测试用例

    参数:
        tc: 测试用例字典
        lib_loaded: 是否已加载共享库 (默认True)

    返回:
        dict: {"passed": bool, "id": str, "name": str, "details": str}
    """
    tc_id = tc.get("id", "unknown")
    tc_name = tc.get("name", "unknown")
    transpose_b = tc.get("transpose_b", True)
    expect_error = tc.get("expect_error", False)
    compare_mode = tc.get("compare_mode", "standard")

    print(f"\n测试: [{tc_id}] {tc_name}")
    print(f"  x1_shape={tc['x1_shape']}, x2_shape={tc['x2_shape']}, "
          f"transB={transpose_b}, special={tc.get('special', None)}")

    # 生成输入数据 (每次全新 tensor)
    x1_cpu, x2_cpu = generate_input_data(tc)

    # 验证 shape
    assert x1_cpu.shape == tc["x1_shape"], \
        f"x1 shape 不匹配: {x1_cpu.shape} vs {tc['x1_shape']}"
    assert x2_cpu.shape == tc["x2_shape"], \
        f"x2 shape 不匹配: {x2_cpu.shape} vs {tc['x2_shape']}"

    if not torch.npu.is_available():
        print("  [SKIP] NPU 不可用")
        return {"passed": None, "id": tc_id, "name": tc_name, "details": "NPU unavailable"}

    # 每次创建全新 NPU tensor
    x1_npu = x1_cpu.to("npu")
    x2_npu = x2_cpu.to("npu")

    # 执行算子
    try:
        result_npu = torch.ops.matmul_bf16.forward(
            x1_npu, x2_npu, transpose_a=False, transpose_b=transpose_b)
        result_cpu = result_npu.cpu()

        if expect_error:
            # transB=false 路由验证: 如果算子成功执行, 标记为意外通过
            print(f"  [UNEXPECTED_PASS] transB=false 未返回错误 (路由验证失败)")
            return {"passed": False, "id": tc_id, "name": tc_name,
                    "details": "transB=false expected error but got success"}

    except Exception as e:
        if expect_error:
            # transB=false 路由验证: 期望错误, 正确
            print(f"  [ROUTE_VERIFY_PASS] transB=false 返回错误: {e}")
            return {"passed": True, "id": tc_id, "name": tc_name,
                    "details": f"expected error: {e}"}
        else:
            # 非期望错误: 标记为失败
            print(f"  [ERROR] 算子执行异常: {e}")
            return {"passed": False, "id": tc_id, "name": tc_name,
                    "details": f"unexpected error: {e}"}

    # 计算 golden
    golden = compute_golden_matmul(x1_cpu, x2_cpu)

    # 精度比对
    if compare_mode == "nan_propagation":
        cmp = compare_nan_propagation(golden, result_cpu)
    elif compare_mode == "zero_propagation":
        cmp = compare_zero_propagation(golden, result_cpu)
    else:
        cmp = compare_results(golden, result_cpu)

    passed = cmp["passed"]
    print(f"  结果: {'PASS' if passed else 'FAIL'}")

    # 用例间冷却
    if CASE_COOLDOWN_MS > 0:
        time.sleep(CASE_COOLDOWN_MS / 1000.0)

    return {"passed": passed, "id": tc_id, "name": tc_name, "details": cmp.get("details", "")}


# ============================================================================
# 确定性测试执行
# ============================================================================

def run_determinism_test(tc):
    """
    执行确定性测试: 同一组输入连续执行2次, 验证输出数值一致

    spec.yaml determinism:
      required=true, bitwise_reproducible=false
      验证方法: 同输入2次执行, 输出数值一致 (非 bitwise 一致)
    """
    tc_id = tc.get("id", "unknown")
    tc_name = tc.get("name", "unknown")

    print(f"\n确定性测试: [{tc_id}] {tc_name}")
    print(f"  x1_shape={tc['x1_shape']}, x2_shape={tc['x2_shape']}")

    if not torch.npu.is_available():
        print("  [SKIP] NPU 不可用")
        return {"passed": None, "id": tc_id, "name": tc_name, "details": "NPU unavailable"}

    # 生成输入数据
    x1_cpu, x2_cpu = generate_input_data(tc)

    # 第一次执行
    x1_npu_1 = x1_cpu.clone().to("npu")
    x2_npu_1 = x2_cpu.clone().to("npu")
    result1 = torch.ops.matmul_bf16.forward(
        x1_npu_1, x2_npu_1, transpose_a=False, transpose_b=True).cpu()

    # 第二次执行 (全新 tensor)
    x1_npu_2 = x1_cpu.clone().to("npu")
    x2_npu_2 = x2_cpu.clone().to("npu")
    result2 = torch.ops.matmul_bf16.forward(
        x1_npu_2, x2_npu_2, transpose_a=False, transpose_b=True).cpu()

    # 数值一致性比对 (非 bitwise, 使用 bf16 精度范围)
    # spec: bitwise_reproducible=false, 但数值应一致
    # 使用 rtol=0 (要求完全一致), atol=0 (要求完全一致)
    # bf16 确定性: 相同输入应产生相同输出 (非 bitwise 但数值一致)
    consistent = torch.equal(result1, result2)

    if consistent:
        print(f"  [PASS] 两次执行结果完全一致 (确定性验证通过)")
    else:
        # 检查差异量
        diff = (result1.float() - result2.float()).abs()
        max_diff = diff.max().item()
        diff_count = (diff > 0).sum().item()
        print(f"  [FAIL] 两次执行结果不一致: max_diff={max_diff:.6e}, "
              f"diff_count={diff_count}")

    if CASE_COOLDOWN_MS > 0:
        time.sleep(CASE_COOLDOWN_MS / 1000.0)

    return {"passed": consistent, "id": tc_id, "name": tc_name,
            "details": "determinism check"}


# ============================================================================
# 测试用例收集
# ============================================================================

def get_all_test_cases():
    """收集所有测试用例"""
    cases = []

    # L0 用例
    cases.extend(L0_TEST_CASES)

    # L1 extreme 用例
    cases.extend(L1_EXTREME_TEST_CASES)

    # L1 shape 多样性用例
    cases.extend(L1_SHAPE_DIVERSITY_TEST_CASES)

    # L1 regular parametric 用例
    cases.extend(generate_l1_regular_cases())

    # L1 transB=false 路由验证
    cases.extend(L1_TRANSB_FALSE_ROUTE_CASES)

    return cases


def get_test_cases_by_level(level):
    """按级别收集测试用例"""
    if level == "L0":
        return L0_TEST_CASES
    elif level == "L1":
        cases = []
        cases.extend(L1_EXTREME_TEST_CASES)
        cases.extend(L1_SHAPE_DIVERSITY_TEST_CASES)
        cases.extend(generate_l1_regular_cases())
        cases.extend(L1_TRANSB_FALSE_ROUTE_CASES)
        return cases
    elif level == "ALL":
        return get_all_test_cases()
    else:
        return get_all_test_cases()


# ============================================================================
# 主函数
# ============================================================================

def main():
    parser = argparse.ArgumentParser(
        description="ST 测试 - matmul_bf16 ACLNN 两段式接口 PyTorch 接入验证")
    parser.add_argument("--lib", required=True,
                        help="共享库路径 (libtorch_adapter.so)")
    parser.add_argument("--case", type=int, default=None,
                        help="执行指定测试用例编号 (0-based)")
    parser.add_argument("--level", default="ALL",
                        choices=["L0", "L1", "ALL"],
                        help="执行指定级别的测试用例")
    parser.add_argument("--determinism", action="store_true",
                        help="仅执行确定性测试")
    args = parser.parse_args()

    print(f"\n加载共享库: {args.lib}")
    args.lib = os.path.realpath(args.lib)
    if not os.path.exists(args.lib):
        print(f"错误: 文件不存在 {args.lib}")
        sys.exit(1)

    torch.ops.load_library(args.lib)
    print("共享库加载成功")

    # Golden 自测
    golden_passed = test_golden_correctness()
    print(f"\nGolden 自测: {'PASS' if golden_passed else 'FAIL'}")
    if not golden_passed:
        print("错误: Golden 自测失败, 停止测试")
        sys.exit(1)

    # 确定性测试
    if args.determinism:
        print(f"\n{'=' * 60}")
        print("确定性测试")
        print(f"{'=' * 60}")

        results = []
        for tc in DETERMINISM_TEST_CASES:
            result = run_determinism_test(tc)
            results.append(result)

        det_passed = sum(1 for r in results if r["passed"] == True)
        det_failed = sum(1 for r in results if r["passed"] == False)
        det_skipped = sum(1 for r in results if r["passed"] is None)

        print(f"\n确定性测试汇总: 通过={det_passed}, 失败={det_failed}, 跳过={det_skipped}")
        return 0 if det_failed == 0 else 1

    # 功能/精度测试
    test_cases = get_test_cases_by_level(args.level)

    if args.case is not None:
        all_cases = get_all_test_cases()
        if args.case < 0 or args.case >= len(all_cases):
            print(f"错误: 测试用例编号超出范围 (0-{len(all_cases)-1})")
            sys.exit(1)
        test_cases = [all_cases[args.case]]

    results = []

    print(f"\n{'=' * 60}")
    print(f"设备: NPU | 测试级别: {args.level} | 用例数: {len(test_cases)}")
    print(f"{'=' * 60}")

    passed_count = 0
    failed_count = 0
    skipped_count = 0

    for tc in test_cases:
        result = run_test(tc)
        if result["passed"] is None:
            skipped_count += 1
        elif result["passed"]:
            passed_count += 1
        else:
            failed_count += 1
        results.append(result)

    print(f"\nNPU 测试汇总:")
    print(f"  通过: {passed_count}")
    print(f"  失败: {failed_count}")
    print(f"  跳过: {skipped_count}")

    print(f"\n{'=' * 60}")
    print("总体测试报告")
    print(f"{'=' * 60}")

    total_passed = sum(1 for r in results if r["passed"] == True)
    total_failed = sum(1 for r in results if r["passed"] == False)
    total_skipped = sum(1 for r in results if r["passed"] is None)

    print(f"总计: {len(results)}")
    print(f"通过: {total_passed}")
    print(f"失败: {total_failed}")
    print(f"跳过: {total_skipped}")
    print(f"{'=' * 60}")

    if total_failed > 0:
        print("\n失败的测试用例:")
        for r in results:
            if r["passed"] == False:
                print(f"  - [{r['id']}] {r['name']}: {r['details']}")

    # 确定性测试 (自动包含在 ALL 级别)
    if args.level in ("ALL", "L1") and args.case is None:
        print(f"\n{'=' * 60}")
        print("确定性测试")
        print(f"{'=' * 60}")

        for tc in DETERMINISM_TEST_CASES:
            det_result = run_determinism_test(tc)
            results.append(det_result)
            if det_result["passed"] == True:
                passed_count += 1
            elif det_result["passed"] == False:
                failed_count += 1

    return 0 if total_failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())