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
# Abs 算子测试数据生成脚本
# ============================================================================

import numpy as np
import os

os.makedirs("input", exist_ok=True)
os.makedirs("output", exist_ok=True)

# Abs 算子参数: shape=[1,128], dtype=float16
total_length = 128
dtype = np.float16

# 生成输入数据: [-10.0, 10.0] 范围的随机浮点数（正负混合）
np.random.seed(42)
x = np.random.uniform(-10.0, 10.0, total_length).astype(dtype)

x.tofile("input/input_x.bin")

# 计算 golden: numpy abs
golden = np.abs(x)
golden.tofile("output/golden.bin")

print(f"Generated test data: {total_length} elements, dtype={dtype}")
print(f"  input/input_x.bin: {x.shape}, {x.dtype}")
print(f"  output/golden.bin: {golden.shape}, {golden.dtype}")
print(f"  x range: [{x.min():.4f}, {x.max():.4f}]")
