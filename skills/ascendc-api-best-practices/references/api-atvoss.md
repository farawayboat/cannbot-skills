# ATVOSS框架开发指南

> 基于 ReluGrad/LeakyRelu 算子开发实践总结的 ATVOSS 框架算子开发技能指南

## 目录

- [1. ATVOSS框架概述](#1-atvoss框架概述)
- [2. ATVOSS开发全流程 (6步法)](#2-atvoss开发全流程-6步法)
- [3. DAG计算图定义](#3-dag计算图定义)
- [4. Tiling切分策略](#4-tiling切分策略)
- [5. Kernel入口实现](#5-kernel入口实现)
- [6. 模板参数与tiling key机制](#6-模板参数与tiling-key机制)
- [7. Elewise vs Broadcast模式选择](#7-elewise-vs-broadcast模式选择)
- [8. 完整文件清单模板](#8-完整文件清单模板)
- [9. ATVOSS特有问题排查](#9-atvoss特有问题排查)

---

## 1. ATVOSS框架概述

ATVOSS (Ascend Tensor Vector Operation Scheduling System) 是昇腾 AscendC 算子开发的核心框架，提供了：

| 组件 | 功能 | 头文件路径 |
|:---|:---|:---|
| **DAG DSL** | 声明式计算图定义 | `atvoss/util/dag.h`, `atvoss/util/vec.h` |
| **ElewiseSch** | 单输入逐元素调度器 | `atvoss/elewise/elewise_sch.h` |
| **BroadcastSch** | 多输入广播调度器 | `atvoss/broadcast/broadcast_sch.h` |
| **ElewiseBaseTiling** | 逐元素切分策略 | `atvoss/elewise/elewise_tiling.h` |
| **BroadcastBaseTiling** | 广播切分策略 | `atvoss/broadcast/broadcast_tiling.h` |
| **Placeholder** | 输入/输出/变量占位符 | `atvoss/util/placeholder.h` |
| **Vec** | 向量操作原语 | `atvoss/util/vec.h` |

### ATVOSS核心理念

```
算子 = DAG(计算图) + Tiling(切分) + Scheduling(调度)
```

开发者只需定义 **计算逻辑(DAG)** 和 **数据类型(struct)**，ATVOSS框架自动处理：
- 数据搬运 (GM ↔ UB)
- 多核并行调度
- UB内存切分
- 流水线优化

---

## 2. ATVOSS开发全流程 (6步法)

```
Step 1: OpDef定义     → op_host/*_def.cpp         (输入/输出/属性/AICore配置)
Step 2: Shape推导     → op_host/*_infershape.cpp   (输出shape计算规则)
Step 3: DAG计算图     → op_kernel/arch35/*_dag.h   (向量计算逻辑)
Step 4: Tiling切分    → op_host/arch35/*_tiling.cpp (硬件感知的数据切分)
Step 5: Kernel入口    → op_kernel/*_apt.cpp         (AscendC kernel函数)
Step 6: API注册       → op_api/*.cpp + op_graph/*_proto.h (对外接口)
```

### 文件依赖关系

```
op_host/*_def.cpp (Step 1)
    ↓ (注册算子)
op_host/*_infershape.cpp (Step 2)
    ↓ (推导shape)
op_kernel/arch35/*_dag.h (Step 3)
    ↓ (被tiling和kernel引用)
    ├── op_host/arch35/*_tiling.cpp (Step 4)
    └── op_kernel/*_apt.cpp (Step 5)
            ↓ (对外暴露)
        op_api/*.cpp (Step 6)
```

> **注**：Step 1/2/6 的 OpDef、InferShape、API 封装与注册属于通用算子开发内容，请参考其他相关技能文档。本指南重点介绍 ATVOSS 特有的 Step 3/4/5。

---

## 3. DAG计算图定义

### DAG DSL核心概念

ATVOSS DAG是**编译时**构建的类型级别计算图，使用C++模板元编程：

```
数据流:  CopyIn → [Cast] → Compute → [Cast] → CopyOut
         ↑                                      ↓
       GM输入                                 GM输出
```

### 向量操作原语 (Vec::*)

| 操作 | 用途 | 模板参数 |
|:---|:---|:---|
| `Vec::CopyIn<T>` | 从GM搬入数据到UB | T: 数据类型 |
| `Vec::CopyInBrc<T>` | 从GM搬入数据(支持广播) | T: 数据类型 |
| `Vec::CopyOut<T>` | 从UB搬出数据到GM | T: 数据类型 |
| `Vec::Cast<DST, SRC, MODE>` | 数据类型转换 | DST→SRC, MODE=0/1 |
| `Vec::Duplicate<T>` | 标量广播为向量 | T: 数据类型 |
| `Vec::LeakyRelu<T>` | LeakyRelu操作 | T: 数据类型 |
| `Vec::Mul<T>` | 逐元素乘法 | T: 数据类型 |
| `Vec::Add<T>` | 逐元素加法 | T: 数据类型 |
| `Vec::Compare<OUT, T, MODE>` | 比较操作 | MODE: 0=EQ,1=NE,2=GE,3=LE |
| `Vec::Select<MASK, T, MODE>` | 条件选择 | MODE: 选择模式 |

### 占位符 (Placeholder::*)

| 占位符 | 用途 |
|:---|:---|
| `Placeholder::In0<T>` | 第0个输入 |
| `Placeholder::In1<T>` | 第1个输入 |
| `Placeholder::Out0<T>` | 第0个输出 |
| `Placeholder::Var<T, N>` | 第N个运行时变量 |

### 示例1: LeakyRelu DAG (单输入 + 运行时变量)

```cpp
template <typename U, typename T = float>
struct LeakyReluDag {
    // 数据流: GM → CopyIn → LeakyRelu(x, negativeSlope) → CopyOut → GM
    using OpCopyInX = Bind<Vec::CopyIn<U>, Placeholder::In0<U>>;
    using OpLeakRelu = Bind<Vec::LeakyRelu<U>, OpCopyInX, Placeholder::Var<T, 0>>;
    using OpCopyOut = Bind<Vec::CopyOut<U>, Placeholder::Out0<U>, OpLeakRelu>;
    using Outputs = Elems<OpCopyOut>;
    using OpDag = DAGSch<Outputs>;
};
```

### 示例2: ReluGrad DAG (双输入 + 常量 + 比较选择)

```cpp
template <typename T>
struct ReluGradDag {
    // 计算: res = gradients * (features > 0 ? 1 : 0)
    using const_zero = MAKE_CONST(float, 0.0);
    using const_one = MAKE_CONST(float, 1.0);
    using data_zero = Bind<Vec::Duplicate<T>, const_zero>;
    using data_one = Bind<Vec::Duplicate<T>, const_one>;
    using input_x1 = Bind<Vec::CopyInBrc<T>, Placeholder::In0<T>>;   // gradients
    using input_x2 = Bind<Vec::CopyInBrc<T>, Placeholder::In1<T>>;   // features
    using compare = Bind<Vec::Compare<uint8_t, T, 3>, input_x2, data_zero>;  // features <= 0?
    using select = Bind<Vec::Select<uint8_t, T, 2>, compare, data_zero, data_one>;
    using mul = Bind<Vec::Mul<T>, input_x1, select>;                  // gradients * mask
    using OpCopyOut = Bind<Vec::CopyOut<T>, Placeholder::Out0<T>, mul>;
    using Outputs = Elems<OpCopyOut>;
    using MemCfg = MemOptCfg<MemLevel::LEVEL_2>;  // UB内存优化
    using OpDag = DAGSch<Outputs, void, MemCfg>;
};
```

### 示例3: Cast DAG (处理低精度类型)

```cpp
template <typename U, typename T = float>
struct LeakyReluCastDag {
    // fp16/bf16需要cast到fp32计算, 再cast回原类型
    using OpCopyInX = Bind<Vec::CopyIn<U>, Placeholder::In0<U>>;
    using OpCopyInXCast = Bind<Vec::Cast<T, U, 0>, OpCopyInX>;           // U→T (fp16→fp32)
    using OpLeakRelu = Bind<Vec::LeakyRelu<T>, OpCopyInXCast, Placeholder::Var<T, 0>>;
    using OpCopyOutCast = Bind<Vec::Cast<U, T, 1>, OpLeakRelu>;          // T→U (fp32→fp16)
    using OpCopyOut = Bind<Vec::CopyOut<U>, Placeholder::Out0<U>, OpCopyOutCast>;
    using Outputs = Elems<OpCopyOut>;
    using OpDag = DAGSch<Outputs>;
};
```

### DAG设计规则

1. **每个DAG必须以CopyOut结尾** - 定义数据从UB搬出到GM
2. **CopyIn/CopyInBrc选择** - 单输入用CopyIn, 多输入广播用CopyInBrc
3. **Outputs = Elems<...>** - 声明所有输出节点
4. **MemCfg可选** - 指定内存优化级别 (LEVEL_2 = UB优化)
5. **Cast对称性** - 如果入口Cast了,出口也要Cast回来
6. **CAST_MODE_RINT = 1** - 整数Cast使用舍入模式

---

### 自定义向量函数 (Custom VF)

#### 使用场景

当计算公式**复杂（超过10步）**或**包含特殊运算**时，应考虑使用自定义 VF。

**决策流程**：
```
计算公式是否超过10步？
    │
    ├─ 是 → 询问用户：是否使用自定义 VF 实现？
    │   │
    │   ├─ 是 → 使用自定义 VF（参考 FastGeluCustom）
    │   │
    │   └─ 否 → 使用 Vec::* 原语组合
    │
    └─ 否 → 使用 Vec::* 原语组合
```

#### 自定义 VF 实现模板

参考 `ops-nn/activation/fast_gelu/op_kernel/arch35/fast_gelu_dag.h`

```cpp
template <class T>
struct MyCustomOp : public Vec::ElemwiseUnaryOP<T, T> {
    __aicore__ inline MyCustomOp(LocalTensor<T>& dst, LocalTensor<T>& src, uint32_t count)
    {
#ifdef __CCE_AICORE__
        uint32_t dtypeSize = sizeof(T);
        uint32_t VL = AscendC::VECTOR_REG_WIDTH / dtypeSize;  // 向量长度
        uint16_t loopNum = CeilDivision(count, VL);            // 循环次数
        uint32_t vlSize = VL;

        // 定义常量
        T const1 = 1.0;
        T const2 = 2.0;

        __VEC_SCOPE__
        {
            __ubuf__ T* srcAddr = (__ubuf__ T*)src.GetPhyAddr();
            __ubuf__ T* dstAddr = (__ubuf__ T*)dst.GetPhyAddr();

            // 定义寄存器
            AscendC::MicroAPI::RegTensor<T, AscendC::MicroAPI::RegTraitNumOne> x;
            AscendC::MicroAPI::RegTensor<T, AscendC::MicroAPI::RegTraitNumOne> y;
            AscendC::MicroAPI::RegTensor<T, AscendC::MicroAPI::RegTraitNumOne> result;

            // 设置除法模式
            static constexpr AscendC::MicroAPI::DivSpecificMode divMode = {
                AscendC::MicroAPI::MaskMergeMode::ZEROING, true};
            AscendC::MicroAPI::MaskReg mask;

            // 主循环
            for (uint16_t loopIdx = 0; loopIdx < loopNum; loopIdx++) {
                mask = AscendC::MicroAPI::UpdateMask<T, AscendC::MicroAPI::RegTraitNumOne>(count);

                // 加载数据
                AscendC::MicroAPI::DataCopy(x, (__ubuf__ T*)(srcAddr + loopIdx * vlSize));

                // === 在这里实现你的计算逻辑 ===
                // 示例：result = x * const1 + const2
                AscendC::MicroAPI::Muls(y, x, const1, mask);
                AscendC::MicroAPI::Adds(result, y, const2, mask);

                // 写回结果
                AscendC::MicroAPI::DataCopy((__ubuf__ T*)(dstAddr + loopIdx * vlSize), result, mask);
            }
        }
#endif
    }
};
```

#### 在 DAG 中使用自定义 VF

```cpp
template <typename T>
struct MyOpDag {
    using OpCopyIn = Bind<Vec::CopyIn<T>, Placeholder::In0<T>>;
    using OpCustom = Bind<MyCustomOp<float>, OpCopyIn>;  // 使用自定义 VF

    using OpCopyOut = Bind<Vec::CopyOut<T>, Placeholder::Out0<T>, OpCustom>;
    using Outputs = Elems<OpCopyOut>;
    using OpDag = DAGSch<Outputs>;
};
```

#### MicroAPI 常用操作

| 操作 | 函数 | 说明 |
|:---|:---|:---|
| 数据加载 | `DataCopy(dst, src, mask)` | 从内存加载到寄存器 |
| 数据存储 | `DataCopy(dst, src, mask)` | 从寄存器存储到内存 |
| 加法 | `Adds(dst, src, scalar, mask)` | 向量 + 标量 |
| 乘法 | `Muls(dst, src, scalar, mask)` | 向量 * 标量 |
| 除法 | `Div<T, &mode>(dst, dividend, divisor, mask)` | 向量除法，**⚠️ 询问用户是否使用高精度** |
| 指数 | `Exp(dst, src, mask)` | e^x |
| 对数 | `Log(dst, src, mask)` | ln(x) |
| 最大值 | `Max(dst, src1, src2, mask)` | 逐元素取最大 |
| 最小值 | `Min(dst, src1, src2, mask)` | 逐元素取最小 |

#### ⚠️ Div 指令高精度模式

**使用场景**：当计算公式中包含除法运算时，**必须询问用户是否需要高精度除法**。

**决策流程**：
```
计算公式中是否包含除法？
    │
    ├─ 是 → 询问用户：是否使用高精度除法？
    │   │
    │   ├─ 是 → 使用高精度 Div 模式
    │   │   ```cpp
    │   │   static constexpr AscendC::MicroAPI::DivSpecificMode mode = {
    │   │       AscendC::MicroAPI::MaskMergeMode::ZEROING, true};  // true = 高精度
    │   │   AscendC::MicroAPI::Div<T, &mode>(dst, dividend, divisor, mask);
    │   │   ```
    │   │
    │   └─ 否 → 使用普通 Div 模式
    │       ```cpp
    │       static constexpr AscendC::MicroAPI::DivSpecificMode mode = {
    │           AscendC::MicroAPI::MaskMergeMode::ZEROING, false};  // false = 普通精度
    │       AscendC::MicroAPI::Div<T, &mode>(dst, dividend, divisor, mask);
    │       ```
    │
    └─ 否 → 不需要询问
```

**高精度 vs 普通精度对比**：

| 模式 | DivSpecificMode | 精度 | 性能 | 适用场景 |
|:---|:---|:---|:---|:---|
| 高精度 | `{ZEROING, true}` | 高 | 较慢 | 对精度要求高的计算（如激活函数、归一化） |
| 普通精度 | `{ZEROING, false}` | 普通 | 较快 | 对精度要求不高的计算 |

#### FastGeluCustom 完整参考

```cpp
template <class T>
struct FastGeluCustom : public Vec::ElemwiseUnaryOP<T, T> {
    __aicore__ inline FastGeluCustom(LocalTensor<T>& dst, LocalTensor<T>& src, uint32_t count)
    {
#ifdef __CCE_AICORE__
        uint32_t dtypeSize = sizeof(T);
        uint32_t VL = AscendC::VECTOR_REG_WIDTH / dtypeSize;
        uint16_t loopNum = CeilDivision(count, VL);
        uint32_t vlSize = VL;
        T value1 = -1.702;
        T value2 = 1.0;

        __VEC_SCOPE__
        {
            __ubuf__ T* srcAddr = (__ubuf__ T*)src.GetPhyAddr();
            __ubuf__ T* dstAddr = (__ubuf__ T*)dst.GetPhyAddr();

            AscendC::MicroAPI::RegTensor<T, AscendC::MicroAPI::RegTraitNumOne> x;
            AscendC::MicroAPI::RegTensor<T, AscendC::MicroAPI::RegTraitNumOne> denominator;
            AscendC::MicroAPI::RegTensor<T, AscendC::MicroAPI::RegTraitNumOne> result;
            static constexpr AscendC::MicroAPI::DivSpecificMode mode = {
                AscendC::MicroAPI::MaskMergeMode::ZEROING, true};
            AscendC::MicroAPI::MaskReg mask;

            for (uint16_t loopIdx = 0; loopIdx < loopNum; loopIdx++) {
                mask = AscendC::MicroAPI::UpdateMask<T, AscendC::MicroAPI::RegTraitNumOne>(count);
                AscendC::MicroAPI::DataCopy(x, (__ubuf__ T*)(srcAddr + loopIdx * vlSize));
                AscendC::MicroAPI::Muls(denominator, x, value1, mask);
                AscendC::MicroAPI::Exp(denominator, denominator, mask);
                AscendC::MicroAPI::Adds(denominator, denominator, value2, mask);
                // result = x / (Exp(-1.702 * x) + 1)
                AscendC::MicroAPI::Div<T, &mode>(result, x, denominator, mask);
                AscendC::MicroAPI::DataCopy((__ubuf__ T*)(dstAddr + loopIdx * vlSize), result, mask);
            }
        }
#endif
    }
};
```

#### 自定义 VF 注意事项

1. **继承基类**：根据输入个数选择基类（参考 `atvoss/util/vec.h`）
   - 1个输入：`Vec::ElemwiseUnaryOP<R, T>`
   - 2个输入：`Vec::ElemwiseBinaryOP<R, T1, T2>`
   - 3个输入：`Vec::ElemwiseTernaryOP<R, T1, T2, T3>`
   - 4个输入：`Vec::ElemwiseQuaternaryOP<R, T1, T2, T3, T4>`
   - 5个输入：`Vec::ElemwiseQuinaryOP<R, T1, T2, T3, T4, T5>`
   - 6个输入：`Vec::Elemwise6OP<R, T1, T2, T3, T4, T5, T6>`
   - 7个输入：`Vec::Elemwise7OP<R, T1, T2, T3, T4, T5, T6, T7>`
   - 8个输入：`Vec::Elemwise8OP<R, T1, T2, T3, T4, T5, T6, T7, T8>`
   - 9个输入：`Vec::Elemwise9OP<R, T1, T2, T3, T4, T5, T6, T7, T8, T9>`
   - 10个输入：`Vec::Elemwise10OP<R, T1, T2, T3, T4, T5, T6, T7, T8, T9, T10>`
   - 11个输入：`Vec::Elemwise11OP<R, T1, T2, T3, T4, T5, T6, T7, T8, T9, T10, T11>`
2. **宏保护**：所有代码必须在 `#ifdef __CCE_AICORE__` 内
3. **向量作用域**：使用 `__VEC_SCOPE__` 包裹核心代码
4. **Mask 更新**：每次循环都要更新 mask
5. **数据类型**：自定义 VF函数内部通常使用 float 计算，外部通过 Cast 处理 dtype
6. **性能考虑**：自定义 VF 适合复杂公式，简单公式仍建议使用 Vec::* 原语
7. **⚠️ Div 指令**：如果使用除法，**必须询问用户是否需要高精度除法**，参考上方"Div 指令高精度模式"章节

---

## 4. Tiling切分策略

### Tiling的核心职责

```
输入Tensor Shape → Tiling → 每个核处理的数据块大小 + 调度模式(schMode)
```

### Elewise模式 Tiling (LeakyRelu)

```cpp
#include "atvoss/elewise/elewise_tiling.h"

ge::graphStatus MyOpTiling::RunTiling()
{
    ElewiseBaseTiling eleBaseTiling(tilingContext);   // 创建elewise切分器
    tiling = tilingContext->GetTilingData<MyOpTilingData>();  // 获取tiling数据缓冲区

    // 1. 获取数据类型
    auto outputDesc = tilingContext->GetOutputDesc(0);
    auto outputDtype = outputDesc->GetDataType();

    // 2. 根据dtype选择DAG, 执行切分
    if (outputDtype == ge::DT_FLOAT16) {
        eleBaseTiling.DoTiling<MyCastDag<half>::OpDag>(tiling->baseTiling);
        dType = TPL_FP16;
    } else if (outputDtype == ge::DT_FLOAT) {
        eleBaseTiling.DoTiling<MyDag<float>::OpDag>(tiling->baseTiling);
        dType = TPL_FP32;
    }

    // 3. 设置自定义tiling参数
    tiling->customParam = someValue;

    // 4. 设置tiling key和blockDim
    tilingContext->SetTilingKey(GET_TPL_TILING_KEY(schMode, dType));
    tilingContext->SetBlockDim(tiling->baseTiling.blockNum);
    return ge::GRAPH_SUCCESS;
}
```

### Broadcast模式 Tiling (ReluGrad)

```cpp
#include "atvoss/broadcast/broadcast_tiling.h"

ge::graphStatus ReluGradTiling::DoOpTiling()
{
    auto inputDtype = context_->GetInputDesc(0)->GetDataType();

    if (inputDtype == ge::DT_FLOAT16) {
        BroadcastBaseTiling<ReluGradDag<half>::OpDag> brcBaseTiling(context_);
        brcBaseTiling.DoTiling();
        tilingKey = GET_TPL_TILING_KEY(brcBaseTiling.GetSchMode(), RELU_GRAD_TPL_FP16);
    }
    // ... 其他dtype
    return ge::GRAPH_SUCCESS;
}
```

### TilingData结构体

```cpp
// 基于elewise (有自定义参数)
struct MyOpTilingData {
    EleBaseTilingData baseTiling;  // ATVOSS基础切分数据 (blockNum, scheMode等)
    float customParam;             // 自定义运行时参数
};

// 基于broadcast (无自定义参数, 直接用BroadcastCompileInfo)
// 不需要自定义TilingData, 框架自动处理
```

---

## 5. Kernel入口实现

### Kernel入口模板

```cpp
#include "kernel_operator.h"
#include "arch35/my_op_dag.h"
#include "arch35/my_op_struct.h"
#include "atvoss/elewise/elewise_sch.h"      // 单输入
// 或 #include "atvoss/broadcast/broadcast_sch.h"  // 多输入

template <uint64_t schMode, uint64_t dType>
__global__ __aicore__ void my_op(GM_ADDR input, GM_ADDR output, GM_ADDR workspace, GM_ADDR tiling)
{
    KERNEL_TASK_TYPE_DEFAULT(KERNEL_TYPE_AIV_ONLY);

    // === Elewise模式 (需要从tiling获取运行时参数) ===
    REGISTER_TILING_DEFAULT(MyOpTilingData);
    GET_TILING_DATA_WITH_STRUCT(MyOpTilingData, tilingData, tiling);
    TPipe pipe;

    if constexpr (dType == TPL_FP32) {
        ElementwiseSch<schMode, MyDag<float>::OpDag> sch(&(tilingData.baseTiling), &pipe);
        sch.template SetVar<float, 0>(tilingData.customParam);  // 传递运行时参数
        sch.Init(input, output);
        sch.Process();
    }

    // === Broadcast模式 (无自定义参数) ===
    // using OpDag = ReluGradDag<DTYPE_GRADIENTS>::OpDag;
    // BroadcastSch<schMode, OpDag> sch(tiling);
    // sch.Process(input0, input1, output);
}
```

### Elewise vs Broadcast Kernel对比

| 特性 | ElementwiseSch | BroadcastSch |
|:---|:---|:---|
| 输入个数 | 1 | 2+ |
| TilingData | 需要自定义struct | 框架自动处理 |
| 运行时参数 | `SetVar<T, N>(value)` | 通过DAG常量 |
| 初始化 | `Init(in, out)` | 构造时传tiling |
| 处理 | `Process()` | `Process(in0, in1, out)` |
| pipe | 需要创建TPipe | 不需要 |

---

## 6. 模板参数与tiling key机制

### 设计原理

ATVOSS使用 **tiling key** 在编译时确定kernel实例化组合，避免运行时分支：

```
tiling key = encode(schMode, dType)
            ↓
编译时生成所有组合的kernel实例:
  kernel<schMode=0, dType=FP16>
  kernel<schMode=0, dType=BF16>
  kernel<schMode=0, dType=FP32>
  kernel<schMode=1, dType=FP16>
  ...
            ↓
运行时通过tiling key直接dispatch到对应实例
```

### struct.h 模板

```cpp
#include "ascendc/host_api/tiling/template_argument.h"

namespace MyOpNs {
    // 数据类型 tiling key 常量
    #define MY_OP_TPL_FP16 1
    #define MY_OP_TPL_BF16 2
    #define MY_OP_TPL_FP32 3

    // 调度模式
    #define MY_OP_TPL_SCH_MODE_0 0
    #define MY_OP_TPL_SCH_MODE_1 1

    // 声明: schMode × dType 的所有组合
    ASCENDC_TPL_ARGS_DECL(MyOp,
        ASCENDC_TPL_UINT_DECL(schMode, 1, ASCENDC_TPL_UI_LIST, MY_OP_TPL_SCH_MODE_0, MY_OP_TPL_SCH_MODE_1),
        ASCENDC_TPL_DTYPE_DECL(dType, MY_OP_TPL_FP16, MY_OP_TPL_BF16, MY_OP_TPL_FP32)
    );

    // 选择: 运行时根据key选择实例
    ASCENDC_TPL_SEL(
        ASCENDC_TPL_ARGS_SEL(
            ASCENDC_TPL_UINT_SEL(schMode, ASCENDC_TPL_UI_LIST, MY_OP_TPL_SCH_MODE_0, MY_OP_TPL_SCH_MODE_1),
            ASCENDC_TPL_DTYPE_SEL(dType, MY_OP_TPL_FP16, MY_OP_TPL_BF16, MY_OP_TPL_FP32)
        )
    );
}
```

### tiling key计算

```cpp
// Host端 (tiling.cpp):
uint64_t tilingKey = GET_TPL_TILING_KEY(schMode, dType);
context->SetTilingKey(tilingKey);

// Device端 (apt.cpp):
// 模板参数 schMode 和 dType 在编译时已确定
template <uint64_t schMode, uint64_t dType>
__global__ __aicore__ void my_op(...) { ... }
```

---

## 7. Elewise vs Broadcast模式选择

### 决策树

```
算子有几个输入?
├── 1个输入 → Elewise模式
│   ├── InferShape4Elewise
│   ├── ElewiseBaseTiling
│   ├── ElementwiseSch
│   └── Vec::CopyIn
│
└── 2+个输入 → Broadcast模式
    ├── InferShape4Broadcast
    ├── BroadcastBaseTiling
    ├── BroadcastSch
    └── Vec::CopyInBrc
```

### 对比表

| 维度 | Elewise | Broadcast |
|:---|:---|:---|
| 典型算子 | LeakyRelu, Relu, Sigmoid | ReluGrad, Add, Mul |
| InferShape | `InferShape4Elewise` | `InferShape4Broadcast` |
| Tiling类 | `ElewiseBaseTiling` | `BroadcastBaseTiling<OpDag>` |
| Scheduler | `ElementwiseSch` | `BroadcastSch` |
| TilingData | 自定义struct(含EleBaseTilingData) | 框架内置(BroadcastCompileInfo) |
| CompileInfo | 自定义struct | `BroadcastCompileInfo` |
| Tiling基类 | 自定义类 | `TilingBaseClass` |
| CopyIn | `Vec::CopyIn<T>` | `Vec::CopyInBrc<T>` |
| 运行时参数 | `SetVar<T, N>(val)` | DAG常量 `MAKE_CONST` |
| 内存管理 | `TPipe pipe` (手动) | 自动 |
| Kernel调用 | `Init() + Process()` | `Process(in0, in1, out)` |

---

## 8. 完整文件清单模板

```
activation/my_op/
├── CMakeLists.txt                              # 构建配置
├── README.md                                   # 算子文档
├── op_graph/
│   ├── fusion_pass/.gitkeep
│   └── my_op_proto.h                          # GE IR注册
├── op_host/
│   ├── my_op_def.cpp                          # 算子定义
│   ├── my_op_infershape.cpp                   # Shape推导
│   ├── op_api/
│   │   └── my_op.h                            # Host端API头文件
│   ├── arch35/
│   │   ├── my_op_tiling_arch35.h              # Tiling头文件
│   │   └── my_op_tiling_arch35.cpp            # Tiling实现
│   └── config/
│       └── ascend950/
│           ├── my_op_binary.json              # 二进制kernel配置
│           └── my_op_simplified_key.ini       # 简化key配置
├── op_kernel/
│   ├── my_op_apt.cpp                          # AscendC kernel入口
│   └── arch35/
│       ├── my_op_dag.h                        # 计算DAG定义
│       ├── my_op_struct.h                     # 模板参数定义
│       └── my_op_tilingdata.h                 # TilingData结构体 (elewise模式)
├── op_api/
│   ├── my_op.h                                # Level0 API头文件
│   └── my_op.cpp                              # Level0 API实现
├── examples/
│   └── test_geir_my_op.cpp                    # 图模式示例
└── tests/
    ├── CMakeLists.txt
    └── ut/
        ├── CMakeLists.txt
        └── op_host/
            ├── CMakeLists.txt
            ├── test_my_op_infershape.cpp       # InferShape UT
            └── arch35/
                └── test_my_op_tiling.cpp       # Tiling UT
```

### CMakeLists.txt模板

```cmake
set(SUPPORT_COMPUTE_UNIT "ascend950")
set(SUPPORT_TILING_DIR "arch35")
add_modules_sources(
    HOSTNAME ${OPHOST_NAME} MODE PRIVATE
    DIR ${CMAKE_CURRENT_SOURCE_DIR}
    OPTYPE my_op
    ACLNNTYPE aclnn_exclude
    COMPUTE_UNIT ${SUPPORT_COMPUTE_UNIT}
    TILING_DIR ${SUPPORT_TILING_DIR}
    DISABLE_IN_OPP TRUE
)
```

---

## 9. ATVOSS特有问题排查

| 问题 | 原因 | 解决 |
|:---|:---|:---|
| Tiling返回GRAPH_FAILED | dtype不在支持列表中 | 检查DoOpTiling中的if-else分支 |
| Kernel编译失败 | struct.h中模板参数不匹配 | 确保DECL和SEL中的值列表一致 |
| 运行时结果全0 | DAG中CopyOut未正确连接 | 检查DAG数据流是否完整 |
| Cast精度丢失 | CAST_MODE设置错误 | 整数用CAST_MODE_RINT=1 |
| tiling key不匹配 | struct和tiling中的key值不一致 | 确保#define值在两处一致 |
| 多核结果异常 | blockDim设置不正确 | 检查SetBlockDim(baseTiling.blockNum) |
| UB溢出 | DAG节点过多 | 添加MemCfg优化或减少中间变量 |
| 属性获取为空 | Attr索引错误 | 确认GetAttrPointer的索引与def中Attr顺序一致 |
| 广播shape错误 | 未使用Broadcast InferShape | 双输入应用InferShape4Broadcast |

---

## 快速开发Checklist

- [ ] **Step 1**: 创建目录结构 (参考第8节模板)
- [ ] **Step 2**: 编写 `*_def.cpp` - 定义输入/输出/属性/A
- [ ] **Step 3**: 编写 `*_infershape.cpp` - 选择Elewise或Broadcast
- [ ] **Step 4**: 编写 `*_dag.h` - 定义计算DAG (先fp32版本)
- [ ] **Step 5**: 编写 `*_dag.h` - 添加Cast版本 (fp16/bf16)
- [ ] **Step 6**: 编写 `*_struct.h` - 定义模板参数和tiling key
- [ ] **Step 7**: 编写 `*_tilingdata.h` - 定义TilingData结构体 (elewise模式)
- [ ] **Step 8**: 编写 `*_tiling_arch35.cpp` - 实现切分策略
- [ ] **Step 9**: 编写 `*_apt.cpp` - 实现kernel入口
- [ ] **Step 10**: 编写 `*_proto.h` - GE图引擎注册
- [ ] **Step 11**: 编写 `op_api/*.cpp` - Level0 API
- [ ] **Step 12**: 配置 `*_binary.json` + `*_simplified_key.ini`
- [ ] **Step 13**: 编写 `CMakeLists.txt`
- [ ] **Step 14**: 编写测试 (参考 ascendc-ut-develop skill)
- [ ] **Step 15**: 编写 README.md
