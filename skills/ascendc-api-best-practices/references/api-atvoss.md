# ATVOSS算子开发Skills指南

> 基于ReluGrad/LeakyRelu算子开发实践总结的ATVOSS框架算子开发技能指南

## 目录

- [1. ATVOSS框架概述](#1-atvoss框架概述)
- [2. 算子开发全流程 (6步法)](#2-算子开发全流程-6步法)
- [3. Skill 1: 算子定义 (OpDef)](#3-skill-1-算子定义-opdef)
- [4. Skill 2: Shape推导 (InferShape)](#4-skill-2-shape推导-infershape)
- [5. Skill 3: 计算图定义 (DAG)](#5-skill-3-计算图定义-dag)
- [6. Skill 4: 切分策略 (Tiling)](#6-skill-4-切分策略-tiling)
- [7. Skill 5: Kernel实现 (AscendC)](#7-skill-5-kernel实现-ascendc)
- [8. Skill 6: API封装与注册](#8-skill-6-api封装与注册)
- [9. 模板参数与tiling key机制](#9-模板参数与tiling-key机制)
- [10. Elewise vs Broadcast模式选择](#10-elewise-vs-broadcast模式选择)
- [11. 数据类型处理策略](#11-数据类型处理策略)
- [12. 测试开发规范](#12-测试开发规范)
- [13. 完整文件清单模板](#13-完整文件清单模板)
- [14. 常见问题排查](#14-常见问题排查)

---

## 1. ATVOSS框架概述

ATVOSS (Ascend Tensor Vector Operation Scheduling System) 是昇腾AscendC算子开发的核心框架，提供了：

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

## 2. 算子开发全流程 (6步法)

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

---

## 3. Skill 1: 算子定义 (OpDef)

### 核心模式

```cpp
#include "register/op_def_registry.h"

namespace ops {
class MyOp : public OpDef {
public:
    explicit MyOp(const char *name) : OpDef(name)
    {
        // 1. 定义输入
        this->Input("input_name")
            .ParamType(REQUIRED)                              // REQUIRED/OPTIONAL
            .DataType({ge::DT_BF16, ge::DT_FLOAT16, ge::DT_FLOAT})  // 支持的数据类型
            .Format({ge::FORMAT_ND, ge::FORMAT_ND, ge::FORMAT_ND});  // 数据格式

        // 2. 定义输出
        this->Output("output_name")
            .ParamType(REQUIRED)
            .DataType({ge::DT_BF16, ge::DT_FLOAT16, ge::DT_FLOAT})
            .Format({ge::FORMAT_ND, ge::FORMAT_ND, ge::FORMAT_ND});

        // 3. 定义属性 (可选)
        this->Attr("attr_name").AttrType(OPTIONAL).Float(default_value);

        // 4. AICore配置
        OpAICoreConfig aicoreConfig;
        aicoreConfig.DynamicCompileStaticFlag(true)    // 动态编译静态化
            .DynamicFormatFlag(false)                   // 不支持动态Format
            .DynamicRankSupportFlag(true)               // 支持动态Rank
            .DynamicShapeSupportFlag(true)              // 支持动态Shape
            .NeedCheckSupportFlag(false)                // 不需要检查支持
            .PrecisionReduceFlag(true)                  // 允许精度降低
            .ExtendCfgInfo("opFile.value", "my_op_apt"); // kernel文件名
        this->AICore().AddConfig("ascend950", aicoreConfig);
    }
};
OP_ADD(MyOp);  // 注册算子
}  // namespace ops
```

### 关键点

| 要素 | 说明 | 示例 |
|:---|:---|:---|
| DataType列表 | 输入输出的dtype一一对应 | `{DT_BF16, DT_FLOAT16}` 表示两种组合 |
| Format列表 | 与DataType列表等长 | 通常全部为 `FORMAT_ND` |
| opFile.value | 指向kernel入口文件名(无后缀) | `"leaky_relu_apt"` |
| AddConfig | 支持的芯片类型 | `"ascend950"`, `"mc62cm12a"` |

---

## 4. Skill 2: Shape推导 (InferShape)

### 单输入逐元素算子 (LeakyRelu模式)

```cpp
#include "register/op_impl_registry.h"
#include "infershape_elewise_util.h"

namespace ops {
// 输出shape = 输入shape (最简单的case)
IMPL_OP_INFERSHAPE(LeakyRelu).InferShape(Ops::Base::InferShape4Elewise);
}
```

### 双输入广播算子 (ReluGrad模式)

```cpp
#include "infershape_broadcast_util.h"
#include "register/op_impl_registry.h"

namespace ops {
// 输出shape = broadcast(input0_shape, input1_shape)
IMPL_OP_INFERSHAPE(ReluGrad).InferShape(Ops::Base::InferShape4Broadcast);
}
```

### 选择规则

| 算子类型 | InferShape函数 | 典型算子 |
|:---|:---|:---|
| 单输入逐元素 | `InferShape4Elewise` | LeakyRelu, Relu, Sigmoid, Abs |
| 双输入广播 | `InferShape4Broadcast` | ReluGrad, Add, Mul, Sub |
| 自定义 | 手写推导逻辑 | Conv, Matmul, Concat |

---

## 5. Skill 3: 计算图定义 (DAG)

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

## 6. Skill 4: 切分策略 (Tiling)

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

### CompileInfo和TilingPrepare

```cpp
// 编译时信息 (平台硬件参数)
struct MyCompileInfo {
    uint64_t coreNum = 0;
    uint64_t ubSize = 0;
};

// TilingPrepare: 在编译阶段获取平台信息
ge::graphStatus TilingPrepare(gert::TilingParseContext* context)
{
    auto compileInfo = context->GetCompiledInfo<MyCompileInfo>();
    auto platform = platform_ascendc::PlatformAscendC(context->GetPlatformInfo());
    compileInfo->coreNum = platform.GetCoreNumAiv();
    platform.GetCoreMemSize(platform_ascendc::CoreMemType::UB, compileInfo->ubSize);
    return ge::GRAPH_SUCCESS;
}

// 注册
IMPL_OP_OPTILING(MyOp)
    .Tiling(TilingFunc)
    .TilingParse<MyCompileInfo>(TilingPrepare);
```

---

## 7. Skill 5: Kernel实现 (AscendC)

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

## 8. Skill 6: API封装与注册

### GE图引擎注册 (Proto)

```cpp
#include "graph/operator_reg.h"

namespace ge {
REG_OP(MyOp)
    .INPUT(x, TensorType({DT_FLOAT16, DT_BF16, DT_FLOAT}))
    .OUTPUT(y, TensorType({DT_FLOAT16, DT_BF16, DT_FLOAT}))
    .ATTR(my_attr, Float, 0.0)       // 可选属性
    .OP_END_FACTORY_REG(MyOp)
}
```

### Level0 API

```cpp
#include "opdev/op_executor.h"

namespace l0op {
OP_TYPE_REGISTER(MyOp);

const aclTensor *MyOp(const aclTensor *self, float myAttr, aclOpExecutor *executor)
{
    L0_DFX(MyOp, self);
    auto out = executor->AllocTensor(self->GetViewShape(), self->GetDataType());
    auto ret = ADD_TO_LAUNCHER_LIST_AICORE(MyOp,
                                            OP_INPUT(self),
                                            OP_OUTPUT(out),
                                            OP_ATTR(myAttr));
    OP_CHECK_ADD_TO_LAUNCHER_LIST_AICORE(ret != ACLNN_SUCCESS, return nullptr, "failed.");
    return out;
}
}
```

---

## 9. 模板参数与tiling key机制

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

## 10. Elewise vs Broadcast模式选择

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

## 11. 数据类型处理策略

### 策略1: 直接计算 (fp32)

```
GM(fp32) → CopyIn → Compute → CopyOut → GM(fp32)
```

### 策略2: Cast计算 (fp16/bf16)

```
GM(fp16) → CopyIn → Cast(fp16→fp32) → Compute(fp32) → Cast(fp32→fp16) → CopyOut → GM(fp16)
```

### 策略3: INT类型特殊处理 (int8/uint8)

```
GM(int8) → CopyIn → Cast(int8→half) → Compute(half) → Cast(half→int8, RINT) → CopyOut → GM(int8)
```

### DAG选择模式

```cpp
// Tiling端: 根据dtype选择DAG
if (dtype == DT_FLOAT16)
    DoTiling<CastDag<half>::OpDag>(...);
else if (dtype == DT_FLOAT)
    DoTiling<Dag<float>::OpDag>(...);

// Kernel端: constexpr分支 (编译时确定)
if constexpr (dType == TPL_FP16)
    ElementwiseSch<schMode, CastDag<half>::OpDag> ...
else if constexpr (dType == TPL_FP32)
    ElementwiseSch<schMode, Dag<float>::OpDag> ...
```

---

## 12. 测试开发规范

### InferShape测试

```cpp
TEST_F(MyOpTest, infershape_basic) {
    auto inferShapeFunc = gert::OpImplRegistry::GetInstance().GetOpImpl("MyOp")->infer_shape;
    gert::StorageShape x_shape = {{16, 32}, {16, 32}};
    gert::StorageShape y_shape = {{}, {}};

    auto holder = gert::InferShapeContextFaker()
                      .NodeIoNum(1, 1)
                      .IrInstanceNum({1})
                      .InputShapes({&x_shape})
                      .OutputShapes({&y_shape})
                      .NodeInputTd(0, ge::DT_FLOAT, ge::FORMAT_ND, ge::FORMAT_ND)
                      .NodeOutputTd(0, ge::DT_FLOAT, ge::FORMAT_ND, ge::FORMAT_ND)
                      .Build();

    ASSERT_EQ(inferShapeFunc(holder.GetContext<gert::InferShapeContext>()), ge::GRAPH_SUCCESS);
}
```

### Tiling测试

```cpp
TEST_F(MyOpTest, tiling_unsupported_dtype) {
    // 测试不支持的dtype应返回失败
    // 配置DT_INT32作为输入, 应返回ge::GRAPH_FAILED
}

TEST_F(MyOpTest, tiling_fp16) {
    // 测试FP16 tiling计算
    // 验证tiling key和block dim
}
```

### 测试覆盖要求

- [ ] 每种支持的dtype至少一个tiling用例
- [ ] 不支持的dtype返回GRAPH_FAILED
- [ ] 空输入/null指针返回GRAPH_FAILED
- [ ] 各种shape (1D, 2D, 高维, 大shape)
- [ ] InferShape基本正确性

---

## 13. 完整文件清单模板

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

## 14. 常见问题排查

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

- [ ] **Step 1**: 创建目录结构 (参考第13节模板)
- [ ] **Step 2**: 编写 `*_def.cpp` - 定义输入/输出/属性/AICore配置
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
- [ ] **Step 14**: 编写测试 (InferShape UT + Tiling UT)
- [ ] **Step 15**: 编写 README.md
