# ----------------------------------------------------------------------------------------------------------
# Copyright (c) 2026 Huawei Technologies Co., Ltd.
# This program is free software, you can redistribute it and/or modify it under the terms and conditions of
# CANN Open Software License Agreement Version 2.0 (the "License").
# Please refer to the License for details. You may not use this file except in compliance with the License.
# THIS SOFTWARE IS PROVIDED ON AN "AS IS" BASIS, WITHOUT WARRANTIES OF ANY KIND, EITHER EXPRESS OR IMPLIED,
# INCLUDING BUT NOT LIMITED TO NON-INFRINGEMENT, MERCHANTABILITY, OR FITNESS FOR A PARTICULAR PURPOSE.
# See LICENSE in the root of the software repository for the full text of the License.
# ----------------------------------------------------------------------------------------------------------

# ============================================================================
# Abs 算子结果验证脚本
# ============================================================================
# 精度标准: FP16 Threshold = 2^-10 ≈ 0.000977
# 验证方法: MERE (Max Element-wise Relative Error) < Threshold
#           MARE (Mean Absolute Relative Error) < 10 × Threshold
# ============================================================================

import numpy as np
import sys

# 验证参数
dtype = np.float16       # 数据类型，需与 gen_data.py 和 abs.asc 保持一致
threshold = 2 ** (-10)   # FP16 精度阈值 ≈ 0.000977
rtol = threshold         # 相对容差
atol = threshold         # 绝对容差

def verify_result(output_path, golden_path):
    output = np.fromfile(output_path, dtype=dtype)
    golden = np.fromfile(golden_path, dtype=dtype)

    if output.shape != golden.shape:
        print(f"Shape mismatch: output {output.shape} vs golden {golden.shape}")
        return False

    # 计算精度指标
    diff = np.abs(output.astype(np.float32) - golden.astype(np.float32))

    # MERE: Max Element-wise Relative Error (避免除零)
    non_zero_mask = golden != 0
    if np.any(non_zero_mask):
        relative_errors = diff[non_zero_mask] / np.abs(golden.astype(np.float32)[non_zero_mask])
        mere = np.max(relative_errors)
    else:
        mere = 0.0

    # MARE: Mean Absolute Relative Error
    if np.any(non_zero_mask):
        mare = np.mean(relative_errors)
    else:
        mare = 0.0

    max_diff = np.max(diff)
    mean_diff = np.mean(diff)

    print(f"Total elements: {len(golden)}")
    print(f"Max absolute diff: {max_diff:.6f}")
    print(f"Mean absolute diff: {mean_diff:.6f}")
    print(f"MERE (Max Relative Error): {mere:.6f} (threshold: {threshold:.6f})")
    print(f"MARE (Mean Relative Error): {mare:.6f} (threshold: {10*threshold:.6f})")

    if mere < threshold and mare < 10 * threshold:
        print(f"Verification PASSED!")
        return True
    else:
        print(f"Verification FAILED!")
        # 按元素对比，找出不匹配的元素
        mismatches = np.where(diff > atol + rtol * np.abs(golden.astype(np.float32)))[0]
        print(f"Mismatch count: {len(mismatches)} / {len(golden)}")
        if len(mismatches) > 0 and len(mismatches) <= 10:
            for idx in mismatches:
                print(f"  [{idx}] output={output[idx]:.6f}, golden={golden[idx]:.6f}, diff={diff[idx]:.6f}")
        return False

if __name__ == "__main__":
    if len(sys.argv) < 3:
        print("Usage: python verify_result.py <output.bin> <golden.bin>")
        sys.exit(1)

    success = verify_result(sys.argv[1], sys.argv[2])
    sys.exit(0 if success else 1)
