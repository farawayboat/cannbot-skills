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
Compare NPU output with golden reference
Computes precision errors and provides detailed statistics
"""

import numpy as np
import argparse
import os


def get_dtype(dtype_str):
    """
    Convert dtype string to numpy dtype object
    Supports numpy dtypes and ml_dtypes (if available)
    
    Args:
        dtype_str: string representation of dtype (e.g., "float32", "float16", "bfloat16")
    
    Returns:
        numpy dtype object
    
    Raises:
        ValueError: if dtype is not supported or available
    """
    # Standard numpy dtypes
    numpy_dtypes = {
        'float16': np.float16,
        'float32': np.float32,
        'float64': np.float64,
        'int8': np.int8,
        'int16': np.int16,
        'int32': np.int32,
        'int64': np.int64,
        'uint8': np.uint8,
        'uint16': np.uint16,
        'uint32': np.uint32,
        'uint64': np.uint64,
    }
    
    # Check if it's a standard numpy dtype
    if dtype_str in numpy_dtypes:
        return numpy_dtypes[dtype_str]
    
    # Try ml_dtypes for special types like bfloat16
    try:
        import ml_dtypes
        ml_dtypes_map = {
            'bfloat16': ml_dtypes.bfloat16,
        }
        if dtype_str in ml_dtypes_map:
            return ml_dtypes_map[dtype_str]
    except ImportError:
        pass
    
    # If not found, raise error
    raise ValueError(f"Unsupported dtype: {dtype_str}. "
                     f"Supported numpy dtypes: {list(numpy_dtypes.keys())}. "
                     f"For bfloat16, install ml_dtypes package.")


def compare_results(shape, output_path, golden_path, dtype, dtype_str="float32", rtol=1.0/256):
    """
    Compare NPU output with golden reference
    
    Args:
        shape: tuple of (m, k, n) matrix dimensions
        output_path: path to output binary file from NPU
        golden_path: path to golden binary file
        dtype: numpy dtype object for reading binary files
        dtype_str: string representation of dtype for display
        rtol: relative tolerance for comparison
    
    Returns:
        0 if all comparisons pass, 1 if there are errors
    """
    # Check if files exist
    if not os.path.exists(golden_path):
        print(f"Error: Golden file not found: {golden_path}")
        return 1
    
    if not os.path.exists(output_path):
        print(f"Error: Output file not found: {output_path}")
        return 1
    
    # Load data
    try:
        golden = np.fromfile(golden_path, dtype=dtype)
        output = np.fromfile(output_path, dtype=dtype)
    except Exception as e:
        print(f"Error loading files: {e}")
        return 1
    
    expected_size = np.prod(shape)
    # Validate file sizes
    if golden.size != expected_size:
        print(f"Error: Golden file size mismatch. Expected {expected_size} elements, got {golden.size}")
        return 1
    
    if output.size != expected_size:
        print(f"Error: Output file size mismatch. Expected {expected_size} elements, got {output.size}")
        return 1
    
    # Reshape to matrix form
    golden = golden.reshape(shape)
    output = output.reshape(shape)
    
    # Convert to float32 for comparison to handle float16/bfloat16 properly
    golden_float = golden.astype(np.float32)
    output_float = output.astype(np.float32)
    
    # Compute absolute and relative errors
    abs_error = np.abs(output_float - golden_float)
    rel_error = np.abs(output_float - golden_float) / np.maximum(1.0, np.abs(golden_float))
    
    # Find errors
    error_mask = abs_error > rtol * np.maximum(1.0, np.abs(golden_float))
    error_count = np.sum(error_mask)
    total_count = expected_size
    error_rate = error_count / total_count * 100
    
    # Compute statistics
    max_abs_error = np.max(abs_error)
    max_rel_error = np.max(rel_error)
    mean_abs_error = np.mean(abs_error)
    mean_rel_error = np.mean(rel_error)
    
    # Print results
    print("=" * 60)
    print("Matmul Comparison Results")
    print("=" * 60)
    print(f"Matrix shape: {shape}")
    print(f"Total elements: {total_count}")
    print(f"Data type: {dtype_str}")
    print(f"Relative tolerance: {rtol:.6f}")
    print("-" * 60)
    print(f"Error count: {error_count}")
    print(f"Error rate: {error_rate:.4f}%")
    print(f"Max absolute error: {max_abs_error:.6f}")
    print(f"Max relative error: {max_rel_error:.6f}")
    print(f"Mean absolute error: {mean_abs_error:.6f}")
    print(f"Mean relative error: {mean_rel_error:.6f}")
    print("=" * 60)
    
    if error_count > 0:
        print("\nFirst 10 errors:")
        error_indices = np.where(error_mask)
        for i in range(min(10, error_count)):
            row, col = error_indices[0][i], error_indices[1][i]
            idx = row * shape[2] + col
            print(f"  Index {idx} (row={row}, col={col}): "
                  f"output={output_float[row, col]:.6f}, "
                  f"golden={golden_float[row, col]:.6f}, "
                  f"abs_err={abs_error[row, col]:.6f}, "
                  f"rel_err={rel_error[row, col]:.6f}")
        
        print(f"\n... and {error_count - 10} more errors" if error_count > 10 else "")
        print("\n❌ Comparison FAILED")
        return 1
    else:
        print("\n✅ Comparison PASSED")
        return 0


def main():
    parser = argparse.ArgumentParser(
        description="Compare NPU output with golden reference",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python compare.py 100,50,200 output.bin golden.bin
  python compare.py 100,50,200 output.bin golden.bin --dtype float16
  python compare.py 100,50,200 output.bin golden.bin --dtype bfloat16 --rtol 0.001
  
Supported dtypes:
  numpy: float16, float32, float64, int8, int16, int32, int64, uint8, uint16, uint32, uint64
  ml_dtypes: bfloat16 (requires ml_dtypes package)
        """
    )
    
    parser.add_argument("shape", type=str, 
                       help="comma-separated shape dimensions (e.g., 100,50,200)")
    parser.add_argument("output_bin", type=str, 
                       help="path to output binary file from NPU")
    parser.add_argument("input_bin", type=str, 
                       help="path to golden binary file")
    parser.add_argument("--dtype", type=str, default="float32",
                       help="data type for binary files (numpy.dtype or ml_dtypes, default: float32)")
    parser.add_argument("--rtol", type=float, default=1.0/256, 
                       help="relative tolerance for comparison (default: 1/256)")
    
    args = parser.parse_args()
    
    # Parse shape string
    try:
        shape = [int(x.strip()) for x in args.shape.split(',')]
        if any(dim <= 0 for dim in shape):
            parser.error("All shape dimensions must be positive integers")
    except ValueError as e:
        parser.error(f"Invalid shape format: {args.shape}. Must be comma-separated integers (e.g., 100,50,200)")
    
    if args.rtol <= 0:
        parser.error("Relative tolerance must be positive")
    
    # Get dtype object
    try:
        dtype = get_dtype(args.dtype)
    except ValueError as e:
        print(f"Error: {e}")
        return 1
    
    try:
        return compare_results(shape, args.output_bin, args.input_bin, dtype, args.dtype, args.rtol)
    except Exception as e:
        print(f"Error: {e}")
        return 1


if __name__ == "__main__":
    exit(main())
