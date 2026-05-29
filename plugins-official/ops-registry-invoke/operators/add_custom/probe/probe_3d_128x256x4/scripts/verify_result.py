# Copyright (c) 2026 Huawei Technologies Co., Ltd.
# ... license ...

# ============================================================================
# 结果验证脚本 - AddCustom 穿刺验证 (probe_3d_128x256x4)
# 精度标准: fp16 → atol=1e-3, rtol=1e-3 (来自 spec.yaml)
# ============================================================================

import numpy as np
import sys

# 验证参数
dtype = np.float16
rtol = 1e-3   # 相对容差 (spec.yaml: fp16 → rtol=1e-3)
atol = 1e-3   # 绝对容差 (spec.yaml: fp16 → atol=1e-3)

def verify_result(output_path, golden_path):
    output = np.fromfile(output_path, dtype=dtype)
    golden = np.fromfile(golden_path, dtype=dtype)

    if output.shape != golden.shape:
        print(f"Shape mismatch: output {output.shape} vs golden {golden.shape}")
        return False

    diff = np.abs(output.astype(np.float32) - golden.astype(np.float32))
    max_diff = np.max(diff)
    mean_diff = np.mean(diff)

    if np.allclose(output.astype(np.float32), golden.astype(np.float32), rtol=rtol, atol=atol):
        print(f"Verification PASSED! Shape: {output.shape}")
        print(f"  Max diff: {max_diff:.6f}")
        print(f"  Mean diff: {mean_diff:.8f}")
        print(f"  rtol={rtol}, atol={atol}")
        return True
    else:
        mismatches = np.where(diff > atol + rtol * np.abs(golden.astype(np.float32)))[0]
        print(f"Verification FAILED!")
        print(f"  Max diff: {max_diff:.6f}, Mean diff: {mean_diff:.8f}")
        print(f"  Mismatch count: {len(mismatches)} / {len(golden)}")
        print(f"  rtol={rtol}, atol={atol}")
        if len(mismatches) > 0:
            first_few = mismatches[:min(10, len(mismatches))]
            for idx in first_few:
                print(f"  [{idx}] output={output[idx]:.6f}, golden={golden[idx]:.6f}, diff={diff[idx]:.6f}")
        return False

if __name__ == "__main__":
    if len(sys.argv) < 3:
        print("Usage: python verify_result.py <output.bin> <golden.bin>")
        sys.exit(1)

    success = verify_result(sys.argv[1], sys.argv[2])
    sys.exit(0 if success else 1)
