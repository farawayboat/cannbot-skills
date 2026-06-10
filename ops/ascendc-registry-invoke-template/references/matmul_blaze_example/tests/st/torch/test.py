"""
Copyright (c) 2026 Huawei Technologies Co., Ltd.
quant_matmul_gelu_example PyTorch ST 测试

通过 torch.ops.npu.quant_matmul_gelu_example 调用 ACLNN 算子，
与 CPU golden 比对验证精度。
"""

import sys
import argparse
import torch
import torch_npu
import numpy as np
from golden import compute_golden_quant_matmul_gelu
from compare import compare_bf16

TEST_CASES = [
    {"name": "basic_m16_k16_n16",     "M": 16,  "K": 16,  "N": 16},
    {"name": "basic_m64_k64_n64",     "M": 64,  "K": 64,  "N": 64},
    {"name": "basic_m256_k256_n256",  "M": 256, "K": 256, "N": 256},
    {"name": "mixed_m128_k64_n32",    "M": 128, "K": 64,  "N": 32},
    {"name": "large_m512_k512_n512",  "M": 512, "K": 512, "N": 512},
    {"name": "rect_m32_k128_n64",     "M": 32,  "K": 128, "N": 64},
]

def run_test(tc, lib_path=None):
    M, K, N = tc["M"], tc["K"], tc["N"]
    print(f"\n[TEST] {tc['name']} — M={M}, K={K}, N={N}")

    torch.manual_seed(42)
    np.random.seed(42)

    x1 = torch.randint(-5, 6, (M, K), dtype=torch.int8).npu()
    x2 = torch.randint(-5, 6, (N, K), dtype=torch.int8).npu()
    scale = (torch.randn(N).float() * 0.01).npu()
    pertoken = (torch.randn(M).float() * 0.01).npu()
    bias = torch.randn(N).bfloat16().npu()
    out = torch.empty(M, N, dtype=torch.bfloat16).npu()

    result = torch.ops.npu.quant_matmul_gelu_example(x1, x2, scale, pertoken, bias, out)

    golden_fp32 = compute_golden_quant_matmul_gelu(
        x1.cpu(), x2.cpu(), scale.cpu(), pertoken.cpu(), bias.cpu().float())

    cmp = compare_bf16(golden_fp32, result.cpu())
    status = "PASS" if cmp["passed"] else "FAIL"
    print(f"  [{status}] MERE={cmp['mere']:.2e}, MARE={cmp['mare']:.2e}")
    return cmp["passed"]

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--lib", type=str, required=True, help="Path to libtorch_adapter.so")
    args = parser.parse_args()

    torch.npu.set_device(0)

    total_pass = 0
    total_fail = 0
    for tc in TEST_CASES:
        if run_test(tc, args.lib):
            total_pass += 1
        else:
            total_fail += 1

    print(f"\n结果: PASS={total_pass}, FAIL={total_fail}")
    return 0 if total_fail == 0 else 1

if __name__ == "__main__":
    sys.exit(main())