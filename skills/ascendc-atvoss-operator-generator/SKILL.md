---
name: atvoss-operator-generator
description: 生成基于 atvoss 框架的算子代码。atvoss 算子指输入输出 shape 满足 Elementwise、Broadcast 或 Reduce 推导关系的算子。使用 Ops::Base::DAGSch 框架和 ElementwiseSch/BroadcastSch/ReduceSch 调度器。
---

# atvoss 算子生成器

## atvoss 框架概述

atvoss 是华为 CANN 中用于快速开发 Elementwise/Broadcast/Reduce 算子的框架，核心组件：

| 组件 | 路径 | 用途 |
|------|------|------|
| DAG 框架 | `atvoss/util/dag.h` | `DAGSch` 定义计算图结构 |
| Vec 操作 | `atvoss/util/vec.h` | `Vec::Muls`, `Vec::Adds` 等向量操作（封装层） |
| Placeholder | `atvoss/util/placeholder.h` | 输入输出占位符定义 |
| Elewise 调度 | `atvoss/elewise/elewise_sch.h` | `ElementwiseSch` 逐元素调度器 |
| Broadcast 调度 | `atvoss/broadcast/broadcast_sch.h` | `BroadcastSch` 广播调度器 |
| Reduce 调度 | `atvoss/reduce/reduce_sch.h` | `ReduceSch` 归约调度器 |
| Tiling 基类 | `atvoss/elewise/elewise_tiling.h` | `ElewiseBaseTiling` tiling 计算 |

## 实现决策流程

```
生成算子代码时：
  │
  ├─→ vec.h 是否有对应操作？
  │     ├─ 是 → 使用 Vec::{Op} → DAGSch + ElementwiseSch
  │     │
  │     └─ 否 → AscendC adv_api 是否有？
  │            ├─ 是，但需要临时 buffer → 使用简化版 TPipe + AscendC::Op
  │            │
  │            └─ 是，不需要临时 buffer → 自定义 Vf（参考 sign.h SignCustom）
  │            │
  │            └─ 否 → 自定义 Vf，使用 AscendC 微指令实现
```

## ⚠️ 重要经验

### 1. 超越函数必须升精度到 float 计算

**问题**：超越函数（Asin, Acos, Atan, Sinh, Cosh, Tanh 等）使用 Taylor 展开或其他近似算法，如果直接在 half/bfloat16 下计算，精度会很差。

**解决方案**：在 DAG 中使用 `Vec::Cast` 节点做类型转换：
- 输入 half/bfloat16 → Cast to float → 在 float 下计算 → Cast back to half/bfloat16

**参考实现**（asin_dag.h）：
```cpp
constexpr int CastModeToFp32 = 0;
constexpr int CastModeToFp16 = 2;  // 用于 float -> half

// float 版本：直接计算
template <typename T>
struct AsinOpDirect {
    using InputX = Bind<Vec::CopyIn<T>, Placeholder::In0<T>>;
    using Y = Bind<AsinDag::AsinCustom<T>, InputX>;
    using OpCopyOut = Bind<Vec::CopyOut<T>, Placeholder::Out0<T>, Y>;
    using Outputs = Elems<OpCopyOut>;
    using MemCfg = MemOptCfg<MemLevel::LEVEL_2>;
    using OpDag = DAGSch<Outputs, void, MemCfg>;
};

// half/bfloat16 版本：cast to float -> compute -> cast back
template <typename T>
struct AsinOpWithCast {
    using OpCopyIn = Bind<Vec::CopyIn<T>, Placeholder::In0<T>>;
    using Cast0 = Bind<Vec::Cast<float, T, CastModeToFp32>, OpCopyIn>;  // T -> float
    using OpAsin = Bind<AsinDag::AsinCustom<float>, Cast0>;
    using Cast1 = Bind<Vec::Cast<T, float, CastModeToFp16>, OpAsin>;     // float -> T
    using OpCopyOut = Bind<Vec::CopyOut<T>, Placeholder::Out0<T>, Cast1>;
    using Outputs = Elems<OpCopyOut>;
    using MemCfg = MemOptCfg<MemLevel::LEVEL_2>;
    using OpDag = DAGSch<Outputs, void, MemCfg>;
};
```

