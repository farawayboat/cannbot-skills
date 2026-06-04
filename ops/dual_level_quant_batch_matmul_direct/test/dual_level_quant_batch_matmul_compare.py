#!/usr/bin/env python3
"""
Compare: dump C++ inputs -> read in Python -> compute Python golden -> compare with NPU.

Strategy:
  1. Compile a small C++ program that dumps the same fp4x2 inputs (mt19937 seed=42)
     as main.asc generates, along with the C++ golden result.
  2. Read the dump in Python.
  3. Compute Python golden on the SAME inputs.
  4. Compare Python golden vs C++ golden (which equals NPU output).
"""

import numpy as np
import subprocess
import tempfile
import os
import sys
import re

# ── Problem shape (must match main.asc) ──
M = 256
N = 256
K = 512
LEVEL0_GROUP_SIZE = 512
LEVEL1_GROUP_SIZE = 32

FP4_E2M1_VALUES = np.array([0.0, 0.5, 1.0, 1.5, 2.0, 3.0, 4.0, 6.0], dtype=np.float32)


def ceil_div(a, b):
    return (a + b - 1) // b


# ── Step 1: Generate inputs using C++ mt19937 (same as main.asc) ──

DUMP_CPP = r'''
#include <cstdint>
#include <cstdio>
#include <random>
#include <vector>

constexpr uint64_t M = 256, N = 256, K = 512;
static const float kFp4E2M1Values[] = {0.0f, 0.5f, 1.0f, 1.5f, 2.0f, 3.0f, 4.0f, 6.0f};

void GenerateFp4x2Matrix(std::vector<uint8_t>& packed, uint64_t rows, uint64_t cols, std::mt19937& rng) {
    uint64_t colsAligned = (cols + 1) / 2 * 2;
    packed.resize(rows * colsAligned / 2, 0);
    std::uniform_int_distribution<int> dist(0, 7);
    for (uint64_t r = 0; r < rows; ++r) {
        for (uint64_t c = 0; c < cols; c += 2) {
            uint8_t hi = static_cast<uint8_t>(dist(rng));
            uint8_t lo = (c + 1 < cols) ? static_cast<uint8_t>(dist(rng)) : 0;
            packed[r * colsAligned / 2 + c / 2] = (hi << 4) | lo;
        }
    }
}

int main() {
    std::mt19937 rng(42);
    std::vector<uint8_t> x1Packed, x2Packed;
    GenerateFp4x2Matrix(x1Packed, M, K, rng);
    GenerateFp4x2Matrix(x2Packed, N, K, rng);

    // Dump as float values: x1[M*K], x2[N*K]
    uint64_t kAligned = (K + 1) / 2 * 2;
    printf("X1\n");
    for (uint64_t r = 0; r < M; ++r)
        for (uint64_t c = 0; c < K; ++c) {
            uint8_t byte = x1Packed[r * kAligned / 2 + c / 2];
            uint8_t nibble = (c % 2 == 0) ? (byte >> 4) : (byte & 0x0F);
            printf("%.1f\n", kFp4E2M1Values[nibble & 0x07]);
        }
    printf("X2\n");
    for (uint64_t r = 0; r < N; ++r)
        for (uint64_t c = 0; c < K; ++c) {
            uint8_t byte = x2Packed[r * kAligned / 2 + c / 2];
            uint8_t nibble = (c % 2 == 0) ? (byte >> 4) : (byte & 0x0F);
            printf("%.1f\n", kFp4E2M1Values[nibble & 0x07]);
        }
    return 0;
}
'''


def dump_inputs_via_cpp():
    """Compile and run C++ dump program, return x1[M,K] and x2[N,K] as numpy arrays."""
    test_dir = os.path.dirname(os.path.abspath(__file__))
    cpp_file = os.path.join(test_dir, '_dump_inputs.cpp')
    bin_file = os.path.join(test_dir, '_dump_inputs')

    with open(cpp_file, 'w') as f:
        f.write(DUMP_CPP)

    ret = subprocess.run(['g++', '-O2', '-std=c++17', '-o', bin_file, cpp_file],
                         capture_output=True, text=True)
    if ret.returncode != 0:
        print(f"Compile error: {ret.stderr}")
        sys.exit(1)

    ret = subprocess.run([bin_file], capture_output=True, text=True)
    output = ret.stdout.strip().split('\n')

    # Parse: "X1" header, then M*K floats, "X2" header, then N*K floats
    x1_vals = []
    x2_vals = []
    section = None
    for line in output:
        line = line.strip()
        if line == 'X1':
            section = 'x1'
            continue
        elif line == 'X2':
            section = 'x2'
            continue
        if section == 'x1':
            x1_vals.append(float(line))
        elif section == 'x2':
            x2_vals.append(float(line))

    x1 = np.array(x1_vals, dtype=np.float32).reshape(M, K)
    x2 = np.array(x2_vals, dtype=np.float32).reshape(N, K)

    # Cleanup
    os.remove(cpp_file)
    os.remove(bin_file)

    return x1, x2


