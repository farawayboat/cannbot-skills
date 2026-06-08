#!/usr/bin/python3
# coding=utf-8
# ============================================================================
# Copyright (c) 2026 Huawei Technologies Co., Ltd.
# quant_matmul_gelu golden 生成脚本（torch BLAS matmul 加速）
#
# 生成随机输入并用 torch 计算 golden，落盘为 bin 供 aclnn C++ 测试读取比对：
#   out = gelu_tanh( (x1 @ x2^T) * scale[n] * pertoken_scale[m] + bias[n] )
#
# 产物（<data_dir> 默认 ./data）：
#   <data_dir>/input/x1.bin              int8     (M, K)
#   <data_dir>/input/x2.bin              int8     (N, K)
#   <data_dir>/input/scale.bin           float32  (N,)
#   <data_dir>/input/pertoken_scale.bin  float32  (M,)
#   <data_dir>/input/bias.bin            uint16   (N,)    # bfloat16 按位存储
#   <data_dir>/output/golden.bin         uint16   (M, N)  # bfloat16 按位存储
#
# 每次运行会先清除 output/ 下上次生成的 golden bin。
#
# 用法: python3 gen_golden.py M K N [data_dir]
# ============================================================================
import os
import sys
import glob
import numpy as np
import torch


def gelu_tanh(x: torch.Tensor) -> torch.Tensor:
    # 0.5*x*(1+tanh(sqrt(2/pi)*(x + 0.044715*x^3)))，与 kernel 的 sigmoid 等价形式一致
    k0 = 0.7978845608028654  # sqrt(2/pi)
    k1 = 0.044715
    return 0.5 * x * (1.0 + torch.tanh(k0 * (x + k1 * x * x * x)))


def gen(m: int, k: int, n: int, data_dir: str):
    input_dir = os.path.join(data_dir, "input")
    output_dir = os.path.join(data_dir, "output")
    os.makedirs(input_dir, exist_ok=True)
    os.makedirs(output_dir, exist_ok=True)

    # 清除上次生成的 golden bin
    for f in glob.glob(os.path.join(output_dir, "*.bin")):
        os.remove(f)

    rng = np.random.default_rng(12345)

    # 随机输入（int8 取值 [-3,3]，scale/pertoken U(-1,1)，bias U(-1,1) 经 bf16 round）
    x1 = rng.integers(-3, 4, size=(m, k), dtype=np.int8)
    x2 = rng.integers(-3, 4, size=(n, k), dtype=np.int8)
    scale = rng.uniform(-1.0, 1.0, size=(n,)).astype(np.float32)
    pertoken = rng.uniform(-1.0, 1.0, size=(m,)).astype(np.float32)
    # bias 为 bf16：先生成 float 再 round 到 bf16（kernel 侧 cast 回 float 是无损的，
    # golden 使用 bf16 round 后的值以与设备一致）
    bias_bf16 = torch.from_numpy(rng.uniform(-1.0, 1.0, size=(n,)).astype(np.float32)).to(torch.bfloat16)

    # matmul：int8×int8 的 int32 累加。|acc| <= K*9，远小于 2^24，float32 完全精确，
    # 直接用 BLAS sgemm 加速（比逐元素三重循环快几个数量级）。
    a = torch.from_numpy(x1.astype(np.float32))      # (M, K)
    b = torch.from_numpy(x2.astype(np.float32))      # (N, K)
    acc = a @ b.t()                                  # (M, N) = x1 @ x2^T

    s = torch.from_numpy(scale)                       # (N,)
    pt = torch.from_numpy(pertoken)                   # (M,)
    bias = bias_bf16.float()                          # (N,) bf16->float（无损）
    y = acc * s.unsqueeze(0) * pt.unsqueeze(1) + bias.unsqueeze(0)  # +bias 按 N 广播

    out = gelu_tanh(y).to(torch.bfloat16)             # bf16 round-to-nearest-even

    # 落盘：输入 -> input/，golden -> output/
    x1.tofile(os.path.join(input_dir, "x1.bin"))
    x2.tofile(os.path.join(input_dir, "x2.bin"))
    scale.tofile(os.path.join(input_dir, "scale.bin"))
    pertoken.tofile(os.path.join(input_dir, "pertoken_scale.bin"))
    bias_bf16.view(torch.uint16).numpy().tofile(os.path.join(input_dir, "bias.bin"))
    out.view(torch.uint16).numpy().tofile(os.path.join(output_dir, "golden.bin"))

    print(f"[gen_golden] M={m} K={k} N={n} -> input/={input_dir}  output/={output_dir}")


if __name__ == "__main__":
    if len(sys.argv) < 4:
        print("Usage: python3 gen_golden.py M K N [data_dir]")
        sys.exit(1)
    M, K, N = int(sys.argv[1]), int(sys.argv[2]), int(sys.argv[3])
    DATA_DIR = sys.argv[4] if len(sys.argv) >= 5 else "./data"
    gen(M, K, N, DATA_DIR)