### 2. op_api 层仅做分发，类型转换在 kernel 层完成

**原因**：保持 op_api 简洁，类型转换逻辑在 DAG 中完成更容易维护。

**op_api/asin.cpp**（保持简洁）：
```cpp
const aclTensor* Asin(const aclTensor* self, aclOpExecutor* executor)
{
    auto result = executor->AllocTensor(self->GetViewShape(), self->GetDataType());
    if (IsAiCoreSupport(self)) {
        return AsinAiCore(self, result, executor);
    } else {
        return AsinAiCpu(self, result, executor);
    }
}
```

### 3. kernel 层根据 dtype 选择不同 DAG

**{op}_apt.cpp**：
```cpp
if constexpr (std::is_same<DTYPE_X, half>::value) {
    ElementwiseSch<0UL, AsinDag::AsinOpWithCast<half>::OpDag> sch(...);
} else if constexpr (std::is_same<DTYPE_X, float>::value) {
    ElementwiseSch<0UL, AsinDag::AsinOpDirect<float>::OpDag> sch(...);
} else if constexpr (std::is_same<DTYPE_X, bfloat16_t>::value) {
    ElementwiseSch<0UL, AsinDag::AsinOpWithCast<bfloat16_t>::OpDag> sch(...);
}
```

### 4. 目录结构必须正确

- `op_api/` 目录必须与 `op_host/` **同级**，不能放在 `op_host/` 内部
- `op_host/` 下必须包含 `{op}_def.cpp` 和 `{op}_infershape.cpp`
- `op_host/config/ascend950/` 必须包含 `simplified_key.ini` 和 `binary.json`

### 5. CMakeLists.txt 配置

**算子目录下的 CMakeLists.txt**（参考 `math/sign/CMakeLists.txt`）：
```cmake
# 设置算子定义时支持的芯片类型
set(SUPPORT_COMPUTE_UNIT "ascend950" "mc62cm12a")
# 设置每种芯片类型对应的tiling文件目录
set(SUPPORT_TILING_DIR "arch35" "arch35")
add_all_modules_sources(OPTYPE asin ACLNNTYPE aclnn_exclude COMPUTE_UNIT ${SUPPORT_COMPUTE_UNIT} TILING_DIR ${SUPPORT_TILING_DIR} DISABLE_IN_OPP TRUE)
```

**注意**：
- 使用 `add_all_modules_sources` 而不是 `add_modules_sources`
- **不要**在 `op_host/` 下创建 CMakeLists.txt（会导致重复定义）
- **不要**在 `tests/` 目录下创建 CMakeLists.txt（sign 没有，asin 也不需要）

### 6. UT 测试文件路径

**目录结构**（参考 sign）：
```
{operator_name}/tests/ut/op_host/
├── test_{op}_infershape.cpp       # infershape 测试
└── op_api/
    └── test_{op}.cpp              # op_api 测试（include 使用 "../../../../op_api/xxx.h"）
```

**注意**：
- 测试文件放 `tests/ut/op_host/` 下
- `op_api/` 测试的 include 路径：`#include "../../../../op_api/xxx.h"`
- sign 没有在 `tests/` 下创建 CMakeLists.txt，asin 也不需要

### 7. 编译验证

**⚠️ 修改代码后必须编译验证**

```bash
# 清理 build 缓存（每次编译前建议清理）
rm -rf build/CMakeCache.txt build/CMakeFiles

# 编译 kernel（验证 kernel 代码逻辑正确性）
./build.sh --ops=asin --opkernel --soc=ascend950 --noexec -O2

# 编译 ophost（验证 tiling 代码正确性）
./build.sh --ophost --soc=ascend950 --noexec -O2
```

**注意**：
- kernel 代码开发完成后**必须执行 kernel 编译**，验证 DAG、自定义 Vf 等代码正确性
- tiling 代码修改后**必须执行 ophost 编译**
- soc 默认使用 `ascend950`

**已知问题**：
- `stateless_randperm` 模块可能存在 API 错误（如 `GetSortMaxMinTmpSize` 不存在），会导致整体编译失败，但不影响 asin 本身

### 8. Tiling Header 文件正确写法

