"""
Copyright (c) 2026 Huawei Technologies Co., Ltd.
quant_matmul_gelu_example 精度比对 — BF16 MERE/MARE

BF16 threshold: 2^-7 ≈ 7.81e-3
"""

import numpy as np

BF16_THRESHOLD = 7.8125e-3

def bf16_to_fp32(bf16_val):
    fp32_bits = np.uint32(bf16_val.astype(np.uint16)) << 16
    return fp32_bits.view(np.float32).astype(np.float64)

def fp32_to_bf16(fp32_val):
    fp32_bits = fp32_val.view(np.uint32)
    return (fp32_bits >> 16).astype(np.uint16)

def compare_bf16(golden_fp32, actual_bf16, threshold=BF16_THRESHOLD):
    if isinstance(actual_bf16, np.ndarray) and actual_bf16.dtype == np.uint16:
        actual_fp32 = np.array([bf16_to_fp32(v) for v in actual_bf16.flat], dtype=np.float64).reshape(golden_fp32.shape)
    else:
        actual_fp32 = actual_bf16.float().cpu().numpy().astype(np.float64)

    golden = golden_fp32.astype(np.float64)

    abs_err = np.abs(actual_fp32 - golden)
    rel_err = abs_err / (np.abs(golden) + 1e-7)

    mere = np.mean(rel_err)
    mare = np.max(rel_err)
    mare_threshold = 10.0 * threshold

    passed = (mere < threshold) and (mare < mare_threshold)

    return {
        "passed": passed,
        "mere": float(mere),
        "mare": float(mare),
        "threshold": threshold,
        "mare_threshold": mare_threshold,
        "max_abs_err": float(np.max(abs_err)),
    }

def compare_fp32_exact(golden_int, actual_int):
    mismatch = np.sum(golden_int != actual_int)
    return mismatch == 0