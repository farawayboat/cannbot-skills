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
# 测试数据生成脚本 - probe_fp32_large
# Shape: [100000] float32
# ============================================================================

import numpy as np
import os

from golden import compute_golden

os.makedirs("input", exist_ok=True)
os.makedirs("output", exist_ok=True)

# 穿刺参数: [100000] float32
total_length = 100000
dtype = np.float32

# 生成输入数据 - 使用随机值，确保各种数值场景
np.random.seed(42)  # 固定种子确保可复现
x = np.random.randn(total_length).astype(dtype)
y = np.random.randn(total_length).astype(dtype)

# 添加一些边界值
x[0] = np.float32(0.0)
y[0] = np.float32(0.0)
x[1] = np.float32(1.0)
y[1] = np.float32(-1.0)
x[2] = np.float32(1e10)    # 大值
y[2] = np.float32(1e10)    # 大值
x[3] = np.float32(1e-10)   # 小值
y[3] = np.float32(-1e-10)  # 小值
x[4] = np.float32(3.14159265)  # π
y[4] = np.float32(2.71828183)  # e

x.tofile("input/input_x.bin")
y.tofile("input/input_y.bin")

# 计算 golden
golden = compute_golden(x, y)
golden.tofile("output/golden.bin")

print(f"Generated test data: {total_length} elements, dtype={dtype}")
print(f"  input/input_x.bin: {x.shape}, {x.dtype}, range=[{x.min()}, {x.max()}]")
print(f"  input/input_y.bin: {y.shape}, {y.dtype}, range=[{y.min()}, {y.max()}]")
print(f"  output/golden.bin: {golden.shape}, {golden.dtype}")
