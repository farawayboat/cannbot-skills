# ST 测试工程开发技术指南

本文档提供 ST 测试工程开发的详细技术实现，包括测试代码开发、Mock 模式设计、精度比对实现等。

**使用说明**：文档中的代码模板包含占位符（如 `/* 从 device 获取输入 */`），需要根据实际算子接口和业务逻辑进行填充。

## 1. 目录结构规范

```
${op_name}/tests/st/
├── aclnn/
│   ├── CMakeLists.txt
│   └── test_aclnn_${op_name}.cpp
├── run.sh                  # 编译并执行测试（Mock/真实模式通过参数切换）
├── testcases/              # 测试用例配置目录
│   └── *.yaml              # 测试用例配置文件
└── aclnn_test.py           # 批量测试执行脚本（必需）
```

## 2. CMakeLists.txt 配置

### 基础配置

```cmake
# CMakeLists.txt
cmake_minimum_required(VERSION 3.10)
project(aclnn_${op_name}_test)

set(CMAKE_CXX_STANDARD 11)

option(USE_MOCK "Use mock aclnn for testing without real operator" OFF)

if(USE_MOCK)
    add_definitions(-DUSE_MOCK_ACLNN)
    message(STATUS "Building with MOCK aclnn + CPU golden - full test validation without NPU")
else()
    message(STATUS "Building with REAL aclnn - NPU output vs CPU golden comparison")
endif()

add_executable(test_aclnn_${op_name} test_aclnn_${op_name}.cpp)

if(NOT USE_MOCK)
    target_link_libraries(test_aclnn_${op_name} ascendcl)
endif()
```

### Mock/Real 模式切换说明

| 模式 | 编译选项 | 适用场景 |
|------|---------|---------|
| Mock | `-DUSE_MOCK=ON` | 算子代码未就绪时，验证测试框架流程 |
| Real | `-DUSE_MOCK=OFF` | 算子代码已就绪，执行真实 NPU 精度验证 |

## 3. C++ 测试代码开发

### 3.1 代码结构

```cpp
// test_aclnn_${op_name}.cpp
#include <vector>
#include <cmath>
#include <iostream>
#include <cstring>

// 1. CPU golden 计算函数
void compute_golden(const float* input, float* output, size_t size);

// 2. 精度比对函数
bool compare_results(const float* golden, const float* actual, 
                     size_t size, float diff_thd, float pct_thd);

// 3. Mock 实现（可选）
#ifdef USE_MOCK_ACLNN
aclnnStatus aclnn${OpName}GetWorkspaceSize(...);
aclnnStatus aclnn${OpName}(...);
#endif

// 4. 真实模式包装函数（可选）
#ifndef USE_MOCK_ACLNN
aclnnStatus aclnn${OpName}Wrapper(...);
#endif

// 5. 测试主函数
int main();
```

### 3.2 CPU Golden 计算函数

根据算子逻辑实现 CPU 参考计算：

```cpp
void compute_golden(const float* input, float* output, size_t size) {
    for (size_t i = 0; i < size; ++i) {
        // TODO: 根据算子计算逻辑实现
        // 示例：output[i] = input[i] * 2.0f;
    }
}
```

**注意事项**：
- 需根据算子的实际计算逻辑实现
- 支持不同的数据类型（float、half、bfloat16等）
- 处理边界条件和特殊值

### 3.3 精度比对函数

```cpp
bool compare_results(const float* golden, const float* actual, 
                     size_t size, float diff_thd = 0.001, float pct_thd = 0.001) {
    int diff_count = 0;
    float max_diff = 0.0f;
    
    for (size_t i = 0; i < size; ++i) {
        float diff = std::abs(golden[i] - actual[i]);
        max_diff = std::max(max_diff, diff);
        
        if (diff > diff_thd) {
            diff_count++;
        }
    }
    
    float pct = static_cast<float>(diff_count) / size;
    
    std::cout << "Max diff: " << max_diff << std::endl;
    std::cout << "Diff count: " << diff_count << "/" << size << std::endl;
    std::cout << "Diff percentage: " << pct * 100 << "%" << std::endl;
    
    return pct <= pct_thd;
}
```

**参数说明**：
- `diff_thd`: 单个元素允许的最大绝对误差阈值
- `pct_thd`: 允许超过阈值的元素比例

**精度标准**：
- 从测试设计文档（`{算子名称}_TEST_DESIGN.md`）的"精度验收标准"章节获取

### 3.4 Mock 模式实现

