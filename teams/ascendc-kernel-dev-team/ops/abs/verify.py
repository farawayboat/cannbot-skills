import numpy as np
import struct
import os

def load_half_binary(filename, shape):
    with open(filename, 'rb') as f:
        data = np.frombuffer(f.read(), dtype=np.float16)
    return data.reshape(shape)

def verify_abs(input_file, output_file, shape):
    x = load_half_binary(input_file, shape)
    y = load_half_binary(output_file, shape)
    
    expected = np.abs(x.astype(np.float32)).astype(np.float16)
    
    diff = np.abs(y.astype(np.float32) - expected.astype(np.float32))
    max_diff = np.max(diff)
    mean_diff = np.mean(diff)
    
    print(f"Shape: {shape}")
    print(f"Max diff: {max_diff}")
    print(f"Mean diff: {mean_diff}")
    
    if max_diff < 0.001:
        print("✓ Test PASSED")
        return True
    else:
        print("✗ Test FAILED")
        print(f"Sample input: {x.flatten()[:5]}")
        print(f"Sample output: {y.flatten()[:5]}")
        print(f"Sample expected: {expected.flatten()[:5]}")
        return False

if __name__ == "__main__":
    test_cases = [
        ([1, 128], "./test_data/test_0/input/input_x.bin", "./test_data/test_0/output/output.bin"),
        ([4, 2048], "./test_data/test_1/input/input_x.bin", "./test_data/test_1/output/output.bin"),
        ([32, 4096], "./test_data/test_2/input/input_x.bin", "./test_data/test_2/output/output.bin"),
    ]
    
    all_passed = True
    for shape, input_file, output_file in test_cases:
        if os.path.exists(input_file) and os.path.exists(output_file):
            passed = verify_abs(input_file, output_file, shape)
            all_passed = all_passed and passed
        else:
            print(f"Skipping {shape} - files not found")
    
    if all_passed:
        print("\n✓ All tests PASSED")
    else:
        print("\n✗ Some tests FAILED")
