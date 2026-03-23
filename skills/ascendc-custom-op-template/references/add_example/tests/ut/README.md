# add_example 算子 UT 测试

## 概述

单元测试（UT）验证 Tiling 和 InferShape 逻辑，在 CPU 环境运行，无需 NPU。

## 快速开始

```bash
./run.sh                    # 一键运行
cd ../../ && ./build.sh -u  # 从根目录运行
```

## 目录结构

```
tests/ut/
├── CMakeLists.txt              # CMake 构建配置
├── run.sh                      # 测试脚本
├── cmake/BuildGoogleTest.cmake # 自动编译 GTest
├── common/                     # 测试辅助代码
└── op_host/                    # 测试用例
    ├── test_add_example_tiling.cpp
    └── test_add_example_infershape.cpp
```

## 运行方式

```bash
./run.sh [OPTIONS]

Options:
  -c, --clean      清理构建目录（默认: true）
  -v, --verbose    显示详细输出
  -h, --help       显示帮助信息

Examples:
  ./run.sh                    # 默认模式（清理 + 编译 + 运行）
  ./run.sh --clean false      # 增量编译
  ./run.sh --verbose          # 详细输出
```

## 添加新测试

```cpp
// Tiling 测试 - op_host/test_add_example_tiling.cpp
TEST_F(AddExampleTilingTest, TestNewCase) {
    auto context = ExecuteTilingCase({2, 3}, ge::DT_FLOAT);
    EXPECT_EQ(context.GetTilingKey(), expected_key);
}

// InferShape 测试 - op_host/test_add_example_infershape.cpp
TEST_F(AddExampleInferShapeTest, TestNewCase) {
    auto context = ExecuteInferShapeCase({2, 3}, ge::DT_FLOAT);
    EXPECT_EQ(context.GetOutputShape(0), expected_shape);
}
```

编译运行：`./run.sh`

## 常见问题

### 1. 编译失败：ABI 兼容性

**错误**：`undefined reference to ...`

**解决方案**：`./run.sh --clean`

### 2. 找不到 Google Test

**解决方案**：确保网络连接（首次需下载 Google Test 1.14.0）

### 3. 环境变量未设置

**解决方案**：`source /usr/local/Ascend/ascend-toolkit/set_env.sh`

## 技术要点

**BuildGoogleTest.cmake**：自动编译 Google Test，确保 ABI 兼容性，下载 Google Test 1.14.0

**Context Faker**：模拟 Ascend C 运行时上下文
- `TilingContextFaker`：Tiling 阶段
- `InferShapeContextFaker`：InferShape 阶段

**Case Executor**：封装测试执行逻辑
- `TilingCaseExecutor`：Tiling 测试执行器
- `InferShapeCaseExecutor`：InferShape 测试执行器

## 测试覆盖

✅ 基础 shape / 多维度 / 边界条件 / FP32&INT32 / TilingKey 分支