```cpp
#ifdef USE_MOCK_ACLNN

// Mock GetWorkspaceSize
aclnnStatus aclnn${OpName}GetWorkspaceSize(
    const aclTensor* self,
    uint64_t* workspaceSize,
    aclOpExecutor** executor) {
    *workspaceSize = 0;
    *executor = nullptr;
    return ACLNN_SUCCESS;
}

// Mock aclnn 调用
aclnnStatus aclnn${OpName}(
    void* workspace,
    uint64_t workspaceSize,
    aclOpExecutor* executor,
    const aclrtStream stream) {
    
    // 1. 在 CPU 上计算 golden
    float* input_host = /* 从 device 获取输入 */;
    float* golden_output = new float[size];
    compute_golden(input_host, golden_output, size);
    
    // 2. Mock NPU 输出（直接使用 golden）
    float* output_device = /* 从 device 获取输出 */;
    memcpy(output_device, golden_output, size * sizeof(float));
    
    // 3. 执行比对
    bool passed = compare_results(golden_output, output_device, size);
    std::cout << "[Mock] CPU Golden 比对结果: " 
              << (passed ? "PASS" : "FAIL") << std::endl;
    
    delete[] golden_output;
    return passed ? ACLNN_SUCCESS : ACLNN_ERROR;
}

#endif // USE_MOCK_ACLNN
```

### 3.5 真实模式包装函数

```cpp
#ifndef USE_MOCK_ACLNN

#include "aclnn_${op_name}.h"

aclnnStatus aclnn${OpName}Wrapper(
    const aclTensor* input,
    aclTensor* output,
    aclrtStream stream) {
    
    // 1. 调用真实 NPU 算子
    uint64_t workspaceSize = 0;
    aclOpExecutor* executor = nullptr;
    
    aclnnStatus status = aclnn${OpName}GetWorkspaceSize(
        input, output, &workspaceSize, &executor);
    if (status != ACLNN_SUCCESS) return status;
    
    void* workspace = nullptr;
    if (workspaceSize > 0) {
        aclrtMalloc(&workspace, workspaceSize, ACL_MEM_MALLOC_NORMAL_ONLY);
    }
    
    status = aclnn${OpName}(workspace, workspaceSize, executor, stream);
    if (status != ACLNN_SUCCESS) {
        if (workspace) aclrtFree(workspace);
        return status;
    }
    
    // 2. 在 CPU 上计算 golden
    float* input_host = new float[size];
    float* golden_output = new float[size];
    float* npu_output_host = new float[size];
    
    aclrtMemcpy(input_host, size * sizeof(float), 
                input_device, size * sizeof(float), 
                ACL_MEMCPY_DEVICE_TO_HOST);
    
    compute_golden(input_host, golden_output, size);
    
    // 3. 将 NPU 输出拷贝到 CPU
    aclrtMemcpy(npu_output_host, size * sizeof(float), 
                output_device, size * sizeof(float), 
                ACL_MEMCPY_DEVICE_TO_HOST);
    
    // 4. 执行精度比对
    bool passed = compare_results(golden_output, npu_output_host, size);
    std::cout << "[Real] NPU vs CPU Golden 比对结果: " 
              << (passed ? "PASS" : "FAIL") << std::endl;
    
    delete[] input_host;
    delete[] golden_output;
    delete[] npu_output_host;
    if (workspace) aclrtFree(workspace);
    
    return passed ? ACLNN_SUCCESS : ACLNN_ERROR;
}

#endif // USE_MOCK_ACLNN
```

### 3.6 CPU Golden 自测代码

验证 CPU golden 计算的正确性：

```cpp
void test_golden_correctness() {
    // 简单输入测试
    float input[] = {1.0f, 2.0f, 3.0f};
    float golden[3];
    
    compute_golden(input, golden, 3);
    
    // 手工验证 golden 结果是否正确
    std::cout << "Golden output: " 
              << golden[0] << ", " 
              << golden[1] << ", " 
              << golden[2] << std::endl;
    std::cout << "请手工验证上述结果是否正确" << std::endl;
    
    // TODO: 添加更多测试用例验证边界条件
}

int main() {
    // 先执行 CPU golden 自测
    test_golden_correctness();
    
    // 然后执行 Mock/Real 模式测试
    // ... 其他测试逻辑
    
    return 0;
}
```

## 4. 测试脚本开发

### 4.1 run.sh 脚本

```bash
#!/bin/bash

USE_MOCK=""
CASE_FILE=""

while [[ $# -gt 0 ]]; do
    case $1 in
        --mock)
            USE_MOCK="-DUSE_MOCK=ON"
            shift
            ;;
        --case)
            CASE_FILE="$2"
            shift 2
            ;;
        *)
            echo "Usage: $0 [--mock] [--case <case_file.yaml>]"
            exit 1
            ;;
    esac
done

# 编译
cd aclnn
mkdir -p build
cd build
cmake .. $USE_MOCK
make

# 执行测试
if [ -n "$CASE_FILE" ]; then
    # 单个测试用例
    ./test_aclnn_${op_name} "$CASE_FILE"
else
    # 批量测试
    python3 ../aclnn_test.py
fi
```

**使用方式**：
```bash
# Mock 模式批量测试（算子未就绪）
bash run.sh --mock

# Real 模式批量测试（算子已就绪）
bash run.sh

# 执行单个测试用例
bash run.sh --case testcases/case_001.yaml
bash run.sh --mock --case testcases/case_001.yaml
```

### 4.2 批量测试脚本

批量测试执行脚本，负责读取测试用例配置并执行测试：

