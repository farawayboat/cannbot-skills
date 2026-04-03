#!/usr/bin/env python3
"""验证 sample_permute NPU 输出 vs golden"""

import numpy as np
import sys

def verify_result(output_path, golden_path):
    output = np.fromfile(output_path, dtype=np.uint8)
    golden = np.fromfile(golden_path, dtype=np.uint8)

    if output.shape != golden.shape:
        print(f"Shape mismatch: output {output.shape} vs golden {golden.shape}")
        return False

    # uint8 比对: 绝对误差 <= 1 (round-to-nearest 实现差异)
    diff = np.abs(output.astype(np.int16) - golden.astype(np.int16))
    max_diff = np.max(diff)
    mismatch = np.sum(diff > 1)

    if mismatch == 0:
        print(f"Verification PASSED! Shape: {output.shape}, Max diff: {max_diff}")
        return True
    else:
        print(f"Verification FAILED!")
        print(f"  Max diff: {max_diff}, Mismatch (diff>1): {mismatch}/{len(golden)}")
        # 打印前 10 个不匹配位置
        bad_idx = np.where(diff > 1)[0][:10]
        for idx in bad_idx:
            print(f"  [{idx}] output={output[idx]} golden={golden[idx]} diff={diff[idx]}")
        return False

if __name__ == "__main__":
    if len(sys.argv) < 3:
        print("Usage: python verify_result.py <output.bin> <golden.bin>")
        sys.exit(1)

    success = verify_result(sys.argv[1], sys.argv[2])
    sys.exit(0 if success else 1)
