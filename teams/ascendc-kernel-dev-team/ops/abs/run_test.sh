#!/bin/bash

# 测试脚本 - 测试 abs 算子

echo "=== Building abs kernel ==="
cd build
cmake .. -DCMAKE_BUILD_TYPE=Release
make
cd ..

echo "=== Generating test data ==="
python generate_test_data.py

echo "=== Running tests ==="

shapes=("1,128" "4,2048" "32,4096")

for i in "${!shapes[@]}"; do
    shape=${shapes[$i]}
    IFS=',' read -r rows cols <<< "$shape"
    data_len=$((rows * cols))
    
    echo "Testing shape [$rows, $cols] (data_len=$data_len)"
    
    # 计算合适的核数
    if [ $data_len -le 4096 ]; then
        num_blocks=1
    elif [ $data_len -le 32768 ]; then
        num_blocks=8
    else
        num_blocks=32
    fi
    
    single_core_len=$((data_len / num_blocks))
    
    # 准备输入输出目录
    input_dir="./test_data/test_${i}/input"
    output_dir="./test_data/test_${i}/output"
    mkdir -p "$input_dir" "$output_dir"
    
    # 移动生成的测试数据
    mv "./test_data/test_${i}/input_x.bin" "$input_dir/"
    
    # 运行 kernel
    cd build
    ./abs_demo "$num_blocks" "$single_core_len" "$input_dir" "$output_dir"
    cd ..
done

echo "=== Verifying results ==="
python verify.py
