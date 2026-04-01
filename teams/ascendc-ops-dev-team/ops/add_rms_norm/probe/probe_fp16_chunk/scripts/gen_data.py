#!/usr/bin/env python3
"""
Generate test data for AddRmsNorm probe: fp16 chunk mode.
Shape: [1, 4, 16384], dtype: float16
TilingKey: D_T_X=fp16, NEED_CHUNK=1
"""

import numpy as np
import os

os.makedirs("input", exist_ok=True)
os.makedirs("output", exist_ok=True)

# Shape parameters
batch = 1
seq_len = 4
hidden_size = 16384
shape = (batch, seq_len, hidden_size)
total_rows = batch * seq_len  # 4
dtype = np.float16
epsilon = 1e-5

# Generate input data with controlled range to avoid fp16 overflow
np.random.seed(42)
x1 = np.random.randn(*shape).astype(dtype)
x2 = np.random.randn(*shape).astype(dtype)
gamma = np.random.randn(hidden_size).astype(dtype)

x1.tofile("input/input_x1.bin")
x2.tofile("input/input_x2.bin")
gamma.tofile("input/input_gamma.bin")

# Compute golden using fp32 for reference precision
x1_f32 = x1.astype(np.float32)
x2_f32 = x2.astype(np.float32)
gamma_f32 = gamma.astype(np.float32)

# Step 1: Residual add
x_add = x1_f32 + x2_f32  # (batch, seq_len, hidden_size)

# Step 2: RMS norm (standard PyTorch CPU float32 as golden)
x_sq = x_add ** 2
mean_sq = np.mean(x_sq, axis=-1, keepdims=True)
rms = np.sqrt(mean_sq + epsilon)

# Step 3: Normalize + scale
y = (x_add / rms) * gamma_f32

# Cast outputs back to fp16
y_fp16 = y.astype(dtype)
x_out_fp16 = x_add.astype(dtype)

y_fp16.tofile("output/golden_y.bin")
x_out_fp16.tofile("output/golden_x.bin")

print(f"Generated AddRmsNorm probe data (chunk mode):")
print(f"  Shape: {shape}, dtype: {dtype}, epsilon: {epsilon}")
print(f"  total_rows: {total_rows}, hidden_size: {hidden_size}")
print(f"  input/input_x1.bin: {x1.shape}")
print(f"  input/input_x2.bin: {x2.shape}")
print(f"  input/input_gamma.bin: {gamma.shape}")
print(f"  output/golden_y.bin: {y_fp16.shape}")
print(f"  output/golden_x.bin: {x_out_fp16.shape}")
print(f"  x1 range: [{x1.min()}, {x1.max()}]")
print(f"  x_add range: [{x_add.min():.4f}, {x_add.max():.4f}]")
print(f"  rms range: [{rms.min():.4f}, {rms.max():.4f}]")
print(f"  y range: [{y.min():.4f}, {y.max():.4f}]")