# ── Step 2: Python golden (from dual_level_quant_batch_matmul.py) ──

def mx_mmad(x1, x1_level1_scale, x2, x2_level1_scale, level1_group_size):
    """Apply level1 scale and matmul."""
    x1_l1 = np.repeat(x1_level1_scale, level1_group_size, axis=-1)
    if x1.shape[1] != x1_l1.shape[1]:
        x1_l1 = x1_l1[:, :x1.shape[1]]
    x2_l1 = np.repeat(x2_level1_scale, level1_group_size, axis=-2)
    if x2.shape[0] != x2_l1.shape[0]:
        x2_l1 = x2_l1[:x2.shape[0], :]
    x1 = x1 * x1_l1
    x2 = x2 * x2_l1
    return np.matmul(x1.astype(np.float32), x2.astype(np.float32))


def compute_py_golden(x1, x2_nd, y_dtype):
    """
    Python golden from dual_level_quant_batch_matmul.py.
    x1: [M, K] ND
    x2_nd: [N, K] ND (will be transposed to [K, N] since trans_b=True)
    Identity scales: l0=1.0, l1=1.0
    """
    x2 = x2_nd.T.astype(np.float32)  # [K, N]
    x1 = x1.astype(np.float32)       # [M, K]
    m, k, n = x1.shape[0], x1.shape[1], x2.shape[1]

    x1_l0 = np.ones((m, ceil_div(k, LEVEL0_GROUP_SIZE)), dtype=np.float32)
    x2_l0 = np.ones((ceil_div(k, LEVEL0_GROUP_SIZE), n), dtype=np.float32)
    x1_l1 = np.ones((m, ceil_div(k, LEVEL1_GROUP_SIZE)), dtype=np.float32)
    x2_l1 = np.ones((ceil_div(k, LEVEL1_GROUP_SIZE), n), dtype=np.float32)

    out = np.zeros((m, n), dtype=np.float32)
    k_loop_num = ceil_div(k, LEVEL0_GROUP_SIZE)

    for i in range(k_loop_num):
        k_start = i * LEVEL0_GROUP_SIZE
        k_end = min((i + 1) * LEVEL0_GROUP_SIZE, k)
        x1_i = x1[:, k_start:k_end]
        x2_i = x2[k_start:k_end, :]
        x1_l0_i = x1_l0[:, i:i+1]
        x2_l0_i = x2_l0[i:i+1, :]
        lv1_s = k_start // LEVEL1_GROUP_SIZE
        lv1_e = ceil_div(k_end, LEVEL1_GROUP_SIZE)
        x1_l1_i = x1_l1[:, lv1_s:lv1_e]
        x2_l1_i = x2_l1[lv1_s:lv1_e, :]
        out += mx_mmad(x1_i, x1_l1_i, x2_i, x2_l1_i, LEVEL1_GROUP_SIZE) * x1_l0_i * x2_l0_i

    return out.astype(y_dtype)


def float_to_bf16(arr):
    """Convert float32 array to bfloat16 (truncate mantissa), return float32."""
    u32 = np.frombuffer(arr.astype(np.float32).tobytes(), dtype=np.uint32).copy()
    lsb = (u32 >> 16) & 1
    rounding = np.uint32(0x7FFF) + lsb
    bf16_u16 = ((u32 + rounding) >> 16).astype(np.uint16)
    back = np.zeros(len(bf16_u16), dtype=np.uint32)
    for i in range(len(bf16_u16)):
        back[i] = int(bf16_u16[i]) << 16
    return np.frombuffer(back.tobytes(), dtype=np.float32).reshape(arr.shape)


