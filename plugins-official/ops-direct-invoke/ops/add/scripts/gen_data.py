# ----------------------------------------------------------------------------------------------------------
# Copyright (c) 2026 Huawei Technologies Co., Ltd.
# 测试数据生成脚本
# 用法: python3 gen_data.py [total_length] [dtype]
#   dtype: fp32 (默认) 或 fp16
# ----------------------------------------------------------------------------------------------------------

import numpy as np
import sys
import os

os.makedirs("input", exist_ok=True)
os.makedirs("output", exist_ok=True)

# 解析参数
total_length = int(sys.argv[1]) if len(sys.argv) > 1 else 32768
dtype_str = sys.argv[2] if len(sys.argv) > 2 else "fp32"

if dtype_str == "fp16":
    dtype = np.float16
else:
    dtype = np.float32

# 生成输入数据
np.random.seed(42)
x = np.random.randn(total_length).astype(dtype)
y = np.random.randn(total_length).astype(dtype)

# 保存输入
x.tofile("input/input_x.bin")
y.tofile("input/input_y.bin")

# 计算 golden（使用 FP64 提高精度，再转回目标 dtype）
golden = x.astype(np.float64) + y.astype(np.float64)
golden = golden.astype(dtype)
golden.tofile("output/golden.bin")

print(f"Generated test data: {total_length} elements, dtype={dtype}")
print(f"  input/input_x.bin: {x.shape}, {x.dtype}")
print(f"  input/input_y.bin: {y.shape}, {y.dtype}")
print(f"  output/golden.bin: {golden.shape}, {golden.dtype}")
