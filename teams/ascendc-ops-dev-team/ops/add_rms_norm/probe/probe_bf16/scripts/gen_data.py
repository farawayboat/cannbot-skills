#!/usr/bin/env python3
"""
Generate test data for AddRmsNorm probe: bf16 chunk mode.
Shape: [2, 128, 256], dtype: bfloat16
TilingKey: D_T_X=bf16, NEED_CHUNK=1

The golden mirrors the kernel's actual computation path:
  1. Cast bf16 inputs -> fp32
  2. Add in fp32
  3. Cast x to bf16 (this is the x output, and is also what Pass 2 reads back)
  4. For RMS: use fp32 x (before quantization) for sum(x^2)
  5. For y: read x as bf16 from "GM" (simulated by casting), cast to fp32, normalize, scale
  6. Cast y to bf16

Note: The kernel accumulates sum(x^2) from fp32 x (before bf16 quantization),
so the golden should do the same.
"""

import numpy as np
import os
import ml_dtypes

os.makedirs("input", exist_ok=True)
os.makedirs("output", exist_ok=True)

# Shape parameters
batch = 2
seq_len = 128
hidden_size = 256
shape = (batch, seq_len, hidden_size)
total_rows = batch * seq_len  # 256
dtype = ml_dtypes.bfloat16
epsilon = 1e-5

# Generate input data with controlled range
np.random.seed(42)
x1 = np.random.randn(*shape).astype(dtype)
x2 = np.random.randn(*shape).astype(dtype)
gamma = np.random.randn(hidden_size).astype(dtype)

x1.tofile("input/input_x1.bin")
x2.tofile("input/input_x2.bin")
gamma.tofile("input/input_gamma.bin")

# ===== Golden computation matching kernel's data path =====

# Cast bf16 -> fp32 (lossless)
x1_f32 = x1.astype(np.float32)
x2_f32 = x2.astype(np.float32)
gamma_f32 = gamma.astype(np.float32)

# Step 1: Residual add in fp32
x_add_f32 = x1_f32 + x2_f32  # (batch, seq_len, hidden_size)

# x output: Cast fp32 -> bf16 (this is what gets written to GM)
x_out_bf16 = x_add_f32.astype(dtype)

# Step 2: RMS computation uses fp32 x (before bf16 quantization)
# The kernel computes squareBuf from xFp32Buf (the fp32 Add result)
# and accumulates sum(x^2) in fp32 using scalar accumulation
x_sq = x_add_f32 ** 2
sum_sq = np.sum(x_sq, axis=-1, keepdims=True)  # fp32 accumulation
mean_sq = sum_sq / hidden_size
rms = np.sqrt(mean_sq + epsilon)
inv_rms = 1.0 / rms  # fp32

# Step 3: Pass 2 reads x back as bf16 from GM, casts to fp32
# Simulate: x_out_bf16 -> fp32
x_pass2_f32 = x_out_bf16.astype(np.float32)

# Normalize: x * invRms (in fp32)
norm_f32 = x_pass2_f32 * inv_rms

# Scale: norm * gamma (in fp32)
y_f32 = norm_f32 * gamma_f32

# Cast y to bf16
y_bf16 = y_f32.astype(dtype)

y_bf16.tofile("output/golden_y.bin")
x_out_bf16.tofile("output/golden_x.bin")

print(f"Generated AddRmsNorm probe data (bf16 chunk mode):")
print(f"  Shape: {shape}, dtype: {dtype}, epsilon: {epsilon}")
print(f"  total_rows: {total_rows}, hidden_size: {hidden_size}")
print(f"  input/input_x1.bin: {x1.shape}")
print(f"  input/input_x2.bin: {x2.shape}")
print(f"  input/input_gamma.bin: {gamma.shape}")
print(f"  output/golden_y.bin: {y_bf16.shape}")
print(f"  output/golden_x.bin: {x_out_bf16.shape}")
print(f"  x1 range: [{x1.min()}, {x1.max()}]")
print(f"  x_add range: [{x_add_f32.min():.4f}, {x_add_f32.max():.4f}]")
print(f"  rms range: [{rms.min():.4f}, {rms.max():.4f}]")
print(f"  y range: [{y_f32.min():.4f}, {y_f32.max():.4f}]")
