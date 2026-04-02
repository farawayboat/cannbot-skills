<!-- @file: coding_conventions.md
     @topic: naming, style, convention
     @agents: implementer
     @platform: ascend910b -->
# 编码规范和命名约定

本文档描述 Ascend C 算子代码的编码规范，供 AI 代码生成 Agent 参考以生成风格一致的代码。

<!-- @keywords: snake_case, PascalCase, camelCase, _def.cpp, _apt.cpp, _struct.h, _tiling.cpp, 文件命名, 类名, 命名空间, ops, optiling -->
## 1. 命名规范

### 1.1 文件命名

所有文件使用 **snake_case**（小写下划线分隔）：

| 文件类型 | 命名规则 | 示例 |
|---------|---------|------|
| 算子定义 | `{op_name}_def.cpp` | `leaky_relu_def.cpp` |
| Shape 推导 | `{op_name}_infershape.cpp` | `leaky_relu_infershape.cpp` |
| Tiling 实现 | `{op_name}_tiling_arch35.cpp` | `leaky_relu_tiling_arch35.cpp` |
| Tiling 头文件 | `{op_name}_tiling_arch35.h` | `leaky_relu_tiling_arch35.h` |
| 核函数入口 | `{op_name}_apt.cpp` | `leaky_relu_apt.cpp` |
| TilingData 结构 | `{op_name}_struct.h` | `leaky_relu_struct.h` |
| 示例 | `test_aclnn_{op_name}.cpp` | `test_aclnn_leaky_relu.cpp` |

### 1.2 类/结构体命名

使用 **PascalCase**：

| 类型 | 命名规则 | 示例 |
|------|---------|------|
| OpDef 类 | `{OpName}` | `class LeakyRelu : public OpDef` |
| Tiling 类 | `{OpName}Tiling` | `class LeakyReluTiling` |
| TilingData (host) | `{OpName}TilingData` | `struct LeakyReluTilingData` (in `op_host/`, with `BEGIN_TILING_DATA_DEF`) |
| TilingData (kernel) | `{OpName}KernelTilingData` | `struct LeakyReluKernelTilingData` (in `op_kernel/_struct.h`, plain struct) |
| CompileInfo | `{OpName}CompileInfo` | `struct LeakyReluCompileInfo` |
| Regbase Kernel | `{OpName}Regbase` | `class LeakyReluRegbase` |
| Kernel 类（传统） | `Kernel{OpName}` 或 `{OpName}Kernel` | `class KernelLeakyRelu` |

### 1.3 命名空间

| 用途 | 命名规则 | 示例 |
|------|---------|------|
| OpDef 注册 | `ops` | `namespace ops { ... }` |
| Tiling | `optiling` | `namespace optiling { ... }` |
| TilingData | `{OpName}Ns` | `namespace LeakyReluNs { ... }` |
| Kernel 内部 | `{OpName}Op` | `namespace AddOp { ... }` |
| Kernel 类 | `Ns{OpName}` | `namespace NsLeakyRelu { ... }` |

### 1.4 函数命名

| 类型 | 命名规则 | 示例 |
|------|---------|------|
| 核函数（extern "C"） | snake_case | `void leaky_relu(GM_ADDR ...)` |
| Tiling 入口 | PascalCase | `TilingForLeakyRelu(context)` |
| TilingPrepare | PascalCase | `TilingPrepareForLeakyRelu(context)` |
| InferShape | PascalCase | `InferShape4LeakyRelu(context)` |
| 成员方法 | PascalCase | `RunTiling()`, `SetTilingData()` |

### 1.5 变量命名

| 类型 | 命名规则 | 示例 |
|------|---------|------|
| 局部变量 | camelCase | `blockDim`, `tileLength` |
| 成员变量 | camelCase | `tilingContext`, `outputDtype` |
| 私有成员 | camelCase 或尾下划线 | `pipe_`, `probQueX_` |
| 常量 | UPPER_SNAKE_CASE | `BUFFER_NUM`, `BLOCK_SIZE` |
| constexpr | UPPER_SNAKE_CASE | `constexpr uint64_t TILING_KEY = 101` |
| GM 变量 | 后缀 Gm | `xGm`, `yGm`, `outputGm_` |
| Local 变量 | 后缀 Local | `xLocal`, `yLocal` |
| Queue 变量 | 后缀 Que/Queue | `inQueue`, `outQueY_` |

### 1.6 宏命名

