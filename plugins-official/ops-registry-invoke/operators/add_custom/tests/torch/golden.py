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
CPU Golden 计算模块 - add_custom 算子

参考实现：torch.add（来源：spec.yaml math_semantics.reference_oracle）
"""

import torch


def compute_golden_add(x1: torch.Tensor, x2: torch.Tensor) -> torch.Tensor:
    """计算逐元素加法的 golden 结果: out = x1 + x2"""
    return x1 + x2


# ============================================================================
# Golden 正确性自测
# ============================================================================

def test_golden_correctness() -> bool:
    """验证 golden 函数本身的正确性"""
    test_cases = [
        {
            "name": "普通浮点数加法",
            "x1": torch.tensor([1.0, 2.0, 3.0, 4.0, 5.0]),
            "x2": torch.tensor([5.0, 4.0, 3.0, 2.0, 1.0]),
            "expected": torch.tensor([6.0, 6.0, 6.0, 6.0, 6.0]),
        },
        {
            "name": "正负数抵消",
            "x1": torch.tensor([-1.0, 2.5, -3.7, 0.0, 100.5]),
            "x2": torch.tensor([1.0, -2.5, 3.7, 0.0, -100.5]),
            "expected": torch.tensor([0.0, 0.0, 0.0, 0.0, 0.0]),
        },
        {
            "name": "零元恒等 (a+0=a)",
            "x1": torch.tensor([10.0, 20.0, 30.0]),
            "x2": torch.tensor([0.0, 0.0, 0.0]),
            "expected": torch.tensor([10.0, 20.0, 30.0]),
        },
        {
            "name": "广播：标量 + tensor",
            "x1": torch.tensor(42.0),
            "x2": torch.tensor([1.0, 2.0, 3.0]),
            "expected": torch.tensor([43.0, 44.0, 45.0]),
        },
        {
            "name": "float16 精度验证",
            "x1": torch.tensor([1.0, 2.0, 3.0], dtype=torch.float16),
            "x2": torch.tensor([0.5, 1.0, 1.5], dtype=torch.float16),
            "expected": torch.tensor([1.5, 3.0, 4.5], dtype=torch.float16),
        },
        {
            "name": "bfloat16 精度验证",
            "x1": torch.tensor([1.0, 2.0, 3.0], dtype=torch.bfloat16),
            "x2": torch.tensor([0.5, 1.0, 1.5], dtype=torch.bfloat16),
            "expected": torch.tensor([1.5, 3.0, 4.5], dtype=torch.bfloat16),
        },
    ]

    all_passed = True
    for tc in test_cases:
        result = compute_golden_add(tc["x1"], tc["x2"])
        passed = torch.equal(result, tc["expected"])
        status = "PASS" if passed else "FAIL"
        if not passed:
            print(f"    {tc['name']}: {status} (got={result}, expected={tc['expected']})")
        else:
            print(f"    {tc['name']}: {status}")
        all_passed = all_passed and passed

    return all_passed
