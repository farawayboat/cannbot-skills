import numpy as np
import struct
import os

def save_half_binary(filename, data):
    half_data = data.astype(np.float16)
    with open(filename, 'wb') as f:
        f.write(half_data.tobytes())

def generate_test_data(shape, output_dir):
    os.makedirs(output_dir, exist_ok=True)
    
    x = np.random.randn(*shape).astype(np.float32)
    save_half_binary(os.path.join(output_dir, 'input_x.bin'), x)
    
    print(f"Generated test data for shape {shape}")
    print(f"Input x: {x.flatten()[:10]}...")
    print(f"Saved to {output_dir}")

if __name__ == "__main__":
    shapes = [
        [1, 128],
        [4, 2048],
        [32, 4096]
    ]
    
    for i, shape in enumerate(shapes):
        output_dir = f"./test_data/test_{i}"
        generate_test_data(shape, output_dir)
