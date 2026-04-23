# ----------------------------------------------------------------------------------------------------------
# Copyright (c) 2026 Huawei Technologies Co., Ltd.
# 结果验证脚本
# 用法: python3 verify_result.py <output.bin> <golden.bin> [dtype]
#   dtype: fp32 (默认) 或 fp16
# ----------------------------------------------------------------------------------------------------------

import numpy as np
import sys

# 解析参数
dtype_str = sys.argv[3] if len(sys.argv) > 3 else "fp32"

if dtype_str == "fp16":
    dtype = np.float16
    # FP16 社区精度标准: MARE < 2^-10 ≈ 0.000977
    rtol = 1e-3
    atol = 1e-3
else:
    dtype = np.float32
    # FP32 社区精度标准: MARE < 2^-13 ≈ 0.000122
    rtol = 1e-5
    atol = 1e-5

def verify_result(output_path, golden_path):
    output = np.fromfile(output_path, dtype=dtype)
    golden = np.fromfile(golden_path, dtype=dtype)

    if output.shape != golden.shape:
        print(f"Shape mismatch: output {output.shape} vs golden {golden.shape}")
        return False

    diff = np.abs(output.astype(np.float64) - golden.astype(np.float64))
    max_diff = np.max(diff)
    mean_diff = np.mean(diff)

    # 计算 MARE (Mean Absolute Relative Error)
    abs_golden = np.abs(golden.astype(np.float64))
    # 避免除零：仅对 golden != 0 的元素计算相对误差
    nonzero_mask = abs_golden > 1e-10
    if np.any(nonzero_mask):
        relative_errors = diff[nonzero_mask] / abs_golden[nonzero_mask]
        mare = np.mean(relative_errors)
        max_re = np.max(relative_errors)
    else:
        mare = 0.0
        max_re = 0.0

    # 使用 allclose 做元素级判定
    passed = np.allclose(output, golden, rtol=rtol, atol=atol)

    print(f"dtype={dtype_str}, shape={output.shape}")
    print(f"  Max diff:  {max_diff:.6e}")
    print(f"  Mean diff: {mean_diff:.6e}")
    print(f"  MARE:      {mare:.6e}")
    print(f"  Max RE:    {max_re:.6e}")

    if passed:
        print(f"Verification PASSED!")
    else:
        print(f"Verification FAILED!")
        mismatches = np.where(diff > atol + rtol * abs_golden)[0]
        print(f"  Mismatch count: {len(mismatches)} / {len(golden)}")
        if len(mismatches) > 0 and len(mismatches) <= 10:
            for idx in mismatches:
                print(f"    [{idx}] output={output[idx]}, golden={golden[idx]}, diff={diff[idx]:.6e}")

    return passed

if __name__ == "__main__":
    if len(sys.argv) < 3:
        print("Usage: python verify_result.py <output.bin> <golden.bin> [fp32|fp16]")
        sys.exit(1)

    success = verify_result(sys.argv[1], sys.argv[2])
    sys.exit(0 if success else 1)
