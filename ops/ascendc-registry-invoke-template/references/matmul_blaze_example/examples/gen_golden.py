"""
Copyright (c) 2026 Huawei Technologies Co., Ltd.
quant_matmul_gelu_example 算子 golden 生成脚本

[MODIFY] 本脚本生成 CPU 侧 golden 参考实现。
开发新融合算子时，修改 golden 计算公式以匹配您的算子数学定义。
当前示例：out = gelu_tanh( (x1 @ x2^T) * scale * pertoken_scale + bias )
"""

import os
import sys
import numpy as np
import torch

def gelu_tanh(x):
    return 0.5 * x * (1.0 + torch.tanh(x * 0.7978845608 * (1.0 + 0.044715 * x * x)))

def main():
    if len(sys.argv) < 5:
        print(f"Usage: {sys.argv[0]} M K N output_dir")
        sys.exit(1)

    M = int(sys.argv[1])
    K = int(sys.argv[2])
    N = int(sys.argv[3])
    out_dir = sys.argv[4]
    os.makedirs(out_dir, exist_ok=True)

    # 生成随机输入
    x1_int8 = np.random.randint(-128, 127, size=(M, K), dtype=np.int8)
    x2_int8 = np.random.randint(-128, 127, size=(N, K), dtype=np.int8)
    scale_fp32 = np.random.randn(N).astype(np.float32) * 0.01
    pertoken_fp32 = np.random.randn(M).astype(np.float32) * 0.01
    bias_bf16 = np.random.randn(N).astype(np.float32)

    # [MODIFY] golden 计算公式 — 修改为您的算子数学定义
    # 当前：out = gelu_tanh( (x1 @ x2^T) * scale * pertoken_scale + bias )
    x1_float = x1_int8.astype(np.float32)
    x2_float = x2_int8.astype(np.float32)
    x1_t = torch.from_numpy(x1_float)
    x2_t = torch.from_numpy(x2_float)

    matmul_result = torch.mm(x1_t, x2_t.t())
    scale_t = torch.from_numpy(scale_fp32).unsqueeze(0)
    pertoken_t = torch.from_numpy(pertoken_fp32).unsqueeze(1)
    bias_t = torch.from_numpy(bias_bf16).unsqueeze(0)

    result = matmul_result * scale_t * pertoken_t + bias_t
    out_fp32 = gelu_tanh(result)

    # [MODIFY] 输出 dtype — 根据您的算子输出类型修改
    out_bf16 = out_fp32.numpy().astype(np.float32)
    bf16_out = np.zeros_like(out_bf16, dtype=np.uint16)
    # BF16 round: 取 FP32 高 16 bit
    fp32_view = out_bf16.view(np.uint32)
    bf16_out = (fp32_view >> 16).astype(np.uint16)

    # 保存为 .bin 文件
    def save_bin(arr, path):
        with open(path, 'wb') as f:
            f.write(arr.tobytes())

    save_bin(x1_int8, os.path.join(out_dir, 'x1.bin'))
    save_bin(x2_int8, os.path.join(out_dir, 'x2.bin'))
    save_bin(scale_fp32, os.path.join(out_dir, 'scale.bin'))
    save_bin(pertoken_fp32, os.path.join(out_dir, 'pertoken_scale.bin'))
    save_bin(bias_bf16.astype(np.float32), os.path.join(out_dir, 'bias_fp32.bin'))  # kernel 输入为 float
    # [MODIFY] golden 输出 — BF16 作为参考
    save_bin(out_fp32.numpy(), os.path.join(out_dir, 'golden_fp32.bin'))
    save_bin(bf16_out, os.path.join(out_dir, 'golden_bf16.bin'))

    # 保存 shape 信息
    with open(os.path.join(out_dir, 'shapes.txt'), 'w') as f:
        f.write(f"M={M} K={K} N={N}\n")
        f.write(f"x1: {x1_int8.shape} int8\n")
        f.write(f"x2: {x2_int8.shape} int8\n")
        f.write(f"scale: {scale_fp32.shape} float32\n")
        f.write(f"pertoken_scale: {pertoken_fp32.shape} float32\n")
        f.write(f"bias: {bias_bf16.shape} float32\n")
        f.write(f"golden: {(M, N)} bf16\n")

    print(f"Golden data saved to {out_dir}")
    print(f"  M={M} K={K} N={N}")

if __name__ == '__main__':
    main()