#!/usr/bin/env python3
"""
Generate test data for AddRmsNorm probe: fp32 chunk mode.
Shape: [2, 128, 256], dtype: float32
TilingKey: D_T_X=fp32, NEED_CHUNK=1
"""

import numpy as np
import os

os.makedirs("input", exist_ok=True)
os.makedirs("output", exist_ok=True)

# Shape parameters
batch = 2
seq_len = 128
hidden_size = 256
shape = (batch, seq_len, hidden_size)
total_rows = batch * seq_len  # 256
dtype = np.float32
epsilon = 1e-5

# Generate input data
np.random.seed(42)
x1 = np.random.randn(*shape).astype(dtype)
x2 = np.random.randn(*shape).astype(dtype)
gamma = np.random.randn(hidden_size).astype(dtype)

x1.tofile("input/input_x1.bin")
x2.tofile("input/input_x2.bin")
gamma.tofile("input/input_gamma.bin")

# Compute golden in fp32 (native precision, no conversion needed)
# Step 1: Residual add
x_add = x1 + x2  # (batch, seq_len, hidden_size), fp32

# Step 2: RMS norm
x_sq = x_add ** 2
mean_sq = np.mean(x_sq, axis=-1, keepdims=True)
rms = np.sqrt(mean_sq + epsilon)

# Step 3: Normalize + scale
y = (x_add / rms) * gamma

# Outputs stay fp32
y.tofile("output/golden_y.bin")
x_add.tofile("output/golden_x.bin")

print(f"Generated AddRmsNorm probe data (fp32 chunk mode):")
print(f"  Shape: {shape}, dtype: {dtype}, epsilon: {epsilon}")
print(f"  total_rows: {total_rows}, hidden_size: {hidden_size}")
print(f"  input/input_x1.bin: {x1.shape}")
print(f"  input/input_x2.bin: {x2.shape}")
print(f"  input/input_gamma.bin: {gamma.shape}")
print(f"  output/golden_y.bin: {y.shape}")
print(f"  output/golden_x.bin: {x_add.shape}")
print(f"  x1 range: [{x1.min():.4f}, {x1.max():.4f}]")
print(f"  x_add range: [{x_add.min():.4f}, {x_add.max():.4f}]")
print(f"  rms range: [{rms.min():.4f}, {rms.max():.4f}]")
print(f"  y range: [{y.min():.4f}, {y.max():.4f}]")