```cpp
// 全部大写 + 下划线
#define BUFFER_NUM 2
#define BLOCK_SIZE 32
```

### 1.7 Include Guard

```cpp
// 大写 + 下划线，反映文件路径
#ifndef OPS_MATH_ABS_OP_HOST_ABS_TILING_ARCH35_H
#define OPS_MATH_ABS_OP_HOST_ABS_TILING_ARCH35_H
// ...
#endif  // OPS_MATH_ABS_OP_HOST_ABS_TILING_ARCH35_H

// 简化版本也可接受
#ifndef ABS_STRUCT_H
#define ABS_STRUCT_H
```

<!-- @keywords: 版权声明, include顺序, using namespace, copyright, 头文件, 代码结构 -->
## 2. 代码结构规范

### 2.1 文件头部注释

所有文件必须以版权声明开头：

```cpp
/**
 * Copyright (c) 2025 Huawei Technologies Co., Ltd.
 * This program is free software, you can redistribute it and/or modify
 * it under the terms and conditions of CANN Open Software License
 * Agreement Version 2.0 (the "License").
 * ...
 */

/*!
 * \file xxx_def.cpp
 * \brief xxx description
 */
```

### 2.2 Include 顺序

```cpp
// 1. 对应的头文件
#include "xxx_tiling_arch35.h"

// 2. C++ 标准库
#include <iostream>

// 3. 第三方/系统头文件
#include <graph/utils/type_utils.h>

// 4. 项目/框架头文件
#include "register/op_def_registry.h"
#include "tiling/tiling_api.h"

// 5. 本项目内部头文件
#include "../../op_kernel/arch35/xxx_regbase.h"
```

### 2.3 using 声明

```cpp
// 在 .cpp 文件中可以使用 using namespace
using namespace ge;
using namespace AscendC;
using namespace Ops::Base;
using namespace XxxNs;

// 在 .h 文件中避免 using namespace，或限定在命名空间内
```

<!-- @keywords: OpDef, DataType, Format, ExtendCfgInfo, opFile.value, AddConfig, 一一对应, dtype组合 -->
## 3. OpDef 编码规范

### 3.1 DataType / Format 对应

Input/Output 的 DataType 和 Format 数组必须**长度一致且位置对应**：

```cpp
// 正确：3 种 dtype 对应 3 种 format
this->Input("x")
    .DataType({ge::DT_FLOAT16, ge::DT_FLOAT, ge::DT_BF16})
    .Format({ge::FORMAT_ND, ge::FORMAT_ND, ge::FORMAT_ND})
    .UnknownShapeFormat({ge::FORMAT_ND, ge::FORMAT_ND, ge::FORMAT_ND});

// 错误：数组长度不匹配
this->Input("x")
    .DataType({ge::DT_FLOAT16, ge::DT_FLOAT})  // 2 个
    .Format({ge::FORMAT_ND});                    // 1 个 <- 错误!
```

### 3.2 多 dtype 组合

对于二元算子，多种输入 dtype 组合按位置对应：

```cpp
// 位置 0: fp16+fp16->fp16, 位置 1: fp32+fp32->fp32, ...
this->Input("x1").DataType({ge::DT_FLOAT16, ge::DT_FLOAT, ge::DT_INT32});
this->Input("x2").DataType({ge::DT_FLOAT16, ge::DT_FLOAT, ge::DT_INT32});
this->Output("y").DataType({ge::DT_FLOAT16, ge::DT_FLOAT, ge::DT_INT32});
```

### 3.3 ExtendCfgInfo

```cpp
// 指向核函数入口文件（不含后缀）
.ExtendCfgInfo("opFile.value", "leaky_relu_apt");
// 必须与 op_kernel/ 下的实际文件名一致
```

<!-- @keywords: OP_CHECK_NULL_WITH_CONTEXT, TilingKey, constexpr, 属性位置, ATTR_POS, 空指针检查 -->
## 4. Tiling 编码规范

### 4.1 错误处理

必须检查所有可能为 null 的指针：

```cpp
auto inputDesc = tilingContext->GetInputDesc(0);
OP_CHECK_NULL_WITH_CONTEXT(tilingContext, inputDesc);  // 空指针检查

OP_CHECK_IF(inputDtype != outputDtype,
    OP_LOGE(tilingContext, "dtype mismatch: input=%d, output=%d",
            inputDtype, outputDtype),
    return ge::GRAPH_FAILED);
```

### 4.2 TilingKey 常量

