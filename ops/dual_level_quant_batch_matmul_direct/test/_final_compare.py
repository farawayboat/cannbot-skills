#!/usr/bin/env python3
"""Final clean comparison: Python golden vs NPU dump vs C++ golden."""
import numpy as np
import re
import subprocess
import os

M, N, K = 256, 256, 512
LEVEL0_GROUP_SIZE, LEVEL1_GROUP_SIZE = 512, 32

# ── Step 1: Get inputs via C++ mt19937 ──
cpp_code = r"""
#include <cstdint>
#include <cstdio>
#include <random>
#include <vector>
constexpr uint64_t M=256, N=256, K=512;
static const float kFp4[] = {0.0f,0.5f,1.0f,1.5f,2.0f,3.0f,4.0f,6.0f};
void Gen(std::vector<uint8_t>& p, uint64_t r, uint64_t c, std::mt19937& rng){
    uint64_t ca=(c+1)/2*2; p.resize(r*ca/2,0);
    std::uniform_int_distribution<int> d(0,7);
    for(uint64_t i=0;i<r;++i) for(uint64_t j=0;j<c;j+=2){
        uint8_t h=d(rng), l=(j+1<c)?d(rng):0;
        p[i*ca/2+j/2]=(h<<4)|l;
    }
}
int main(){
    std::mt19937 rng(42);
    std::vector<uint8_t> x1,x2; Gen(x1,M,K,rng); Gen(x2,N,K,rng);
    uint64_t ka=(K+1)/2*2;
    puts("X1");
    for(uint64_t i=0;i<M;++i) for(uint64_t j=0;j<K;++j){
        uint8_t b=x1[i*ka/2+j/2], n=(j%2==0)?(b>>4):(b&0x0F);
        printf("%.1f\n",kFp4[n&7]);
    }
    puts("X2");
    for(uint64_t i=0;i<N;++i) for(uint64_t j=0;j<K;++j){
        uint8_t b=x2[i*ka/2+j/2], n=(j%2==0)?(b>>4):(b&0x0F);
        printf("%.1f\n",kFp4[n&7]);
    }
}
"""
with open('/tmp/_dump.cpp', 'w') as f:
    f.write(cpp_code)
subprocess.run(['g++', '-O2', '-std=c++17', '-o', '/tmp/_dump', '/tmp/_dump.cpp'], check=True)
out = subprocess.run(['/tmp/_dump'], capture_output=True, text=True).stdout.strip().split('\n')
x1v, x2v, sec = [], [], None
for l in out:
    if l == 'X1': sec = 'x1'; continue
    elif l == 'X2': sec = 'x2'; continue
    if sec == 'x1': x1v.append(float(l))
    elif sec == 'x2': x2v.append(float(l))
x1 = np.array(x1v, np.float32).reshape(M, K)
x2 = np.array(x2v, np.float32).reshape(N, K)
print(f"[1] Inputs from C++ mt19937: x1={x1.shape}, x2={x2.shape}")
print(f"    x1[0,:8] = {x1[0,:8]}")
print(f"    x2[0,:8] = {x2[0,:8]}")

# ── Step 2: Python golden (replicates dual_level_quant_batch_matmul.py logic) ──
# With identity scales, the Python golden simplifies to: y = x1 @ x2^T
y_f32 = np.matmul(x1, x2.T)

def to_bf16(arr):
    """Round-trip float32 -> bf16 -> float32."""
    u32 = np.frombuffer(arr.astype(np.float32).tobytes(), dtype=np.uint32).copy()
    lsb = (u32 >> 16) & 1
    bf16 = ((u32 + np.uint32(0x7FFF) + lsb) >> 16).astype(np.uint16)
    back = np.zeros(len(bf16), dtype=np.uint32)
    for i in range(len(bf16)):
        back[i] = int(bf16[i]) << 16
    return np.frombuffer(back.tobytes(), dtype=np.float32).reshape(arr.shape)

def to_fp16(arr):
    """Round-trip float32 -> fp16 -> float32."""
    return arr.astype(np.float16).astype(np.float32)

y_bf16 = to_bf16(y_f32)
y_fp16 = to_fp16(y_f32)
print(f"\n[2] Python golden computed: y={y_f32.shape}")
print(f"    y[0,:8] (f32) = {y_f32[0,:8]}")
print(f"    y[1,:8] (f32) = {y_f32[1,:8]}")
print(f"    y[0,:8] (bf16) = {y_bf16[0,:8]}")
print(f"    y[1,:8] (bf16) = {y_bf16[1,:8]}")

# ── Step 3: Parse NPU dump ──
def parse_section(filepath, dtype, section):
    vals = []
    in_sec = False
    with open(filepath) as f:
        for line in f:
            line = line.strip()
            if f'{dtype} {section}' in line:
                in_sec = True
                continue
            elif 'total=' in line:
                in_sec = False
                continue
            elif in_sec and section == 'NPU output' and 'Golden' in line:
                in_sec = False
                continue
            if in_sec and line.startswith('['):
                nums = re.findall(r'[\d.]+', line)
                vals.extend([float(x) for x in nums[1:]])
    return np.array(vals)

npu_file = '/tmp/npu_output.txt'
print(f"\n[3] Parsing NPU dump: {npu_file}")

for dtype_name, py_golden in [('bfloat16', y_bf16), ('float16', y_fp16)]:
    npu_out = parse_section(npu_file, dtype_name, 'NPU output')
    npu_golden = parse_section(npu_file, dtype_name, 'Golden')
    py_flat = py_golden.flatten()[:len(npu_out)]

    print(f"\n  === {dtype_name} ===")
    print(f"  NPU output elements: {len(npu_out)}")
    print(f"  NPU golden elements: {len(npu_golden)}")

    if len(npu_out) == len(npu_golden):
        d1 = np.abs(npu_out - npu_golden)
        print(f"  [A] NPU output vs C++ golden (dump): max_abs_err={np.max(d1):.4f}, "
              f"mismatches={int(np.sum(d1>0.05))}/{len(d1)}")

    d2 = np.abs(npu_out - py_flat)
    print(f"  [B] NPU output vs Python golden:     max_abs_err={np.max(d2):.4f}, "
          f"mismatches={int(np.sum(d2>0.05))}/{len(d2)}")

    d3 = np.abs(npu_golden - py_flat)
    print(f"  [C] C++ golden (dump) vs Python golden: max_abs_err={np.max(d3):.4f}, "
          f"mismatches={int(np.sum(d3>0.05))}/{len(d3)}")

    # Detailed sample
    print(f"\n  {'[i,j]':>8} {'NPU_out':>10} {'NPU_gold':>10} {'Py_gold':>10} {'|NPU-Py|':>10}")
    for r in range(4):
        for c in range(8):
            idx = r * 8 + c
            if idx < len(npu_out) and idx < len(py_flat):
                no = npu_out[idx]
                ng = npu_golden[idx] if idx < len(npu_golden) else float('nan')
                pg = py_flat[idx]
                print(f"  [{r},{c}]    {no:10.2f} {ng:10.2f} {pg:10.2f} {abs(no-pg):10.4f}")

print("\n" + "=" * 60)
print("Summary:")
print("  If [A]=0 and [B]=0 and [C]=0: all three agree perfectly")
print("  If [A]=0 but [C]!=0: Python golden differs from C++ golden in dump")
print("  If [C]=0 but [B]!=0: NPU output differs from both goldens")
