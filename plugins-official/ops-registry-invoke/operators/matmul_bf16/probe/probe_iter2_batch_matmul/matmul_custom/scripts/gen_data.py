#!/usr/bin/python3
# coding=utf-8
# ----------------------------------------------------------------------------------------------------------
# Copyright (c) 2026 Huawei Technologies Co., Ltd.
# BMM (Batch MatMul) BF16 数据生成脚本
# Shape: [B, M, K] x [B, K, N] -> [B, M, N]  (transB=true → DN 列主序)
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
    A.view(torch.uint16).numpy().tofile(os.path.join(input_dir, "input_a.bin"))
    B.view(torch.uint16).numpy().tofile(os.path.join(input_dir, "input_b.bin"))
    out.view(torch.uint16).numpy().tofile(os.path.join(output_dir, "cpu_output.bin"))


def gen_bmm_golden_data(m, k, n, batch=1, trans_a=False, trans_b=True):
    """
    生成 BMM 穿刺数据:
    - A: (batch, M, K) ND 行主序, dtype=bfloat16
    - B: 根据 transB 决定存储方式
      - transB=true (DNExt): 每个 batch 的 B 存储 (N, K) 列主序, 物理形状为 (N, K)
      - transB=false (NDExt): 每个 batch 的 B 存储 (K, N) 行主序
    - C: (batch, M, N) ND 行主序, dtype=bfloat16
    - golden: torch.bmm(A_logical, B_logical) → (batch, M, N)
    """
    # A: (batch, M, K) 行主序
    A_logical = torch.from_numpy(
        np.random.uniform(-1.0, 1.0, (batch, m, k)).astype(np.float32)
    ).to(torch.bfloat16)
    A_phys = A_logical  # transA=false → 物理形状与逻辑形状一致

    # B: 根据 transB 决定物理形状
    if trans_b:
        # transB=true: B 物理存储 (N, K) 列主序, 逻辑视图为 (K, N) (即 B.T 才是行主序)
        B_phys = torch.from_numpy(
            np.random.uniform(-1.0, 1.0, (batch, n, k)).astype(np.float32)
        ).to(torch.bfloat16)
        # 逻辑 B = B_phys.T → (batch, K, N)
        B_logical = B_phys.transpose(-2, -1).contiguous()
    else:
        # transB=false: B 物理存储 (K, N) 行主序
        B_phys = torch.from_numpy(
            np.random.uniform(-1.0, 1.0, (batch, k, n)).astype(np.float32)
        ).to(torch.bfloat16)
        B_logical = B_phys

    # golden: torch.bmm 使用逻辑形状 (batch, M, K) x (batch, K, N) -> (batch, M, N)
    # 使用 float32 做乘法再截断到 bf16，匹配 fp32 L0C 累加路径
    out = (A_logical.float() @ B_logical.float()).to(torch.bfloat16)

    current_dir = os.getcwd()
    write_artifacts(current_dir, A_phys.contiguous(), B_phys.contiguous(), out.contiguous())
    script_dir = os.path.dirname(os.path.abspath(__file__))
    if os.path.normcase(os.path.abspath(script_dir)) != os.path.normcase(os.path.abspath(current_dir)):
        write_artifacts(script_dir, A_phys.contiguous(), B_phys.contiguous(), out.contiguous())

    print(f"[gen_data] B={batch} M={m} K={k} N={n} transB={trans_b}")
    print(f"  A_phys shape: {A_phys.shape}")
    print(f"  B_phys shape: {B_phys.shape}")
    print(f"  golden shape: {out.shape}")
    print(f"  A size: {batch * m * k * 2} bytes")
    print(f"  B size: {batch * k * n * 2} bytes")
    print(f"  C size: {batch * m * n * 2} bytes")


if __name__ == "__main__":
    if len(sys.argv) < 4:
        print("Usage: python3 gen_data.py M K N [batch] [transA] [transB]")
        sys.exit(1)
    m = int(sys.argv[1])
    k = int(sys.argv[2])
    n = int(sys.argv[3])
    batch = int(sys.argv[4]) if len(sys.argv) >= 5 else 1
    trans_a = sys.argv[5].lower() == "true" if len(sys.argv) >= 6 else False
    trans_b = sys.argv[6].lower() == "true" if len(sys.argv) >= 7 else True
    gen_bmm_golden_data(m, k, n, batch=batch, trans_a=trans_a, trans_b=trans_b)