# ----------------------------------------------------------------------------------------------------------
# Copyright (c) 2026 Huawei Technologies Co., Ltd.
# This program is free software, you can redistribute it and/or modify it under the terms and conditions of
# CANN Open Software License Agreement Version 2.0 (the "License").
# Please refer to the License for details. You may not use this file except in compliance with the License.
# THIS SOFTWARE IS PROVIDED ON AN "AS IS" BASIS, WITHOUT WARRANTIES OF ANY KIND, EITHER EXPRESS OR IMPLIED,
# INCLUDING BUT NOT LIMITED TO NON-INFRINGEMENT, MERCHANTABILITY, OR FITNESS FOR A PARTICULAR PURPOSE.
# See LICENSE in the root of the software repository for the full text of the License.
# ----------------------------------------------------------------------------------------------------------

# ============================================================================
# 测试数据生成脚本 - probe_broadcast_scalar_scalar
# TilingKey: TK_BROADCAST (0x01)
# Dtype: float32
# Shape: input1=[], input2=[] (双标量)
# ============================================================================

import numpy as np
import os

from golden import compute_golden

os.makedirs("input", exist_ok=True)
os.makedirs("output", exist_ok=True)

# 穿刺参数: 双标量 float32
dtype = np.float32

# 生成标量输入数据 - 每个输入只有一个元素
np.random.seed(42)  # 固定种子确保可复现

# 多组标量组合，测试不同边界值
scalar_pairs = [
    (3.14, 2.86),           # 普通正值
    (-5.0, 5.0),            # 正负抵消
    (0.0, 0.0),             # 全零
    (1e10, 1e-10),          # 大数+小数
    (-3.14, -2.86),         # 双负值
    (float('inf'), 1.0),    # Inf + 有限值
    (float('nan'), 5.0),    # NaN + 有限值
    (65504.0, -65504.0),    # float32 最大值 + 负值
]

# 取第一组作为主测试（用于自动验证流程）
x_val, y_val = scalar_pairs[0]
x = np.array(x_val, dtype=dtype)
y = np.array(y_val, dtype=dtype)

# 额外生成多组测试数据（手动验证用）
all_inputs = []
for i, (xv, yv) in enumerate(scalar_pairs):
    all_inputs.append((np.array(xv, dtype=dtype), np.array(yv, dtype=dtype)))

# 写入主测试数据
x.tofile("input/input_x.bin")
y.tofile("input/input_y.bin")

# 计算 golden
golden = compute_golden(x, y)
golden.tofile("output/golden.bin")

print(f"Generated test data: scalar (float32)")
print(f"  input/input_x.bin: {x} ({x.dtype})")
print(f"  input/input_y.bin: {y} ({y.dtype})")
print(f"  output/golden.bin: {golden} ({golden.dtype})")
print(f"")
print(f"Additional scalar pairs for manual verification:")
for i, (xv, yv) in enumerate(scalar_pairs[1:], 1):
    gv = compute_golden(xv, yv)
    print(f"  Pair {i}: {float(xv)} + {float(yv)} = {float(gv)}")