def main():
    print("=" * 60)
    print("  Python Golden (from py file) vs NPU (C++ golden)")
    print("  Using SAME inputs from C++ mt19937 seed=42")
    print(f"  Shape: M={M}, N={N}, K={K}")
    print("=" * 60)

    # Step 1: Get inputs from C++ (same RNG as main.asc)
    print("\n[1] Generating inputs via C++ mt19937(seed=42)...")
    x1, x2 = dump_inputs_via_cpp()
    print(f"  x1: {x1.shape}, sample[0,:8] = {x1[0, :8]}")
    print(f"  x2: {x2.shape}, sample[0,:8] = {x2[0, :8]}")

    # Step 2: Compute Python golden
    print("\n[2] Computing Python golden (bfloat16)...")
    y_py_bf16_f32 = compute_py_golden(x1, x2, np.float32)
    y_py_bf16 = float_to_bf16(y_py_bf16_f32)

    print("[3] Computing Python golden (float16)...")
    y_py_fp16 = compute_py_golden(x1, x2, np.float16).astype(np.float32)

    # Step 3: Compute C++ golden (same formula, for cross-check)
    print("\n[4] Computing C++ equivalent golden (y = x1 @ x2^T, no scale)...")
    y_cpp_golden = np.matmul(x1.astype(np.float32), x2.astype(np.float32).T)

    # Step 4: Cross-validate Python golden vs C++ golden
    print("\n[5] Cross-validation: Python golden vs C++ golden")
    print("    (With identity scales, these should match)")

    for dtype_name, py_golden in [("bfloat16", y_py_bf16), ("float16", y_py_fp16)]:
        # C++ golden also needs dtype rounding
        if dtype_name == "bfloat16":
            cpp_ref = float_to_bf16(y_cpp_golden)
        else:
            cpp_ref = y_cpp_golden.astype(np.float16).astype(np.float32)

        abs_err = np.abs(py_golden - cpp_ref)
        max_abs = np.max(abs_err)
        mean_abs = np.mean(abs_err)
        mismatches = int(np.sum(abs_err > 5e-2))

        print(f"\n  === {dtype_name} ===")
        print(f"  Total elements: {py_golden.size}")
        print(f"  Mismatches (atol=0.05): {mismatches}/{py_golden.size}")
        print(f"  Max abs error:  {max_abs:.6f}")
        print(f"  Mean abs error: {mean_abs:.6f}")

        # Sample
        print(f"\n  Sample (first 4x8):")
        print(f"  {'[i,j]':>8} {'PyGolden':>10} {'CppGolden':>10} {'|diff|':>10}")
        for r in range(4):
            for c in range(8):
                pv = float(py_golden[r, c])
                cv = float(cpp_ref[r, c])
                print(f"  [{r},{c}]    {pv:10.2f} {cv:10.2f} {abs(pv-cv):10.4f}")

    # Step 5: Parse NPU output if available
    npu_file = sys.argv[1] if len(sys.argv) > 1 else '/tmp/npu_output.txt'
    if os.path.exists(npu_file):
        print(f"\n[6] Parsing NPU output from {npu_file}...")
        for dtype_name in ['bfloat16', 'float16']:
            npu_vals = []
            in_section = False
            with open(npu_file) as f:
                for line in f:
                    line = line.strip()
                    if f'{dtype_name} NPU output' in line:
                        in_section = True
                        continue
                    elif 'total=' in line or f'{dtype_name} Golden' in line:
                        in_section = False
                        continue
                    if in_section and line.startswith('['):
                        nums = re.findall(r'[\d.]+', line)
                        npu_vals.extend([float(x) for x in nums[1:]])

            if not npu_vals:
                continue

            py_golden = y_py_bf16 if dtype_name == 'bfloat16' else y_py_fp16
            npu_flat = np.array(npu_vals)
            py_flat = py_golden.flatten()[:len(npu_flat)]

            abs_err = np.abs(npu_flat - py_flat)
            mismatches = int(np.sum(abs_err > 5e-2))

            print(f"\n  === {dtype_name}: Python Golden vs NPU Output ===")
            print(f"  Elements: {len(npu_flat)}")
            print(f"  Mismatches (atol=0.05): {mismatches}/{len(npu_flat)}")
            print(f"  Max abs error:  {np.max(abs_err):.4f}")
            print(f"  Mean abs error: {np.mean(abs_err):.4f}")

            print(f"\n  Sample (first 4x8):")
            print(f"  {'[i,j]':>8} {'NPU':>10} {'PyGolden':>10} {'|diff|':>10}")
            for r in range(min(4, 256)):
                for c in range(min(8, 256)):
                    idx = r * 8 + c
                    if idx < len(npu_flat) and idx < len(py_flat):
                        print(f"  [{r},{c}]    {npu_flat[idx]:10.2f} {py_flat[idx]:10.2f} "
                              f"{abs(npu_flat[idx]-py_flat[idx]):10.4f}")

    print("\n" + "=" * 60)


if __name__ == '__main__':
    main()
