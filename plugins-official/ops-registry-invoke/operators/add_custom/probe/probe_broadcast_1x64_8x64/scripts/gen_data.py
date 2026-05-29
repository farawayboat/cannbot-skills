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
# 测试数据生成脚本 - probe_broadcast_1x64_8x64
# 配置: TK_BROADCAST, float16, Shape input1=[1,64], input2=[8,64]
# ============================================================================

import numpy as np
import os

from golden import compute_golden

os.makedirs("input", exist_ok=True)
os.makedirs("output", exist_ok=True)

# 数据规格: float16
# input1: [1, 64] — 1 行 64 列 (broadcast source)
# input2: [8, 64] — 8 行 64 列
dtype = np.float16

# 生成确定性随机数据
np.random.seed(42)

# input1 = [1, 64], 1 行
x = np.random.randn(1, 64).astype(dtype)

# input2 = [8, 64], 8 行
y = np.random.randn(8, 64).astype(dtype)

x.tofile("input/input_x.bin")
y.tofile("input/input_y.bin")

# 计算 golden: numpy 自动广播 [1,64] + [8,64] → [8,64]
golden = compute_golden(x, y)
golden.tofile("output/golden.bin")

print(f"Generated test data:")
print(f"  input_x: shape={x.shape}, dtype={x.dtype}, {x.nbytes} bytes")
print(f"  input_y: shape={y.shape}, dtype={y.dtype}, {y.nbytes} bytes")
print(f"  golden:  shape={golden.shape}, dtype={golden.dtype}, {golden.nbytes} bytes")
print(f"  Broadcast: [1,64] + [8,64] -> [{golden.shape[0]},{golden.shape[1]}] (axis=-2)")
