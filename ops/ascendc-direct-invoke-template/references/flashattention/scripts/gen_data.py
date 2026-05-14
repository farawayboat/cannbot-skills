#!/usr/bin/env python3
"""
GQA 测试数据生成
用法:
    python3 gen_data.py [--B B --Sq Sq --Sk Sk --Nq Nq --Nkv Nkv --D D --dtype fp16|bf16 --causal]

生成:
    input/query.bin
    input/key.bin
    input/value.bin
    output/golden.bin  (PyTorch 参考实现)
"""
import argparse
import os
import numpy as np

try:
    import torch
except ImportError:
    torch = None


def numpy_gqa_reference(q, k, v, scale, causal=False):
    """
    纯 NumPy GQA 参考实现 (备用：torch 未安装时)
    q: [B, Sq, Nq, D] float32
    k: [B, Sk, Nkv, D] float32
    v: [B, Sk, Nkv, D] float32
    """
    B, Sq, Nq, D = q.shape
    _, Sk, Nkv, _ = k.shape
    G = Nq // Nkv
    out = np.zeros((B, Sq, Nq, D), dtype=np.float32)
    for b in range(B):
        for nq in range(Nq):
            nkv = nq // G
            Q = q[b, :, nq, :]              # [Sq, D]
            K = k[b, :, nkv, :]             # [Sk, D]
            V = v[b, :, nkv, :]             # [Sk, D]
            S = Q @ K.T * scale             # [Sq, Sk]
            if causal:
                offset = Sk - Sq
                for i in range(Sq):
                    max_visible = i + offset
                    for j in range(Sk):
                        if j > max_visible:
                            S[i, j] = -1e9
            S_max = S.max(axis=-1, keepdims=True)
            S_stable = S - S_max
            P = np.exp(S_stable)
            P_sum = P.sum(axis=-1, keepdims=True)
            P = P / P_sum
            out[b, :, nq, :] = P @ V
    return out


def torch_gqa_reference(q, k, v, scale, causal=False):
    """
    PyTorch 参考实现
    """
    B, Sq, Nq, D = q.shape
    _, Sk, Nkv, _ = k.shape
    G = Nq // Nkv

    q_t = torch.from_numpy(q).float()
    k_t = torch.from_numpy(k).float()
    v_t = torch.from_numpy(v).float()

    out = torch.zeros((B, Sq, Nq, D), dtype=torch.float32)
    for b in range(B):
        for nq in range(Nq):
            nkv = nq // G
            Q = q_t[b, :, nq, :]          # [Sq, D]
            K = k_t[b, :, nkv, :]         # [Sk, D]
            V = v_t[b, :, nkv, :]         # [Sk, D]
            S = Q @ K.T * scale
            if causal:
                offset = Sk - Sq
                mask = torch.full_like(S, float('-inf'))
                for i in range(Sq):
                    for j in range(Sk):
                        if j <= i + offset:
                            mask[i, j] = 0
                S = S + mask
            P = torch.softmax(S, dim=-1)
            out[b, :, nq, :] = P @ V
    return out.numpy()


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--B', type=int, default=1)
    p.add_argument('--Sq', type=int, default=64)
    p.add_argument('--Sk', type=int, default=64)
    p.add_argument('--Nq', type=int, default=1)
    p.add_argument('--Nkv', type=int, default=1)
    p.add_argument('--D', type=int, default=128)
    p.add_argument('--dtype', choices=['fp16', 'bf16'], default='fp16')
    p.add_argument('--causal', action='store_true')
    p.add_argument('--seed', type=int, default=42)
    args = p.parse_args()

    os.makedirs('input', exist_ok=True)
    os.makedirs('output', exist_ok=True)

    np.random.seed(args.seed)

    if args.dtype == 'fp16':
        np_dtype = np.float16
    else:
        if torch is None:
            raise RuntimeError("bf16 mode requires torch installed")
        np_dtype = None  # placeholder

    B, Sq, Sk, Nq, Nkv, D = args.B, args.Sq, args.Sk, args.Nq, args.Nkv, args.D
    assert Nq % Nkv == 0, f"Nq ({Nq}) must be divisible by Nkv ({Nkv})"

    # 生成 float32 源数据（适中范围，避免 softmax 溢出）
    q_f32 = (np.random.randn(B, Sq, Nq, D) * 0.5).astype(np.float32)
    k_f32 = (np.random.randn(B, Sk, Nkv, D) * 0.5).astype(np.float32)
    v_f32 = (np.random.randn(B, Sk, Nkv, D) * 0.5).astype(np.float32)

    scale = 1.0 / np.sqrt(D)

    # Golden
    if torch is not None:
        golden_f32 = torch_gqa_reference(q_f32, k_f32, v_f32, scale, args.causal)
    else:
        golden_f32 = numpy_gqa_reference(q_f32, k_f32, v_f32, scale, args.causal)

    if args.dtype == 'fp16':
        q_out = q_f32.astype(np.float16)
        k_out = k_f32.astype(np.float16)
        v_out = v_f32.astype(np.float16)
        golden_out = golden_f32.astype(np.float16)
    else:  # bf16
        def to_bf16_bytes(arr):
            # Round 5 P0-D: fix 8x 膨胀 bug
            # 旧写法 `torch.bfloat16 tensor.view(torch.uint16).numpy().astype(np.uint16)`
            # 在部分 torch 后端返回 float32 数组再 astype 导致字节数膨胀。
            # 直接从 float32 的 32 位位模式截取高 16 位（IEEE754 → bf16 的正确做法）。
            f32 = arr.astype(np.float32).ravel()
            u32 = f32.view(np.uint32)
            u16 = (u32 >> 16).astype(np.uint16)
            return u16.reshape(arr.shape)

        q_out = to_bf16_bytes(q_f32)
        k_out = to_bf16_bytes(k_f32)
        v_out = to_bf16_bytes(v_f32)
        golden_out = to_bf16_bytes(golden_f32)

    # BSND layout 直接按 memory 顺序写入
    q_out.tofile('input/query.bin')
    k_out.tofile('input/key.bin')
    v_out.tofile('input/value.bin')
    golden_out.tofile('output/golden.bin')

    # 同时保存 f32 golden 方便调试
    golden_f32.tofile('output/golden_f32.bin')

    print(f"Generated test data:")
    print(f"  shape: B={B} Sq={Sq} Sk={Sk} Nq={Nq} Nkv={Nkv} D={D} G={Nq//Nkv}")
    print(f"  dtype: {args.dtype}, causal: {args.causal}")
    print(f"  scale: {scale}")
    print(f"  input/query.bin: {q_out.shape}")
    print(f"  input/key.bin:   {k_out.shape}")
    print(f"  input/value.bin: {v_out.shape}")
    print(f"  output/golden.bin: {golden_out.shape}")


if __name__ == '__main__':
    main()