```python
#!/usr/bin/env python3
# aclnn_test.py
import subprocess
import os
import yaml
import glob

def load_test_cases(testcases_dir):
    """加载所有测试用例配置"""
    test_cases = []
    for case_file in glob.glob(f"{testcases_dir}/*.yaml"):
        with open(case_file, 'r') as f:
            case = yaml.safe_load(f)
            case['file'] = case_file
            test_cases.append(case)
    return test_cases

def run_single_test(case_file, use_mock=False):
    """执行单个测试用例"""
    cmd = ["bash", "run.sh", "--case", case_file]
    if use_mock:
        cmd.insert(2, "--mock")
    
    result = subprocess.run(cmd, capture_output=True, text=True)
    return result.returncode == 0

def main():
    # 1. 加载所有测试用例
    testcases_dir = "testcases"
    test_cases = load_test_cases(testcases_dir)
    
    print(f"共加载 {len(test_cases)} 个测试用例")
    
    # 2. 执行所有测试用例
    passed = 0
    failed = 0
    
    for case in test_cases:
        print(f"\n执行测试用例: {case.get('name', case['file'])}")
        success = run_single_test(case['file'])
        
        if success:
            print(f"  结果: PASS")
            passed += 1
        else:
            print(f"  结果: FAIL")
            failed += 1
    
    # 3. 输出测试报告
    print(f"\n{'='*50}")
    print(f"测试报告")
    print(f"{'='*50}")
    print(f"总计: {len(test_cases)} 个用例")
    print(f"通过: {passed} 个")
    print(f"失败: {failed} 个")
    print(f"{'='*50}")
    
    return 0 if failed == 0 else 1

if __name__ == "__main__":
    exit(main())
```

**测试用例配置示例**（`testcases/case_001.yaml`）：
```yaml
name: "基础功能测试"
input:
  shape: [2, 3]
  dtype: "float32"
  data: [1.0, 2.0, 3.0, 4.0, 5.0, 6.0]
expected_output:
  shape: [2, 3]
  dtype: "float32"
```

## 5. 开发流程

### 5.1 开发步骤

1. **开发测试代码**
   - 实现 `compute_golden()` 函数
   - 实现 `compare_results()` 函数
   - 实现 Mock/Real 模式切换逻辑
   - 实现 CPU golden 自测代码

2. **开发测试脚本**
   - 开发 `run.sh` 脚本（支持单个/批量测试）
   - 开发 `aclnn_test.py` 批量测试脚本

3. **Mock 编译验证**
   ```bash
   cd ${op_name}/tests/st
   bash run.sh --mock
   ```

4. **验证测试框架**
   - 编译通过
   - CPU golden 自测通过
   - Mock 模式比对流程正确

### 5.2 开发内容

| 文件 | 说明 | 验证方式 |
|------|------|---------|
| `test_aclnn_${op_name}.cpp` | C++ 测试框架（含 CPU golden 计算和比对） | Mock 模式编译通过，CPU golden 比对通过 |
| `run.sh` | 编译并执行测试脚本（支持单个/批量测试） | 支持 Mock/Real 模式切换，支持指定测试用例 |
| `aclnn_test.py` | 批量测试执行脚本（必需） | 能够读取测试用例并批量执行 |
| `CMakeLists.txt` | 支持 mock/真实模式切换 | 包含 `USE_MOCK` 选项 |

### 5.3 完成标准

- [ ] `test_aclnn_${op_name}.cpp` 开发完成（含 CPU golden 计算和比对）
- [ ] `run.sh` 脚本开发完成（支持单个/批量测试）
- [ ] `aclnn_test.py` 批量测试脚本开发完成
- [ ] 测试框架代码开发完成
- [ ] Mock 模式编译通过
- [ ] CPU Golden 比对执行通过（验证测试框架完整流程）

### 5.4 开发完成输出

```
==========================================
测试代码开发完成（Mock 模式）
==========================================
✓ test_aclnn_${op_name}.cpp 开发完成（含 CPU golden 计算和比对）
✓ 测试框架代码开发完成
✓ Mock 编译通过
✓ CPU Golden 比对执行通过（测试框架流程验证）

✓ 测试框架完整性已验证（数据准备、CPU golden 计算、比对流程正确）

测试代码位置：${op_name}/tests/st/

下一步：等待算子代码就绪后，进入"场景三：测试执行"进行 NPU 精度验证
==========================================
```

## 6. 常见问题

### Q1: CPU golden 计算如何处理不同数据类型？

A: 根据 ACLNN 接口定义的数据类型，在 `compute_golden()` 中使用对应的类型，或实现模板函数：

```cpp
template<typename T>
void compute_golden(const T* input, T* output, size_t size);
```

### Q2: 如何处理动态 shape？

A: 在测试主函数中动态获取 shape 信息：

```cpp
auto shape = input->GetViewShape();
size_t size = 1;
for (auto dim : shape.GetDims()) {
    size *= dim;
}
```

### Q3: 精度阈值如何确定？

A: 从测试设计文档的"精度验收标准"章节获取，不同数据类型和算子可能有不同的阈值。

## 7. 参考资源

- ACLNN 接口调用文档：`ops-math/docs/zh/invocation/op_invocation.md`
- [Ascend C 编程指南](https://www.hiascend.com/document)