**错误写法**（缺少 includes，继承方式错误）：
```cpp
// ❌ 错误：缺少必要的 includes，继承的 ElewiseTiling 基类找不到
#include "op_host/tiling_util.h"

class AsinTiling : public ElewiseTiling {  // 编译报错：expected class-name before '{'
    AsinTiling(gert::TilingContext* context) : ElewiseTiling(context) {}
    AsinTilingData* tiling;  // 编译报错：AsinTilingData does not name a type
};
```

**正确写法**（参考 sign_tiling_arch35.h）：
```cpp
// ✅ 正确：包含所有必要的头文件，独立类，不继承 ElewiseTiling
#include "register/tilingdata_base.h"
#include "register/op_impl_registry.h"
#include "atvoss/elewise/elewise_tiling.h"
#include "math/asin/op_kernel/arch35/asin_tilingdata.h"

namespace optiling {
class AsinTiling {
public:
    explicit AsinTiling(gert::TilingContext* context) : tilingContext(context) {};
    ~AsinTiling() = default;
    ge::graphStatus RunTiling();

protected:
    ge::graphStatus SetTilingData();
    ge::graphStatus CalcOutputDtype();
    ge::graphStatus CheckShape();

private:
    gert::TilingContext* tilingContext;   // 注意：是成员变量，不是继承
    ge::DataType outputDtype;
    AsinTilingData* tiling;
};
}  // namespace optiling
```

**关键点**：
1. 必须包含 `register/tilingdata_base.h`、`register/op_impl_registry.h`、`atvoss/elewise/elewise_tiling.h`
2. Tiling 类**不要继承** `ElewiseTiling`，而是将 `tilingContext` 作为成员变量
3. 需要声明 `outputDtype`、`inputDtype`、`tiling` 等成员变量

### 9. DAG 中 MicroAPI 正确用法

**错误写法**（CANN 9.0.0 不识别）：
```cpp
#ifdef __CCE_AICORE__
    using MicroAPI = AscendC::MicroAPI;           // ❌ using 别名不识别
    using RegTrait = AscendC::MicroAPI::RegTraitNumOne;

    uint16_t loopNum = CeilDiv(count, VL);         // ❌ CeilDiv 不是有效函数
    __VEC_SCOPE__() {                             // ❌ 多了括号
        MicroAPI::RegTensor<T, RegTrait> vregInput;
    }
#endif
```

**正确写法**（参考 sign.h）：
```cpp
#ifdef __CCE_AICORE__
    uint16_t loopNum = CeilDivision(count, VL);   // ✅ CeilDivision（不是 CeilDiv）
    __VEC_SCOPE__                                 // ✅ 无括号
    {
        AscendC::MicroAPI::RegTensor<T, AscendC::MicroAPI::RegTraitNumOne> vregInput;
        AscendC::MicroAPI::MaskReg mask;
        mask = AscendC::MicroAPI::UpdateMask<T, AscendC::MicroAPI::RegTraitNumOne>(count);
        AscendC::MicroAPI::DataCopy(vregInput, ...);
    }
#endif
```

**关键点**：
- 用 `CeilDivision` 不是 `CeilDiv`
- 用完整命名空间 `AscendC::MicroAPI::...`，不能用 `using` 别名
- `__VEC_SCOPE__` 没有括号

## 代码结构模板

```
{operator_name}/
├── op_kernel/                   # Kernel 实现（atvoss 框架）
│   ├── arch35/
│   │   ├── {op}_dag.h           # DAG 定义（使用自定义 Vf 或 Vec）
│   │   └── {op}_tilingdata.h    # Tiling 数据结构
│   └── {op}_apt.cpp             # Kernel 实现
├── op_host/                     # Host 端算子定义（必须）
│   ├── {op}_def.cpp             # 算子定义（OpDef）
│   ├── {op}_inferfshape.cpp     # Shape 推导
│   ├── arch35/
│   │   ├── {op}_tiling_arch35.cpp  # Host 端 Tiling 计算
│   │   └── {op}_tiling_arch35.h    # Tiling 类定义
│   └── config/ascend950/             # 芯片配置（必须）
│       ├── {op}_simplified_key.ini  # 简化 key 配置
│       └── {op}_binary.json         # 二进制配置
├── op_api/                      # ACLNN API 实现（与 op_host 同级）
│   ├── {op}.cpp
│   ├── {op}.h
│   ├── aclnn_{op}.cpp
│   └── aclnn_{op}.h
├── op_graph/
│   └── {op}_proto.h             # 原型定义
└── tests/                       # 测试用例
```

