#!/usr/bin/env python3
"""
精度验证脚本 - Abs + AllGather 算子
验证 NPU 输出与 CPU 参考结果的精度一致性

精度标准：FP16 atol=1e-3, rtol=5e-4
"""

import argparse
import os
import struct
import numpy as np

FP16_ATOL = 1e-3
FP16_RTOL = 5e-4

def fp16_to_float(data):
    """将 FP16 二进制数据转换为 numpy float32 数组"""
    count = len(data) // 2
    result = np.zeros(count, dtype=np.float32)
    for i in range(count):
        h = struct.unpack('<H', data[i*2:i*2+2])[0]
        sign = (h >> 15) & 1
        exponent = (h >> 10) & 0x1F
        mantissa = h & 0x3FF
        if exponent == 0:
            if mantissa == 0:
                result[i] = 0.0
            else:
                result[i] = np.ldexp(mantissa / 1024.0, -14)
        elif exponent == 31:
            result[i] = np.inf if mantissa == 0 else np.nan
        else:
            result[i] = np.ldexp(1.0 + mantissa / 1024.0, exponent - 15)
        if sign:
            result[i] = -result[i]
    return result

def load_fp16_bin(filepath):
    """加载 FP16 二进制文件"""
    with open(filepath, 'rb') as f:
        data = f.read()
    return fp16_to_float(data)

def cpu_reference_abs_all_gather(inputs, rank_dim, per_rank_len):
    """
    CPU 参考实现：Abs + AllGather
    先对每个 rank 的数据做 Abs，再 AllGather 拼接
    """
    output = np.zeros(rank_dim * per_rank_len, dtype=np.float32)
    for r in range(rank_dim):
        abs_data = np.abs(inputs[r])
        output[r * per_rank_len : (r + 1) * per_rank_len] = abs_data
    return output

def verify_precision(data_dir):
    """验证精度"""
    rank_files = sorted([f for f in os.listdir(data_dir) if f.startswith('output_rank')])
    rank_dim = len(rank_files)

    if rank_dim == 0:
        print(f"ERROR: No output files found in {data_dir}")
        return False

    input_files = sorted([f for f in os.listdir(data_dir) if f.startswith('input_rank')])
    if len(input_files) != rank_dim:
        print(f"ERROR: Input files count mismatch: {len(input_files)} vs {rank_dim}")
        return False

    outputs = []
    inputs = []
    for i in range(rank_dim):
        out_file = os.path.join(data_dir, f'output_rank{i}.bin')
        in_file = os.path.join(data_dir, f'input_rank{i}.bin')
        outputs.append(load_fp16_bin(out_file))
        inputs.append(load_fp16_bin(in_file))

    per_rank_len = len(inputs[0])
    total_len = len(outputs[0])

    if total_len != rank_dim * per_rank_len:
        print(f"ERROR: Output length mismatch: {total_len} vs {rank_dim * per_rank_len}")
        return False

    reference = cpu_reference_abs_all_gather(inputs, rank_dim, per_rank_len)

    npu_output = outputs[0]

    max_diff = np.max(np.abs(npu_output - reference))
    mean_diff = np.mean(np.abs(npu_output - reference))

    close_count = np.sum(np.isclose(npu_output, reference, atol=FP16_ATOL, rtol=FP16_RTOL))
    match_ratio = close_count / total_len

    print(f"Rank count: {rank_dim}")
    print(f"Per-rank elements: {per_rank_len}")
    print(f"Total elements: {total_len}")
    print(f"Max diff: {max_diff:.6f}")
    print(f"Mean diff: {mean_diff:.6f}")
    print(f"Match ratio: {match_ratio:.4f} ({close_count}/{total_len})")

    if match_ratio >= 0.999:
        print("PASS: Precision verification successful")
        return True
    else:
        print("FAIL: Precision mismatch")
        mismatch_indices = np.where(~np.isclose(npu_output, reference, atol=FP16_ATOL, rtol=FP16_RTOL))[0]
        if len(mismatch_indices) > 0:
            print(f"First 10 mismatch indices: {mismatch_indices[:10]}")
            for idx in mismatch_indices[:5]:
                print(f"  idx={idx}: npu={npu_output[idx]:.6f}, ref={reference[idx]:.6f}")
        return False

def main():
    parser = argparse.ArgumentParser(description='Verify Abs+AllGather precision')
    parser.add_argument('--data_dir', required=True, help='Directory containing output_rank*.bin files')
    args = parser.parse_args()

    if not os.path.isdir(args.data_dir):
        print(f"ERROR: Directory not found: {args.data_dir}")
        return 1

    success = verify_precision(args.data_dir)
    return 0 if success else 1

if __name__ == '__main__':
    exit(main())
