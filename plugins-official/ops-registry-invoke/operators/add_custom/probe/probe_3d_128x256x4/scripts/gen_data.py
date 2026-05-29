# Copyright (c) 2026 Huawei Technologies Co., Ltd.
# ... license ...

# ============================================================================
# 测试数据生成脚本 - AddCustom 穿刺验证 (probe_3d_128x256x4)
# Shape: [4, 128, 256], dtype: float16, total elements: 131072
# ============================================================================

import numpy as np
import os

from golden import compute_golden

os.makedirs("input", exist_ok=True)
os.makedirs("output", exist_ok=True)

# 数据规格: 3D shape [4, 128, 256] → flat length = 131072
shape = (4, 128, 256)
total_length = 4 * 128 * 256
dtype = np.float16

# 生成输入数据: 使用固定种子保证可复现
np.random.seed(42)
x = np.random.randn(*shape).astype(dtype)
y = np.random.randn(*shape).astype(dtype)

x.tofile("input/input_x.bin")
y.tofile("input/input_y.bin")

# 计算 golden
golden = compute_golden(x, y)
golden.tofile("output/golden.bin")

print(f"Generated test data: shape={shape}, total={total_length} elements, dtype={dtype}")
print(f"  input/input_x.bin: {x.shape}, {x.dtype}")
print(f"  input/input_y.bin: {y.shape}, {y.dtype}")
print(f"  output/golden.bin: {golden.shape}, {golden.dtype}")