**注意**：
- `op_api/` 目录必须与 `op_host/` 同级，不能放在 `op_host/` 内部
- `op_host/` 下的 `config/ascend950/` 目录必须包含 `simplified_key.ini` 和 `binary.json`
- `op_host/` 下必须包含 `{op}_def.cpp` 和 `{op}_inferfshape.cpp`

## DAG 定义模板 (`{op}_dag.h`)

### 情况1：vec.h 有对应操作

```cpp
#include "atvoss/util/dag.h"
#include "atvoss/util/vec.h"
#include "atvoss/util/placeholder.h"

namespace {OpName}Dag {
using namespace Ops::Base;

// 单输入单输出 Elementwise 算子（vec.h 有）
template <typename T>
struct {Op}Op {
    using InputX = Bind<Vec::CopyIn<T>, Placeholder::In0<T>>;
    using Y = Bind<Vec::{Op}<T>, InputX>;  // vec.h 中存在的操作
    using OpCopyOut = Bind<Vec::CopyOut<T>, Placeholder::Out0<T>, Y>;
    using Outputs = Elems<OpCopyOut>;
    using MemCfg = MemOptCfg<MemLevel::LEVEL_2>;
    using OpDag = DAGSch<Outputs, void, MemCfg>;
};
}  // namespace {OpName}Dag
```

### 情况2：vec.h 无对应操作，需要自定义 Vf（参考 sign.h）

```cpp
#include "atvoss/util/dag.h"
#include "atvoss/util/vec.h"
#include "atvoss/util/placeholder.h"

namespace {OpName}Dag {
using namespace Ops::Base;

// 自定义 Vf：继承 Vec::ElemwiseUnaryOP，使用 AscendC 微指令实现
template <class T>
struct {Op}Custom : public Vec::ElemwiseUnaryOP<T, T> {
    __aicore__ inline {Op}Custom(LocalTensor<T>& dst, LocalTensor<T>& src, uint32_t count)
    {
#ifdef __CCE_AICORE__
        using MicroAPI = AscendC::MicroAPI;
        using RegTrait = AscendC::MicroAPI::RegTraitNumOne;

        uint32_t VL = AscendC::VECTOR_REG_WIDTH / sizeof(T);
        uint16_t loopNum = CeilDiv(count, VL);

        __VEC_SCOPE__() {
            MicroAPI::RegTensor<T, RegTrait> vregInput;
            MicroAPI::RegTensor<T, RegTrait> vregOutput;
            MicroAPI::MaskReg mask;

            for (uint16_t loopIdx = 0; loopIdx < loopNum; loopIdx++) {
                mask = MicroAPI::UpdateMask<T, RegTrait>(count);
                MicroAPI::DataCopy(vregInput, ...);

                // 使用 AscendC 微指令实现计算
                // MicroAPI::Add/Sub/Mul/Div/CompareScalar/Select 等

                MicroAPI::DataCopy(..., vregOutput, mask);
            }
        }
#endif
    }
};

template <typename T>
struct {Op}Op {
    using InputX = Bind<Vec::CopyIn<T>, Placeholder::In0<T>>;
    using Y = Bind<{OpName}Dag::{Op}Custom<T>, InputX>;
    using OpCopyOut = Bind<Vec::CopyOut<T>, Placeholder::Out0<T>, Y>;
    using Outputs = Elems<OpCopyOut>;
    using MemCfg = MemOptCfg<MemLevel::LEVEL_2>;
    using OpDag = DAGSch<Outputs, void, MemCfg>;
};
}  // namespace {OpName}Dag
```

## Vec 操作列表（vec.h 中有 ✅）

