#!/usr/bin/env python3
"""Quick accuracy tests for softmax_v4 NPU operator."""

import torch
import time

try:
    import ascend_kernel
except ImportError:
    import os, glob
    script_dir = os.path.dirname(os.path.abspath(__file__))
    project_root = os.path.dirname(script_dir)
    lib_pattern = os.path.join(project_root, "python/ascend_kernel/ascend_kernel/lib/*.so")
    lib_files = glob.glob(lib_pattern)
    if lib_files:
        torch.ops.load_library(lib_files[0])
    else:
        raise ImportError("Could not find ascend_kernel library")


def test_softmax_v4():
    """Run accuracy tests for softmax_v4"""
    if not torch.npu.is_available():
        print("NPU not available, skipping test")
        return

    device = torch.device("npu:0")
    test_cases = [
        # (shape, dim, dtype)
        ((128,), -1, torch.float16),
        ((128,), -1, torch.bfloat16),
        ((128,), -1, torch.float32),
        ((1024,), -1, torch.float16),
        ((1024,), -1, torch.float32),
        ((32, 512), -1, torch.float16),
        ((32, 512), -1, torch.float32),
        ((64, 768), -1, torch.float16),
        ((64, 768), -1, torch.bfloat16),
        ((64, 768), -1, torch.float32),
        ((8, 16, 64), -1, torch.float16),
        ((8, 16, 64), -1, torch.float32),
        ((4, 8, 32, 16), -1, torch.float16),
        ((4, 8, 32, 16), -1, torch.float32),
        ((64, 128), 0, torch.float16),
        ((64, 128), 0, torch.float32),
        ((64, 128), 1, torch.float16),
        ((64, 128), 1, torch.float32),
        # 边界值
        ((128, 256), -1, torch.float16),
        ((128, 256), -1, torch.float32),
    ]
    
    passed = 0
    failed = 0
    
    for shape, dim, dtype in test_cases:
        try:
            x = torch.randn(shape, dtype=dtype, device=device)
            npu_result = torch.ops.npu.softmax_v4(x, dim)
            cpu_reference = torch.softmax(x.cpu(), dim)
            
            if dtype == torch.float32:
                rtol, atol = (1e-5, 1e-5)
            else:
                rtol, atol = (1e-3, 1e-3)
            
            if torch.allclose(npu_result.cpu(), cpu_reference, rtol=rtol, atol=atol):
                passed += 1
                print(f"PASS: shape={shape}, dim={dim}, dtype={dtype}")
            else:
                failed += 1
                max_diff = (npu_result.cpu() - cpu_reference).abs().max().item()
                print(f"FAIL: shape={shape}, dim={dim}, dtype={dtype}, max_diff={max_diff}")
        except Exception as e:
            failed += 1
            print(f"ERROR: shape={shape}, dim={dim}, dtype={dtype}, error={e}")
    
    print(f"\n{'='*50}")
    print(f"Total: {len(test_cases)}, Passed: {passed}, Failed: {failed}")
    print(f"{'='*50}")
    
    if failed > 0:
        raise AssertionError(f"{failed} test(s) failed")


if __name__ == "__main__":
    test_softmax_v4()
