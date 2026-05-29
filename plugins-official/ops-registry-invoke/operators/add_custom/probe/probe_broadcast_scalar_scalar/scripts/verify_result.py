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
# 结果验证脚本 - probe_broadcast_scalar_scalar
# 精度标准: float32 atol=1e-4, rtol=1e-4 (来自 spec.yaml)
# 双标量场景: input1=[], input2=[], output=[]
# TilingKey: TK_BROADCAST (0x01)
# ============================================================================

import numpy as np
import sys

# 验证参数: float32 精度标准
dtype = np.float32
rtol = 1e-4   # 相对容差 (来自 spec.yaml numerical_tolerance)
atol = 1e-4   # 绝对容差 (来自 spec.yaml numerical_tolerance)

def verify_result(output_path, golden_path):
    output = np.fromfile(output_path, dtype=dtype)
    golden = np.fromfile(golden_path, dtype=dtype)

    if output.shape != golden.shape:
        print(f"Shape mismatch: output {output.shape} vs golden {golden.shape}")
        return False

    # 计算差异统计
    diff = np.abs(output.astype(np.float64) - golden.astype(np.float64))
    max_diff = np.max(diff)
    mean_diff = np.mean(diff)

    # 精度比对
    if np.allclose(output, golden, rtol=rtol, atol=atol):
        print(f"Verification PASSED! Shape: {output.shape}")
        print(f"output = {output[0]:.10f}")
        print(f"golden = {golden[0]:.10f}")
        print(f"Max diff: {max_diff:.10e}, Mean diff: {mean_diff:.10e}")
        print(f"rtol={rtol}, atol={atol}")
        return True
    else:
        mismatches = np.where(diff > atol + rtol * np.abs(golden.astype(np.float64)))[0]
        print(f"Verification FAILED!")
        print(f"output = {output[0]:.10f}")
        print(f"golden = {golden[0]:.10f}")
        print(f"Max diff: {max_diff:.10e}, Mean diff: {mean_diff:.10e}")
        print(f"Mismatch count: {len(mismatches)} / {len(golden)}")
        return False

if __name__ == "__main__":
    if len(sys.argv) < 3:
        print("Usage: python verify_result.py <output.bin> <golden.bin>")
        sys.exit(1)

    success = verify_result(sys.argv[1], sys.argv[2])
    sys.exit(0 if success else 1)
