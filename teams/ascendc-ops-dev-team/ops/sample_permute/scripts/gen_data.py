#!/usr/bin/env python3
"""生成 sample_permute 测试数据和 golden 结果"""

import numpy as np
import os

os.makedirs("input", exist_ok=True)
os.makedirs("output", exist_ok=True)

# 测试参数: [m, n] = [64, 32], fp32 输入
m, n = 64, 32
dtype = np.float32

# 生成输入: 范围 [-2, 2] 以测试 clamp
np.random.seed(42)
x = np.random.uniform(-2.0, 2.0, (m, n)).astype(dtype)
x.tofile("input/input_x.bin")

# Golden 计算
def sample_permute_ref(x):
    x_t = x.astype(np.float32).transpose(1, 0)  # [m,n] -> [n,m]
    x_t = np.clip(x_t, -1.0, 1.0)
    x_t = x_t * 0.5 + 0.5
    x_t = x_t * 255.0
    x_t = np.round(x_t)
    return x_t.astype(np.uint8)

golden = sample_permute_ref(x)
golden.tofile("output/golden.bin")

print(f"Generated test data:")
print(f"  input:  x [{m}, {n}] {dtype} -> input/input_x.bin ({x.nbytes} bytes)")
print(f"  golden: y [{n}, {m}] uint8   -> output/golden.bin ({golden.nbytes} bytes)")
print(f"  x range: [{x.min():.3f}, {x.max():.3f}]")
print(f"  golden range: [{golden.min()}, {golden.max()}]")
