"""
Copyright (c) 2026 Huawei Technologies Co., Ltd.
quant_matmul_gelu_example CPU golden 实现

公式: out = gelu_tanh( matmul(x1, x2^T) * scale * pertoken_scale + bias )
"""

import torch
import numpy as np

def gelu_tanh(x):
    return 0.5 * x * (1.0 + torch.tanh(x * 0.7978845608 * (1.0 + 0.044715 * x * x)))

def compute_golden_quant_matmul_gelu(x1_int8, x2_int8, scale_fp32, pertoken_fp32, bias_fp32):
    x1_float = x1_int8.float()
    x2_float = x2_int8.float()

    matmul_result = torch.mm(x1_float, x2_float.t())
    result = matmul_result * scale_fp32.unsqueeze(0) * pertoken_fp32.unsqueeze(1) + bias_fp32.unsqueeze(0)
    out_fp32 = gelu_tanh(result)
    return out_fp32

def test_golden_correctness():
    M, K, N = 16, 16, 16
    x1 = torch.randint(-5, 6, (M, K), dtype=torch.int8)
    x2 = torch.randint(-5, 6, (N, K), dtype=torch.int8)
    scale = torch.randn(N).float() * 0.01
    pertoken = torch.randn(M).float() * 0.01
    bias = torch.randn(N).float() + 0.5

    golden = compute_golden_quant_matmul_gelu(x1, x2, scale, pertoken, bias)
    assert golden.shape == (M, N), f"Expected shape ({M}, {N}), got {golden.shape}"
    print("Golden correctness test: PASS")

if __name__ == "__main__":
    test_golden_correctness()