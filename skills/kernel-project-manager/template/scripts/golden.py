#!/usr/bin/env python3
"""
Copyright (c) 2026 Huawei Technologies Co., Ltd.
This program is free software, you can redistribute it and/or modify it under the terms and conditions of
CANN Open Software License Agreement Version 2.0 (the "License").
Please refer to the License for details. You may not use this file except in compliance with the License.
THIS SOFTWARE IS PROVIDED ON AN "AS IS" BASIS, WITHOUT WARRANTIES OF ANY KIND, EITHER EXPRESS OR IMPLIED,
INCLUDING BUT NOT LIMITED TO NON-INFRINGEMENT, MERCHANTABILITY, OR FITNESS FOR A PARTICULAR PURPOSE.
See LICENSE in the root of the software repository for the full text of the License.
"""

"""
Golden data generation script for {{OPS_NAME}} operator
Generates input data and computes golden reference result
"""

import numpy as np
import argparse
import os


def generate_golden(m, k, n, seed=None, output_dir="."):
    """
    Generate input data and compute golden reference result
    
    Args:
        m: rows of matrix A
        k: columns of matrix A / rows of matrix B
        n: columns of matrix B
        seed: random seed for reproducibility (optional)
        output_dir: directory to save output files
    
    TODO: This function should be implemented based on the requirement document.
    Read the requirement document carefully to understand:
    - The operator's formula/mathematical definition
    - Input/output specifications
    - Any constraints or special cases
    """
    # Initialize random generator
    rng = np.random.default_rng(seed)
    
    # Generate random matrices with float32
    matrix_a = rng.uniform(-2.0, 2.0, size=(m, k)).astype(np.float32)
    matrix_b = rng.uniform(-2.0, 2.0, size=(k, n)).astype(np.float32)
    
    # TODO: Implement golden computation based on requirement document
    # Example for matmul: golden = np.matmul(matrix_a, matrix_b)
    # Example for add: golden = matrix_a + matrix_b
    # Replace this placeholder with actual implementation
    golden = np.zeros((m, n), dtype=np.float32)
    
    # Save to binary files
    os.makedirs(output_dir, exist_ok=True)
    
    input_a_path = os.path.join(output_dir, "input_0.bin")
    input_b_path = os.path.join(output_dir, "input_1.bin")
    golden_path = os.path.join(output_dir, "golden.bin")
    
    matrix_a.tofile(input_a_path)
    matrix_b.tofile(input_b_path)
    golden.tofile(golden_path)
    
    print(f"Generated data for {{OPS_NAME}} operator!")
    print(f"Matrix A shape: {m}x{k}, saved to {input_a_path}")
    print(f"Matrix B shape: {k}x{n}, saved to {input_b_path}")
    print(f"Golden shape: {m}x{n}, saved to {golden_path}")
    print(f"Random seed: {seed if seed is not None else 'None (random)'}")
    print(f"\nMatrix A statistics:")
    print(f"  min: {matrix_a.min():.6f}, max: {matrix_a.max():.6f}, mean: {matrix_a.mean():.6f}")
    print(f"Matrix B statistics:")
    print(f"  min: {matrix_b.min():.6f}, max: {matrix_b.max():.6f}, mean: {matrix_b.mean():.6f}")
    print(f"Golden statistics:")
    print(f"  min: {golden.min():.6f}, max: {golden.max():.6f}, mean: {golden.mean():.6f}")


def main():
    parser = argparse.ArgumentParser(
        description="Generate golden data for {{OPS_NAME}} operator",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python golden.py 100 50 200
  python golden.py 100 50 200 --seed 42
  python golden.py 100 50 200 --seed 42 --output-dir ./data
        """
    )
    
    parser.add_argument("m", type=int, help="rows of matrix A")
    parser.add_argument("k", type=int, help="columns of matrix A / rows of matrix B")
    parser.add_argument("n", type=int, help="columns of matrix B")
    parser.add_argument("--seed", type=int, default=None, help="random seed for reproducibility")
    parser.add_argument("--output-dir", type=str, default=".", help="output directory (default: current directory)")
    
    args = parser.parse_args()
    
    # Validate arguments
    if args.m <= 0 or args.k <= 0 or args.n <= 0:
        parser.error("Matrix dimensions must be positive integers")
    
    try:
        generate_golden(args.m, args.k, args.n, args.seed, args.output_dir)
    except Exception as e:
        print(f"Error: {e}")
        return 1
    
    return 0


if __name__ == "__main__":
    exit(main())
