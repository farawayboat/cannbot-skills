#!/usr/bin/env python3
"""验证 AllGather+Abs 算子精度"""

import numpy as np
import struct

def read_fp16_bin(filename):
    """读取FP16二进制文件"""
    with open(filename, 'rb') as f:
        data = f.read()
    # FP16 = 2 bytes
    num_elements = len(data) // 2
    # 读取为uint16
    uint16_data = struct.unpack(f'{num_elements}H', data)
    # 转换为numpy float16
    fp16_array = np.array(uint16_data, dtype=np.uint16).view(np.float16)
    return fp16_array

def all_gather_abs_reference(inputs):
    """CPU参考实现：AllGather + Abs"""
    # inputs: list of numpy arrays
    # 拼接所有rank的数据
    gathered = np.concatenate(inputs)
    # 取绝对值
    result = np.abs(gathered)
    return result

def main():
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument('--data_dir', default='.', help='Directory containing input/output bin files')
    args = parser.parse_args()

    rank_dim = 4
    data_dir = args.data_dir
    
    # 读取所有rank的输入
    inputs = []
    for rank in range(rank_dim):
        input_file = f'{data_dir}/input_rank{rank}.bin'
        data = read_fp16_bin(input_file)
        inputs.append(data)
        print(f"Rank {rank} input: shape={data.shape}, dtype={data.dtype}, range=[{data.min():.4f}, {data.max():.4f}]")
    
    # 读取所有rank的输出
    outputs = []
    for rank in range(rank_dim):
        output_file = f'{data_dir}/output_rank{rank}.bin'
        data = read_fp16_bin(output_file)
        outputs.append(data)
        print(f"Rank {rank} output: shape={data.shape}, dtype={data.dtype}, range=[{data.min():.4f}, {data.max():.4f}]")
    
    # 计算CPU参考结果
    print("\nComputing CPU reference...")
    reference = all_gather_abs_reference(inputs)
    print(f"Reference: shape={reference.shape}, dtype={reference.dtype}, range=[{reference.min():.4f}, {reference.max():.4f}]")
    
    # 比对每个rank的输出
    print("\n=== Precision Verification ===")
    all_passed = True
    for rank in range(rank_dim):
        # 每个rank的输出应该是所有rank数据的abs拼接
        # output_rank{i}[j*perRankLen:(j+1)*perRankLen] = abs(input_rank{j})
        npu_output = outputs[rank]
        
        # 计算最大误差
        max_error = np.max(np.abs(npu_output - reference))
        mean_error = np.mean(np.abs(npu_output - reference))
        
        # FP16精度标准：atol=1e-3, rtol=5e-4
        atol = 1e-3
        rtol = 5e-4
        passed = np.allclose(npu_output, reference, atol=atol, rtol=rtol)
        
        status = "✅ PASS" if passed else "❌ FAIL"
        print(f"Rank {rank}: {status}, max_error={max_error:.6f}, mean_error={mean_error:.6f}")
        
        if not passed:
            all_passed = False
            # 打印误差较大的位置
            errors = np.abs(npu_output - reference)
            top_errors = np.argsort(errors)[-5:][::-1]
            print(f"  Top 5 errors:")
            for idx in top_errors:
                print(f"    [{idx}]: npu={npu_output[idx]:.6f}, ref={reference[idx]:.6f}, err={errors[idx]:.6f}")
    
    if all_passed:
        print("\n✅ All ranks passed precision verification!")
        return 0
    else:
        print("\n❌ Some ranks failed precision verification!")
        return 1

if __name__ == '__main__':
    exit(main())