```cpp
// 定义为 constexpr，放在命名空间内
namespace optiling {
constexpr uint64_t XXX_TILING_KEY_ELEMENTWISE = 101;
constexpr uint64_t XXX_TILING_KEY_BF16 = 102;
constexpr uint64_t XXX_WORKSPACE_RESERVE_BYTE = 16777216;  // 16MB
```

### 4.3 属性位置常量

```cpp
// 属性位置与 _def.cpp 中声明顺序一致
const int ATTR_ALPHA_POS = 0;
const int ATTR_SCALE_POS = 1;
const int ATTR_INPUT_SCALE_POS = 2;
```

<!-- @keywords: TilingData, DTYPE_X, DTYPE_Y, KernelXxx, TPipe, TQue, GlobalTensor, 属性传递, 模板 -->
## 5. Kernel 编码规范

### 5.1 属性传递

```cpp
// 属性通过 TilingData 结构体传入 kernel
// 在 _struct.h 中定义
struct XxxTilingData {
    EleBaseTilingData baseTiling;
    float alpha;    // 属性值
    float scale;    // 属性值
};

// 在 kernel 中通过 tilingData 直接读取
float alpha = tilingData.alpha;
float scale = tilingData.scale;
```

### 5.2 DTYPE_X 宏

```cpp
// DTYPE_X, DTYPE_Y, DTYPE_X1, DTYPE_X2 等是编译时由框架定义的类型宏
// 根据编译的 dtype 组合自动替换为实际类型
if constexpr (std::is_same<DTYPE_X, half>::value) { ... }
else if constexpr (std::is_same<DTYPE_X, float>::value) { ... }
```

### 5.3 传统范式类结构

```cpp
template <typename T>
class KernelXxx {
public:
    __aicore__ inline KernelXxx() {};
    __aicore__ inline void Init(GM_ADDR x, GM_ADDR y, ...);
    __aicore__ inline void Process();

private:
    __aicore__ inline void CopyIn(int32_t idx);
    __aicore__ inline void Compute(int32_t idx);
    __aicore__ inline void CopyOut(int32_t idx);

private:
    TPipe pipe;
    TQue<QuePosition::VECIN, BUFFER_NUM> inQueue;
    TQue<QuePosition::VECOUT, BUFFER_NUM> outQueue;
    GlobalTensor<T> xGm, yGm;
    // tiling 参数
    uint32_t blockLength;
    uint32_t tileNum;
    uint32_t tileLength;
};
```

<!-- @keywords: CMakeLists.txt, SUPPORT_COMPUTE_UNIT, SUPPORT_TILING_DIR, add_all_modules_sources, ACLNNTYPE, OPTYPE -->
## 6. CMakeLists.txt 规范

```cmake
# 芯片配置
set(SUPPORT_COMPUTE_UNIT "ascend950")
set(SUPPORT_TILING_DIR "arch35")

# 标准注册
add_all_modules_sources(
    OPTYPE <op_name>                        # 算子名（与目录名一致）
    ACLNNTYPE aclnn_exclude                  # aclnn_exclude 或 aclnn_auto
    COMPUTE_UNIT ${SUPPORT_COMPUTE_UNIT}
    TILING_DIR ${SUPPORT_TILING_DIR}
    DISABLE_IN_OPP TRUE                      # 自定义算子
)
```

<!-- @keywords: 注释, comment, 单行注释, 中文注释 -->
## 7. 注释规范

```cpp
// 单行注释使用 //，保持简洁
uint32_t blockIdx = GetBlockIdx();  // 当前核索引

// 重要逻辑块用注释分隔
// ---- 核心 Tiling 逻辑 ----

// 中文注释可用于复杂逻辑说明
// 走新的模板tiling
```

<!-- @keywords: GM, UB, MTE, AIV, AIC, APT, Brc, 缩写, Global Memory, Unified Buffer -->
## 8. 常用缩写对照

| 缩写 | 全称 | 说明 |
|------|------|------|
| GM | Global Memory | 全局内存 |
| UB | Unified Buffer | 统一缓冲区 |
| MTE | Memory Transfer Engine | 内存搬运引擎 |
| AIV | AI Vector | 向量计算核 |
| AIC | AI Cube | 矩阵计算核 |
| APT | Auto Pipeline Template | 自动管道模板 |
| Brc | Broadcast | 广播 |
| Sch | Schedule | 调度 |
| Ns | Namespace | 命名空间 |
