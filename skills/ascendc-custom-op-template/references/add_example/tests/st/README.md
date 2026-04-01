# add_example 算子 ST 测试

## 概述

系统测试（ST）验证算子正确性和精度。测试用例硬编码在 `test_aclnn_add_example.cpp`。

## 测试模式

- **Real 模式**（默认）：NPU 执行，与 CPU golden 比对
- **Mock 模式**：CPU golden 验证，不需要 NPU

## 快速开始

```bash
# Real 模式（默认，需要 NPU）
bash run.sh

# Mock 模式（无需 NPU）
bash run.sh --mock

# 从项目根目录
cd ../../ && ./build.sh -s
```

## 测试用例

| 测试 | 描述 | 覆盖场景 |
|------|------|---------|
| 1-3  | FP32 基础/混合/大shape | 核心 dtype, 负数, 零值 |
| 4    | FP32 多维 (2x3x4) | 3D shape |
| 5-7  | INT32 基础/混合/大shape | INT32 dtype |
| 8    | 单元素 (1元素) | 边界条件 |
| 9-10 | FP32 极值/零值 | 浮点极值, -0.0 |

**精度标准**：FLOAT rtol=1e-5/atol=1e-8, INT32 精确匹配

## 目录结构

```
tests/st/
├── CMakeLists.txt              # CMake 构建配置
├── run.sh                      # 测试脚本
├── test_aclnn_add_example.cpp  # 测试主程序
└── README.md                   # 本文件
```

## 运行方式

```bash
./run.sh [OPTIONS]

Options:
  --mock          Mock 模式（CPU golden，不需要 NPU）
  --real          Real 模式（NPU 执行，默认）
  --case <file>   执行指定测试用例
  --help          显示帮助

Examples:
  ./run.sh                    # Real 模式（默认）
  ./run.sh --mock             # Mock 模式
  ./run.sh --case test.yaml   # 单个用例
```

## 依赖项

- CMake >= 3.10
- g++ (支持 C++11)
- AscendCL/CANN（Real 模式）

## 常见问题

### 1. 编译失败：找不到 AscendCL

**解决方案**：设置 CANN 环境
```bash
source /usr/local/Ascend/ascend-toolkit/set_env.sh
```

### 2. 运行时错误：找不到算子库

**解决方案**：安装算子并设置库路径
```bash
cd ../../
bash build.sh --pkg --soc=ascend910b
./build/custom_opp_ubuntu_aarch64.run

export LD_LIBRARY_PATH=/home/developer/Ascend/cann-9.0.0/opp/vendors/add_example_custom/op_api/lib:$LD_LIBRARY_PATH
```

### 3. NPU 设备不可用

**解决方案**：使用 Mock 模式 `bash run.sh --mock`

## 开发指南

- **添加测试**：在 `test_aclnn_add_example.cpp` 的 `main` 函数添加新测试块
- **修改精度**：修改 `CompareResults` 函数的 `rtol` 和 `atol` 参数
