#!/usr/bin/python3
# coding=utf-8
# ----------------------------------------------------------------------------------------------------------
# Copyright (c) 2026 Huawei Technologies Co., Ltd.
# matmul_bf16 测试数据生成 + golden 计算
# 仅支持 transA=false, transB=true：C[m,n] = Σ_k A[m,k]·B[n,k]
# golden: C = (A.float() @ B.T.float()).bfloat16()
# ----------------------------------------------------------------------------------------------------------

import os
import sys
import numpy as np
import torch


def write_artifacts(base_dir, A, B, out):
    input_dir = os.path.join(base_dir, "input")
    output_dir = os.path.join(base_dir, "output")
    os.makedirs(input_dir, exist_ok=True)
    os.makedirs(output_dir, exist_ok=True)
    # bf16 落盘为 uint16
    A.view(torch.uint16).numpy().tofile(os.path.join(input_dir, "input_a.bin"))
    B.view(torch.uint16).numpy().tofile(os.path.join(input_dir, "input_b.bin"))
    out.view(torch.uint16).numpy().tofile(os.path.join(output_dir, "cpu_output.bin"))


def gen_golden_data_simple(m, k, n, trans_a=False, trans_b=True):
    """
    matmul_bf16 仅支持 transA=false, transB=true。
    A: shape [M, K], 行主序（物理存储）
    B: shape [N, K], 列主序（物理存储，对应 DNExtLayoutPtn）
    Golden: C = A @ B^T = A @ B.T，结果 shape [M, N]
    """
    M, K, N = m, k, n
    # A 物理存储 [M, K]（transA=false → 行主序）
    A_phys = torch.from_numpy(np.random.uniform(-1.0, 1.0, (M, K)).astype(np.float32)).to(torch.bfloat16)

    # B 物理存储 [N, K]（transB=true → 列主序 DNExtLayoutPtn）
    # device 视图 B^T: [K, N]
    B_phys = torch.from_numpy(np.random.uniform(-1.0, 1.0, (N, K)).astype(np.float32)).to(torch.bfloat16)

    # Golden 计算：A.float() @ B.T.float() → bf16（匹配 fp32 L0C 累加语义）
    A_logical = A_phys          # transA=false → 直接用
    B_logical = B_phys.t().contiguous()  # transB=true → 转置后使用
    out = (A_logical.float() @ B_logical.float()).to(torch.bfloat16)

    current_dir = os.getcwd()
    write_artifacts(current_dir, A_phys, B_phys, out)
    script_dir = os.path.dirname(os.path.abspath(__file__))
    if os.path.normcase(os.path.abspath(script_dir)) != os.path.normcase(os.path.abspath(current_dir)):
        write_artifacts(script_dir, A_phys, B_phys, out)


if __name__ == "__main__":
    if len(sys.argv) not in (4, 6):
        print("Usage: python3 gen_data.py m k n [transA transB]")
        print("  matmul_bf16 仅支持 transA=false, transB=true")
        sys.exit(1)
    m, k, n = int(sys.argv[1]), int(sys.argv[2]), int(sys.argv[3])
    if len(sys.argv) == 6:
        trans_a = sys.argv[4].lower() == "true"
        trans_b = sys.argv[5].lower() == "true"
    else:
        trans_a = False
        trans_b = True
    # 强制校验：matmul_bf16 仅支持 transA=false, transB=true
    if trans_a:
        print("WARNING: matmul_bf16 only supports transA=false, ignoring transA=true")
        trans_a = False
    if not trans_b:
        print("WARNING: matmul_bf16 only supports transB=true, forcing transB=true")
        trans_b = True
    gen_golden_data_simple(m, k, n, trans_a=trans_a, trans_b=trans_b)