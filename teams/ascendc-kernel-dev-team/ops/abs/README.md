# Abs 算子

## 功能描述
实现 float16 数据类型的绝对值计算，支持多种 shape 输入。

## 支持的 Shape
- [1, 128]
- [4, 2048]
- [32, 4096]

## 目录结构
```
abs/
├── abs.asc              # 算子主实现文件
├── CMakeMakeLists.txt   # 构建配置
├── generate_test_data.py  # 测试数据生成
├── verify.py            # 结果验证
├── run_test.sh          # 测试脚本
├── build/               # 编译输出目录
├── docs/                # 文档目录
└── test/                # 测试数据目录
```

## 编译方法
```bash
cd build
cmake .. -DCMAKE_BUILD_TYPE=Release
make
```

## 运行测试
```bash
cd ..
bash run_test.sh
```

## 核心实现
- 使用双缓冲流水线优化
- 支持多核并行计算
- 使用 AscendC::Abs API 进行绝对值计算
- 数据类型：half (float16)
