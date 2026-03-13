# ST 测试开发指南

本文档提供 ST（System Test）测试工程开发的完整指南，基于 `add_example` 样例说明开发流程和技术要点。

## 1. 目录结构

```
${op_name}/tests/st/
├── CMakeLists.txt              # CMake 构建配置
├── run.sh                      # 编译并执行测试脚本
├── test_aclnn_${op_name}.cpp   # 测试主程序
└── README.md                   # 说明文档（可选）
```

**说明**：测试用例硬编码在 C++ 文件中，无需外部配置文件。

## 2. 完整样例

参考 `add_example` 算子的 ST 测试实现，将 `add_example` 替换为你的算子名称：

- `references/add_example/tests/st/test_aclnn_add_example.cpp`
- `references/add_example/tests/st/CMakeLists.txt`
- `references/add_example/tests/st/run.sh`

### 替换要点

| 原值 | 替换为 |
|------|--------|
| `add_example` | `${op_name}` |
| `aclnnAddExample` | `aclnn${OpName}` |
| `x1`, `x2` | 根据算子输入参数名调整 |

### 必须修改的部分

1. **ComputeGolden()** - 根据算子计算逻辑实现 CPU golden
2. **TestGoldenCorrectness()** - 添加算子特定的 golden 自测用例
3. **GetTestCases()** - 根据测试设计文档定义测试用例
4. **RunTest()** - 根据算子 ACLNN 接口调整参数
5. **CMakeLists.txt 中的 find_path/find_library** - 修改算子名称

## 3. 核心组件说明

### 3.1 代码结构

```
test_aclnn_${op_name}.cpp
├── 宏定义 (LOG_PRINT)
├── 辅助函数 (GetShapeSize, ComputeStrides)
├── ComputeGolden()        # CPU golden 计算
├── CompareResults()       # 精度比对
├── TestGoldenCorrectness() # CPU golden 自测
├── Real 模式辅助函数      # CreateAclTensor
├── RunTest()              # 统一测试执行器
├── GetTestCases()         # 测试用例定义
└── main()                 # 主函数
```

### 3.2 CPU Golden 计算函数

根据算子逻辑实现 CPU 参考计算：

```cpp
template<typename T>
void ComputeGolden(const T* x1, const T* x2, T* output, size_t size) {
    for (size_t i = 0; i < size; ++i) {
        // TODO: 根据算子计算逻辑实现
        output[i] = x1[i] + x2[i];  // 示例：加法
    }
}
```

**注意事项**：
- 使用模板支持不同的数据类型（float、half、int32_t等）
- 处理边界条件和特殊值
- 在 `TestGoldenCorrectness()` 中验证正确性

### 3.3 精度比对函数

使用相对误差（rtol）和绝对误差（atol）：

```cpp
template<typename T>
bool CompareResults(const T* golden, const T* actual, size_t size, 
                    double rtol = 1e-5, double atol = 1e-8) {
    // tolerance = atol + rtol * |golden|
    // 如果 |golden - actual| > tolerance，则认为不匹配
}
```

**精度标准**：
- FLOAT：rtol=1e-5, atol=1e-8
- INT32：精确匹配（模板特化）

### 3.4 测试用例定义

```cpp
struct TestCase {
    const char* name;
    std::vector<int64_t> shape;
    std::function<std::pair<std::vector<float>, std::vector<float>>()> data_float;
    std::function<std::pair<std::vector<int32_t>, std::vector<int32_t>>()> data_int32;
    bool is_float;
};
```

## 4. Mock/Real 模式切换

| 模式 | 编译选项 | 适用场景 |
|------|---------|---------|
| Mock | `-DUSE_MOCK=ON` | 算子代码未就绪时，验证测试框架流程 |
| Real | `-DUSE_MOCK=OFF` | 算子代码已就绪，执行真实 NPU 精度验证 |

**使用方式**：
```bash
# Mock 模式（算子未就绪，无 NPU 环境）
bash run.sh --mock

# Real 模式（算子已就绪，需要 NPU）
bash run.sh
```

## 5. 开发流程

### 5.1 开发步骤

1. **开发测试代码**
   - 实现 `ComputeGolden()` 模板函数
   - 实现 `TestGoldenCorrectness()` 自测
   - 实现 `GetTestCases()` 测试用例
   - 实现 `RunTest()` 执行器（调整 ACLNN 接口参数）

2. **开发构建脚本**
   - 配置 `CMakeLists.txt`（修改算子名称）
   - 开发 `run.sh` 脚本

3. **Mock 编译验证**
   ```bash
   cd ${op_name}/tests/st
   bash run.sh --mock
   ```

4. **验证测试框架**
   - 编译通过
   - CPU golden 自测通过
   - Mock 模式比对流程正确

### 5.2 完成标准

- [ ] `test_aclnn_${op_name}.cpp` 开发完成
- [ ] `CMakeLists.txt` 开发完成（支持 Mock/Real 模式）
- [ ] `run.sh` 脚本开发完成
- [ ] Mock 模式编译通过
- [ ] CPU Golden 自测通过
- [ ] 测试用例覆盖各种场景（正负数、零值、边界条件等）

### 5.3 开发完成输出

```
========================================
测试代码开发完成（Mock 模式）
========================================
✓ test_aclnn_${op_name}.cpp 开发完成
✓ CMakeLists.txt 开发完成
✓ run.sh 脚本开发完成
✓ Mock 编译通过
✓ CPU Golden 自测通过

测试代码位置：${op_name}/tests/st/

下一步：等待算子代码就绪后，执行 Real 模式测试
========================================
```

## 6. 常见问题

### Q1: CPU golden 计算如何处理不同数据类型？

A: 使用模板函数，根据算子支持的数据类型实例化对应版本：

```cpp
ComputeGolden(float_data, float_output, size);  // T = float
ComputeGolden(int_data, int_output, size);      // T = int32_t
```

### Q2: 如何处理动态 shape？

A: 在测试用例中定义不同的 shape：

```cpp
std::vector<TestCase> GetTestCases() {
    return {
        {"基础 shape", {2, 3}, ...},
        {"多维 shape", {2, 3, 4}, ...},
        {"边界 shape", {1}, ...},
    };
}
```

### Q3: 精度阈值如何确定？

A: 从测试设计文档的"精度验收标准"章节获取，不同数据类型和算子可能有不同的阈值。

### Q4: 如何添加新的测试用例？

A: 在 `GetTestCases()` 函数中添加新的 TestCase：

```cpp
{"新测试用例名称", 
 {shape},  // shape
 []() { return std::make_pair(
     std::vector<float>{input1_data},
     std::vector<float>{input2_data}); },  // 数据生成函数
 nullptr,  // int32 数据（如果不测试 int32）
 true      // is_float
},
```

## 7. 参考资源

- **完整示例**：`references/add_example/tests/st/`
- **ACLNN 接口调用文档**：`ops-math/docs/zh/invocation/op_invocation.md`
- **Ascend C 编程指南**：https://www.hiascend.com/document
