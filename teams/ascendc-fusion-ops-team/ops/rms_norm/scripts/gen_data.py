#!/usr/bin/env python3
"""Generate test data for RmsNorm kernel direct invoke."""

import numpy as np
import os

os.makedirs("input", exist_ok=True)
os.makedirs("output", exist_ok=True)

# ===== Shape & dtype parameters =====
M = 4
K = 256
dtype = np.float16

# ===== Generate input data =====
np.random.seed(42)
x = np.random.randn(M, K).astype(dtype)
gamma = np.random.randn(K).astype(dtype)

# ===== Golden computation (matches kernel's data path) =====
# Step 1: Cast fp16 → fp32 (lossless)
x_fp32 = x.astype(np.float32)
gamma_fp32 = gamma.astype(np.float32)

# Step 2: Compute sum(x²) per row in fp32
x_sq_sum = np.sum(x_fp32 ** 2, axis=1)  # shape (M,)

# Step 3: mean = sum / K, variance = mean + epsilon
epsilon = 1e-5
mean = x_sq_sum / K                      # shape (M,)
variance = mean + epsilon                 # shape (M,)

# Step 4: invRms = 1 / sqrt(variance)
inv_rms = 1.0 / np.sqrt(variance)        # shape (M,)

# Step 5: norm = x_fp32 * invRms (broadcast over K)
norm = x_fp32 * inv_rms[:, np.newaxis]   # shape (M, K)

# Step 6: y_fp32 = norm * gamma_fp32
y_fp32 = norm * gamma_fp32[np.newaxis, :]  # shape (M, K)

# Step 7: Cast y_fp32 → fp16 (golden output)
golden_y = y_fp32.astype(np.float16)

# ===== Save files =====
x.tofile("input/input_x.bin")
gamma.tofile("input/input_gamma.bin")
golden_y.tofile("output/golden_y.bin")

print(f"Generated x:       shape={x.shape}, dtype={x.dtype}")
print(f"Generated gamma:   shape={gamma.shape}, dtype={gamma.dtype}")
print(f"Generated golden_y: shape={golden_y.shape}, dtype={golden_y.dtype}")
print(f"Saved: input/input_x.bin ({x.nbytes} bytes)")
print(f"Saved: input/input_gamma.bin ({gamma.nbytes} bytes)")
print(f"Saved: output/golden_y.bin ({golden_y.nbytes} bytes)")