| 操作 | 模板 | 说明 |
|------|------|------|
| Abs | `Vec::Abs<T>` | 绝对值 |
| Reciprocal | `Vec::Reciprocal<T>` | 倒数 |
| Sqrt | `Vec::Sqrt<T>` | 平方根 |
| Exp | `Vec::Exp<T>` | 指数 |
| Log | `Vec::Log<T>` | 对数 |
| Sin | `Vec::Sin<T>` | 正弦 |
| Cos | `Vec::Cos<T>` | 余弦 |
| Adds | `Vec::Adds<T>` | 标量加法 |
| Muls | `Vec::Muls<T>` | 标量乘法 |
| Subs | `Vec::Subs<T>` | 标量减法 |
| Divs | `Vec::Divs<T>` | 标量除法 |
| Add | `Vec::Add<T>` | 广播加法 |
| Mul | `Vec::Mul<T>` | 广播乘法 |
| Sub | `Vec::Sub<T>` | 广播减法 |
| Div | `Vec::Div<T>` | 广播除法 |
| Max | `Vec::Max<T>` | 广播取大 |
| Min | `Vec::Min<T>` | 广播取小 |

### vec.h 中没有的操作 ❌

| 操作 | 替代方案 |
|------|---------|
| Asin | 自定义 Vf（参考 sign.h SignCustom） |
| Acos | 自定义 Vf |
| Atan | 自定义 Vf |
| Sinh | 自定义 Vf |
| Cosh | 自定义 Vf |
| Tanh | 自定义 Vf |
| Sign | 自定义 Vf（sign.h 已实现） |
| Neg | 自定义 Vf |
| Square | 自定义 Vf |

## 自定义 Vf 模板（参考 sign.h）

### 普通算子自定义 Vf（参考 sign.h）

```cpp
struct SignCustom : public Vec::ElemwiseUnaryOP<T, T> {
    __aicore__ inline SignCustom(LocalTensor<T>& dst, LocalTensor<T>& src, uint32_t count)
    {
#ifdef __CCE_AICORE__
        using MicroAPI = AscendC::MicroAPI;
        using RegTrait = AscendC::MicroAPI::RegTraitNumOne;

        // ... 实现
#endif
    }
};
```

### 超越函数自定义 Vf（参考 asin_dag.h）

超越函数的 Vf 统一使用 float 实现，通过 DAG 中的 Cast 节点处理类型转换：

```cpp
// 仅实现 float 版本
template <class T>
struct AsinCustom : public Vec::ElemwiseUnaryOP<T, T> {
    __aicore__ inline AsinCustom(LocalTensor<T>& dst, LocalTensor<T>& src, uint32_t count)
    {
#ifdef __CCE_AICORE__
        using MicroAPI = AscendC::MicroAPI;
        using RegTrait = AscendC::MicroAPI::RegTraitNumOne;

        // Taylor 展开实现 asin(x)
        // ... 全部使用 float 运算
#endif
    }
};
```

### 常用 AscendC 微指令

| 微指令 | 用途 |
|--------|------|
| `MicroAPI::DataCopy` | 数据搬运 |
| `MicroAPI::Add/Sub/Mul/Div` | 算术运算 |
| `MicroAPI::Muls/Adds` | 标量运算 |
| `MicroAPI::CompareScalar` | 标量比较 |
| `MicroAPI::Select` | 条件选择 |
| `MicroAPI::Duplicate` | 复制常量 |
| `MicroAPI::Abs` | 绝对值 |
| `MicroAPI::Sqrt` | 平方根 |
| `MicroAPI::Cast` | 类型转换 |

## Kernel 实现 (`{op}_apt.cpp`)

### 普通 Elementwise 算子

```cpp
#include "kernel_operator.h"
#include "kernel_tiling/kernel_tiling.h"
#include "{op}_dag.h"
#include "{op}_tilingdata.h"
#include "atvoss/elewise/elewise_sch.h"

using namespace AscendC;

__global__ __aicore__ void {opLower}(GM_ADDR x, GM_ADDR y, GM_ADDR workspace, GM_ADDR tiling)
{
    KERNEL_TASK_TYPE_DEFAULT(KERNEL_TYPE_AIV_ONLY);
    REGISTER_TILING_DEFAULT({Op}TilingData);
    GET_TILING_DATA(tilingData, tiling);
    TPipe pipe;

    if constexpr (std::is_same<DTYPE_X, float>::value) {
        ElementwiseSch<0UL, {OpName}Dag::{Op}Op<float>::OpDag> sch(&(tilingData.baseTiling), &pipe);
        sch.Init(x, y);
        sch.Process();
    } else if constexpr (std::is_same<DTYPE_X, half>::value) {
        ElementwiseSch<0UL, {OpName}Dag::{Op}Op<half>::OpDag> sch(&(tilingData.baseTiling), &pipe);
        sch.Init(x, y);
        sch.Process();
    } else if constexpr (std::is_same<DTYPE_X, bfloat16_t>::value) {
        ElementwiseSch<0UL, {OpName}Dag::{Op}Op<bfloat16_t>::OpDag> sch(&(tilingData.baseTiling), &pipe);
        sch.Init(x, y);
        sch.Process();
    }
}
```

