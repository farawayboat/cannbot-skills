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
# 结果验证脚本 - probe_broadcast_1x64_8x64
# 精度标准: float16 atol=1e-3, rtol=1e-3 (来自 spec.yaml)
# ============================================================================

import numpy as np
import sys

# 验证参数: float16
dtype = np.float16
rtol = 1e-3   # 相对容差
atol = 1e-3   # 绝对容差


def verify_result(output_path, golden_path):
    output = np.fromfile(output_path, dtype=dtype)
    golden = np.fromfile(golden_path, dtype=dtype)

    if output.shape != golden.shape:
        print(f"Shape mismatch: output {output.shape} vs golden {golden.shape}")
        return False

    diff = np.abs(output.astype(np.float32) - golden.astype(np.float32))
    max_diff = np.max(diff)
    mean_diff = np.mean(diff)

    # 使用 allclose 进行比对
    if np.allclose(output.astype(np.float32), golden.astype(np.float32), rtol=rtol, atol=atol):
        print(f"Verification PASSED! Shape: {output.shape}")
        print(f"Max diff: {max_diff}, Mean diff: {mean_diff}")
        return True
    else:
        print(f"Verification FAILED!")
        print(f"Max diff: {max_diff}, Mean diff: {mean_diff}")
        mismatches = np.where(diff > atol + rtol * np.abs(golden.astype(np.float32)))[0]
        print(f"Mismatch count: {len(mismatches)} / {len(golden)}")
        if len(mismatches) > 0:
            # 将 flat 索引转换为 2D 索引
            flat_mismatches = mismatches[:10]
            rows = flat_mismatches // 64
            cols = flat_mismatches % 64
            for idx, (r, c) in enumerate(zip(rows, cols)):
                print(f"  mismatch[{idx}] at [{r},{c}]: output={output[r,c]}, golden={golden[r,c]}")
        return False


if __name__ == "__main__":
    if len(sys.argv) < 3:
        print("Usage: python verify_result.py <output.bin> <golden.bin>")
        sys.exit(1)

    success = verify_result(sys.argv[1], sys.argv[2])
    sys.exit(0 if success else 1)
