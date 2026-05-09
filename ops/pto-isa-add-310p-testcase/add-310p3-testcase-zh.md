# 新增310P3算子测试用例

## 概述

本skill指导为310P3架构新增算子测试用例的完整流程。310P3测试框架与a2a3/a5类似，但具有架构特定的编译选项和依赖项。

## 310P3与a2a3/a5的关键差异

### 编译选项差异
- **310P3**: 使用 `--cce-aicore-arch=dav-m200` 和 `-DREGISTER_BASE` 标志
- **a2a3**: 使用 `--cce-aicore-arch=dav-c220-vec` 或 `dav-c220-cube`
- **a5**: 使用 `--cce-aicore-arch=dav-c220-mix` 混合模式

### 头文件依赖差异
- **310P3**: 必须包含 `#include "kernel_operator.h"` 以支持AscendC
- **a2a3/a5**: 仅需标准PTO头文件

### 运行时库差异
- **310P3 sim模式**: 链接 `runtime_camodel`
- **310P3 npu模式**: 链接 `ai_runtime` 和 `runtime`
- **a2a3/a5**: 标准运行时库

## 详细步骤

### 步骤1: 创建测试用例目录结构

在 `tests/npu/310p3/src/st/testcase/<operator_name>/` 下创建目录：

```
tests/npu/310p3/src/st/testcase/<operator_name>/
├── CMakeLists.txt        # 构建配置
├── gen_data.py          # 黄金数据生成脚本
├── main.cpp             # Google Test测试框架
└── <operator>_kernel.cpp # 算子kernel实现
```

### 步骤2: 创建CMakeLists.txt

根据算子类型选择相应函数：

```cmake
# Vector算子(最常见)
pto_vec_st(<operator_name>)

# Cube/矩阵算子(如tmatmul)
pto_cube_st(<operator_name>)

# 混合算子
pto_mix_st(<operator_name>)
```

**示例(tadd):**
```cmake
# --------------------------------------------------------------------------------
# Copyright (c) 2025 Huawei Technologies Co., Ltd.
# This program is free software, you can redistribute it and/or modify it under the terms and conditions of
# CANN Open Software License Agreement Version 2.0 (the "License").
# Please refer to the License for details. You may not use this file except in compliance with the License.
# THIS SOFTWARE IS PROVIDED ON AN "AS IS" BASIS, WITHOUT WARRANTIES OF ANY KIND, EITHER EXPRESS OR IMPLIED,
# INCLUDING BUT NOT LIMITED TO NON-INFRINGEMENT, MERCHANTABILITY, OR FITNESS FOR A PARTICULAR PURPOSE.
# See LICENSE in the root of the software repository for the full text of the License.
# --------------------------------------------------------------------------------

pto_vec_st(tadd)
```

**注意**: 参考 `tests/npu/a2a3/src/st/testcase/<operator_name>/CMakeLists.txt` 中现有算子的配置。

### 步骤3: 创建gen_data.py

创建Python脚本生成黄金测试数据，脚本应包含：

1. 定义参数类配置测试用例参数
2. 使用NumPy实现黄金数据计算
3. 将输入输出保存为二进制文件
4. 遵循命名规范: `T<Operator>Test.case_<dtype>_<tile_shape>_<valid_shape>`

**核心组件:**
```python
class T<Operator>Params:
    def __init__(self, dtype, gm_row, gm_col, tile_row, tile_col, valid_row, valid_col):
        self.dtype = dtype
        self.tile_row = tile_row
        self.tile_col = tile_col
        self.valid_row = valid_row
        self.valid_col = valid_col

def gen_golden_data_<operator>(case_name, param):
    # 生成输入数据
    # 计算黄金输出
    # 保存为二进制文件
    input1.tofile("input1.bin")
    input2.tofile("input2.bin")
    golden.tofile("golden.bin")
```

**参考**: 复制 `tests/npu/a2a3/src/st/testcase/<operator_name>/gen_data.py` 并根据310P3特定tile尺寸调整(如需要)。

### 步骤4: 创建main.cpp

main.cpp文件实现使用Google Test框架的测试harness，关键结构：

1. **测试Fixture**: 定义继承自 `testing::Test` 的测试类
2. **辅助函数**: 实现 `GetGoldenDir()` 定位测试数据
3. **Launch函数模板**: 声明kernel启动函数
4. **测试函数模板**: 实现通用测试逻辑和ACL runtime
5. **测试用例**: 定义具体测试实例化