### 超越函数（必须在 float 下计算）

```cpp
#include "kernel_operator.h"
#include "kernel_tiling/kernel_tiling.h"
#include "{op}_dag.h"
#include "{op}_tilingdata.h"
#include "atvoss/elewise/elewise_sch.h"

using namespace AscendC;

__global__ __aicore__ void {opLower}(GM_ADDR x, GM_ADDR y, GM_ADDR workspace, GM_ADDR tiling)
{
    KERNEL_TASK_TYPE_DEFAULT(KERNEL_TYPE_AIV_ONLY);
    REGISTER_TILING_DEFAULT({Op}TilingData);
    GET_TILING_DATA(tilingData, tiling);
    TPipe pipe;

    if constexpr (std::is_same<DTYPE_X, half>::value) {
        // half: cast to float -> compute -> cast back
        ElementwiseSch<0UL, {OpName}Dag::{Op}OpWithCast<half>::OpDag> sch(&(tilingData.baseTiling), &pipe);
        sch.Init(x, y);
        sch.Process();
    } else if constexpr (std::is_same<DTYPE_X, float>::value) {
        // float: direct compute
        ElementwiseSch<0UL, {OpName}Dag::{Op}OpDirect<float>::OpDag> sch(&(tilingData.baseTiling), &pipe);
        sch.Init(x, y);
        sch.Process();
    } else if constexpr (std::is_same<DTYPE_X, bfloat16_t>::value) {
        // bfloat16: cast to float -> compute -> cast back
        ElementwiseSch<0UL, {OpName}Dag::{Op}OpWithCast<bfloat16_t>::OpDag> sch(&(tilingData.baseTiling), &pipe);
        sch.Init(x, y);
        sch.Process();
    }
}
```

## 参考算子搜索

**不要只参考 sign 算子**，可以根据需要搜索其他更合适的算子作为参考：

```bash
# 搜索使用 ElementwiseSch 的算子（逐元素操作）
grep -r "ElementwiseSch" math/*/op_kernel/*.cpp | head -20

# 搜索使用 BroadcastSch 的算子（广播操作）
grep -r "BroadcastSch" math/*/op_kernel/*.cpp | head -20

# 搜索使用 ReduceSch 的算子（归约操作）
grep -r "ReduceSch" math/*/op_kernel/*.cpp | head -20
```

**常见参考算子**：
| 算子类型 | 参考算子 | 说明 |
|---------|---------|------|
| Elementwise + 自定义 Vf | `sign`, `neg`, `square` | 自定义 Vf 实现 |
| Elementwise + vec.h 操作 | `abs`, `sqrt`, `sin`, `cos` | 使用 vec.h 封装操作 |
| Broadcast | `add`, `sub`, `mul`, `div` | 广播二元操作 |
| Reduce | `reduce_sum`, `reduce_mean`, `reduce_max` | 归约操作 |

## 参考文档

| 文档 | 说明 |
|------|------|
| [elementwise-guide.md](references/elementwise-guide.md) | Elementwise 算子开发指南 |
| [broadcast-guide.md](references/broadcast-guide.md) | Broadcast 算子开发指南 |
| [reduce-guide.md](references/reduce-guide.md) | Reduce 算子开发指南 |
| [shape-inference.md](references/shape-inference.md) | Shape 推导规则详解 |
| [api-reference.md](references/api-reference.md) | atvoss API 参考 |
| [custom-vf-guide.md](references/custom-vf-guide.md) | 自定义 Vf 开发指南（新增） |
