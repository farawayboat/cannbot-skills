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
# 测试数据生成脚本 - probe_multicore_10000
# 配置: TK_ELEWISE, float16, Shape[10000], 5核
# ============================================================================

import numpy as np
import os

from golden import compute_golden

os.makedirs("input", exist_ok=True)
os.makedirs("output", exist_ok=True)

# 数据规格: float16, 10000 elements
total_length = 10000
dtype = np.float16

# 生成输入数据（使用确定性的随机种子）
np.random.seed(42)
x = np.random.randn(total_length).astype(dtype)
y = np.random.randn(total_length).astype(dtype)

x.tofile("input/input_x.bin")
y.tofile("input/input_y.bin")

# 计算 golden
golden = compute_golden(x, y)
golden.tofile("output/golden.bin")

print(f"Generated test data: {total_length} elements, dtype={dtype}")
print(f"  input/input_x.bin: {x.shape}, {x.dtype}")
print(f"  input/input_y.bin: {y.shape}, {y.dtype}")
print(f"  output/golden.bin: {golden.shape}, {golden.dtype}")