**核心代码结构:**
```cpp
#include "test_common.h"
#include "acl/acl.h"
#include <gtest/gtest.h>

using namespace std;
using namespace PtoTestCommon;

class T<OPERATOR>Test : public testing::Test {
protected:
    void SetUp() override {}
    void TearDown() override {}
};

std::string GetGoldenDir() {
    const testing::TestInfo *testInfo = testing::UnitTest::GetInstance()->current_test_info();
    const std::string caseName = testInfo->name();
    std::string suiteName = testInfo->test_suite_name();
    std::string fullPath = "../" + suiteName + "." + caseName;
    return fullPath;
}

template <typename T, int kTRows_, int kTCols_, int vRows, int vCols>
void LaunchT<OPERATOR>(T *out, T *src0, T *src1, void *stream);

template <typename T, int kTRows_, int kTCols_, int vRows, int vCols>
void test_<operator>() {
    // 1. 初始化ACL runtime
    aclInit(nullptr);
    aclrtSetDevice(0);
    aclrtStream stream;
    aclrtCreateStream(&stream);
    
    // 2. 分配内存
    // 3. 加载黄金数据
    // 4. 执行kernel
    // 5. 比较结果
    // 6. 清理资源
}

TEST_F(T<OPERATOR>Test, case_<dtype>_<tile_shape>_<valid_shape>) {
    test_<operator><type, params...>();
}
```

**参考**: 使用 `tests/npu/a2a3/src/st/testcase/<operator_name>/main.cpp` 作为模板。

### 步骤5: 创建Kernel实现 (<operator>_kernel.cpp)

该文件包含使用PTO指令的实际算子kernel实现。

**310P3关键**: 必须包含AscendC头文件:
```cpp
// [AscendC Supported] 添加AscendC头文件
#include "kernel_operator.h"
#include <pto/pto-inst.hpp>
#include <pto/common/constants.hpp>
#include "acl/acl.h"

using namespace pto;

template <typename T, int kTRows_, int kTCols_, int vRows, int vCols>
__global__ AICORE void runT<OPERATOR>(__gm__ T __out__ *out, __gm__ T __in__ *src0, __gm__ T __in__ *src1) {
    // Tile和GlobalTensor声明
    // PTO指令调用
    // 示例:
    using TileData = Tile<TileType::Vec, T, kTRows_, kTCols_, BLayout::RowMajor, -1, -1>;
    using DynShapeDim5 = Shape<1, 1, 1, vRows, vCols>;
    using DynStridDim5 = Stride<1, 1, 1, kTCols_, 1>;
    using GlobalData = GlobalTensor<T, DynShapeDim5, DynStridDim5>;
    
    // 使用PTO指令实现kernel逻辑
}

template <typename T, int kTRows_, int kTCols_, int vRows, int vCols>
void LaunchT<OPERATOR>(T *out, T *src0, T *src1, void *stream) {
    // 处理aclFloat16转换
    if constexpr (std::is_same_v<T, aclFloat16>)
        runT<OPERATOR><half, kTRows_, kTCols_, vRows, vCols>
            <<<1, nullptr, stream>>>((half *)(out), (half *)(src0), (half *)(src1));
    else
        runT<OPERATOR><T, kTRows_, kTCols_, vRows, vCols><<<1, nullptr, stream>>>(out, src0, src1);
}

// 每个测试用例的显式模板实例化
template void LaunchT<OPERATOR><float, ...>(float *out, float *src0, float *src1, void *stream);
template void LaunchT<OPERATOR><int32_t, ...>(int32_t *out, int32_t *src0, int32_t *src1, void *stream);
// ... 更多实例化
```

**参考**: 使用 `tests/npu/a2a3/src/st/testcase/<operator_name>/<operator>_kernel.cpp` 作为模板，但**必须添加** `kernel_operator.h` 头文件。

### 步骤6: 更新testcase/CMakeLists.txt

在 `tests/npu/310p3/src/st/testcase/CMakeLists.txt` 的 `ALL_TESTCASES` 列表中添加新算子：

```cmake
set(ALL_TESTCASES
    tadd
    <new_operator>  # 在此处添加新算子
)
```

建议按字母顺序排列以保持可维护性。

### 步骤7: 验证构建和运行脚本支持

通过 `-v 310p3` 参数，构建和运行脚本应已支持310P3。验证以下文件:
- `tests/script/build_st.py`: 应有 `310p3` 处理分支
- `tests/script/run_st.py`: 应有 `310p3` 处理分支
- `tests/run_st.sh`: 应有 `--310p3` 选项

### 步骤8: 更新验证脚本（如需要）

确保以下脚本支持310p3（如尚未支持）:
- `tests/validate_op_coverage.py`
- `tests/validate_testcase_names.py`

### 步骤9: 必须执行硬件测试

**关键要求**: 新增算子测试用例后，**必须**在实际310P3硬件上执行测试以验证正确性。这是强制性要求，不可跳过。

**测试顺序（必须执行）**:
1. 首先在simulator测试以验证基本功能
2. 然后**必须**在硬件(NPU)测试以确保真实环境正确性
3. 所有测试用例必须在simulator和硬件上都通过

**为什么硬件测试是强制性的**:
- Simulator可能无法捕获所有硬件特定问题
- 内存布局和时序在sim和硬件间存在差异
- 某些硬件特性仅在真实NPU上正确工作
- 验证算子在生产环境中可用

## 测试新增用例

### 生成黄金数据
```bash
cd tests/npu/310p3/src/st/testcase/<operator_name>
python3 gen_data.py

# 验证生成的数据文件存在
ls TADDSTest.case1/
# 应看到: input.bin, divider.bin, golden.bin
```

### 构建测试
```bash
# 从仓库根目录
python3 tests/script/build_st.py -r sim -v 310p3 -t <operator_name>

# 验证构建产物
ls tests/npu/310p3/src/st/build/bin/
ls tests/npu/310p3/src/st/build/lib/
```

### 在Simulator上运行（必须的第一步）
```bash
# 运行该算子的所有测试用例
python3 tests/script/run_st.py -r sim -v 310p3 -t <operator_name>

# 运行特定测试用例
python3 tests/script/run_st.py -r sim -v 310p3 -t <operator_name> -g T<OPERATOR>Test.case_<dtype>_<shape>
```

### 在硬件上运行（强制的第二步）
```bash
# 必须在实际310P3硬件上运行
python3 tests/script/run_st.py -r npu -v 310p3 -t <operator_name>

# 必须在硬件上运行所有测试用例
python3 tests/script/run_st.py -r npu -v 310p3 -t <operator_name> -g T<OPERATOR>Test.case*

# 验证所有测试通过，退出码为0
echo $?  # 应输出 0
```

**硬件测试要求**:
- 确保310P3设备可用且正确配置
- 正确设置 `ASCEND_HOME_PATH` 环境变量
- 使用 `npu-smi info` 命令验证设备状态
- 所有测试用例必须在硬件上通过才算算子完成

## 常见问题

1. **缺少AscendC头文件**: 310P3 kernel文件必须包含 `#include "kernel_operator.h"`
2. **编译架构错误**: 必须使用 `dav-m200`，不能使用 `dav-c220-*`
3. **缺少REGISTER_BASE标志**: 必须包含 `-DREGISTER_BASE` 编译标志
4. **测试名称错误**: 必须匹配 `T<OPERATOR>Test.case_*` 模式
5. **Tile尺寸不兼容**: 验证tile尺寸在310P3硬件上是否支持

## 验证清单

- [ ] 创建测试用例目录结构
- [ ] CMakeLists.txt使用正确函数(pto_vec_st/pto_cube_st/pto_mix_st)
- [ ] gen_data.py生成正确的黄金数据
- [ ] main.cpp遵循Google Test模式
- [ ] Kernel文件包含AscendC头文件
- [ ] 模板实例化匹配测试用例
- [ ] 添加到testcase/CMakeLists.txt的ALL_TESTCASES列表
- [ ] 所有测试用例目录中存在生成的黄金数据文件
- [ ] simulator上构建成功
- [ ] **[必须] simulator上测试通过**
- [ ] **[必须] 310P3硬件上测试通过（不可跳过）**
- [ ] 所有测试用例在simulator和硬件上都通过
- [ ] 硬件执行无运行时错误或警告

## 参考文件

- **310P3示例**: `tests/npu/310p3/src/st/testcase/tadd/`
- **a2a3参考**: `tests/npu/a2a3/src/st/testcase/<operator_name>/`
- **构建脚本**: `tests/script/build_st.py`, `tests/script/run_st.py`
- **CMakeLists参考**: `tests/npu/310p3/src/st/CMakeLists.txt`, `tests/npu/310p3/src/st/testcase/CMakeLists.txt`

## 其他注意事项

- 建议先在CPU simulator测试后再在310P3运行
- 构建时使用 `--clean` 标志确保全新编译
- 检查 `ASCEND_HOME_PATH` 环境变量设置正确
- 对于有多个变体(vec/cube/mix)的算子，如需要可创建独立测试目录
- 遵循命名规范: PTO算子使用 `t<operator>` (如 `tadd`, `tmatmul`, `tload`)

## Commit 5b7ea937分析总结

通过分析commit 5b7ea937 (新增310P3 TAdd测试框架及用例)，我们发现核心要点:

1. **目录结构**与a2a3完全一致(4个文件: CMakeLists.txt, gen_data.py, main.cpp, kernel.cpp)
2. **文件内容**可直接从a2a3复制，但必须添加 `#include "kernel_operator.h"` 到kernel.cpp
3. **编译选项**必须使用310P3特有的 `dav-m200` 和 `REGISTER_BASE`
4. **CMakeLists函数**统一使用 `pto_vec_st/pto_cube_st/pto_mix_st`
5. **测试执行**使用 `-v 310p3` 参数区分架构

建议实施流程:
1. 从a2a3复制同名算子目录
2. 添加AscendC头文件到kernel.cpp
3. 更新testcase列表
4. 测试验证