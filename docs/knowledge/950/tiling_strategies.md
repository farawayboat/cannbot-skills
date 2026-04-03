<!-- @file: tiling_strategies.md
     @topic: tiling, elementwise, broadcast, framework
     @agents: master_agent
     @platform: ascend950 -->
# Tiling 策略指南

> 本文档覆盖 **ElewiseBaseTiling** 和 **BroadcastBaseTiling** 两类框架 tiling。
> 其他 tiling 模式请参考：
> - Reduction: `tiling_pattern_reduction.md`
> - Normalization: `tiling_pattern_norm.md`
> - Index/Scatter: `tiling_pattern_index.md`
> - Interpolation: `tiling_pattern_interpolation.md`
> - Loss: `tiling_pattern_loss.md`
> - 通用检查清单: `tiling_checklist.md`

本文档描述 Ascend C 算子中的 Tiling（数据分片）策略，帮助 AI 生成正确的 Tiling 代码。

<!-- @keywords: Tiling, UB, 数据分片, 多核并行, TilingPrepare, coreNum, ubSize, blockDim, tileLength -->
## 1. Tiling 概述

### 1.1 为什么需要 Tiling

- AI Core 的 UB（Unified Buffer）容量有限（192KB~256KB，因芯片而异，详见 `hardware_spec.md` 第 3 节）
- 输入 Tensor 可能远大于 UB，无法一次加载
- 需要将数据切分为多个 tile，分批搬入 UB 计算后搬出
- 同时需要利用多个 AI Core 并行处理

### 1.2 Tiling 的两阶段

| 阶段 | 执行位置 | 函数 | 说明 |
|------|---------|------|------|
| TilingPrepare | 编译期 | `TilingPrepareForXxx()` | 获取平台信息（核数、UB 大小） |
| Tiling | 运行期 | `TilingForXxx()` | 根据实际 shape/dtype 计算分片策略 |

### 1.3 关键参数

| 参数 | 说明 |
|------|------|
| `coreNum` | 可用核数（推荐用 `GetCoreNum()` 获取，自动适配耦合/分离模式；详见 `hardware_spec.md` 第 2 节） |
| `ubSize` | 每个核的 UB 大小（字节，由 `GetCoreMemSize()` 获取） |

> **注意**：分离模式下 `GetCoreNum()` 返回 Vector Core 数，耦合模式返回 AI Core 数。如需精确区分，可用 `GetCoreNumAiv()` / `GetCoreNumAic()`。
| `blockDim` | 实际使用的核数（由 Tiling 计算后通过 `SetBlockDim()` 设置） |
| `totalLength` | 需要处理的总元素数 |
| `tileNum` | 每个核处理的 tile 数 |
| `tileLength` | 每个 tile 的元素数 |

<!-- @keywords: ElewiseBaseTiling, DoTiling, EleBaseTilingData, TilingKey, bf16, 手写tiling, regbase, 均分策略 -->
## 2. Elementwise Tiling

### 2.1 原理

Elementwise 算子（如 abs, relu, exp）的特点：
- 输入输出 shape 相同
- 每个元素独立计算
- 最适合简单均分策略

### 2.2 使用框架 Tiling

当前代码库的主流方式是使用 `ElewiseBaseTiling` 框架：

```cpp
ge::graphStatus XxxTiling::RunTiling()
{
    // 创建 elementwise tiling 实例
    ElewiseBaseTiling elewiseBaseTiling(tilingContext);

    // 获取 tiling 数据指针
    tiling = tilingContext->GetTilingData<XxxTilingData>();

    // 调用框架 tiling —— 自动计算分片策略
    ge::graphStatus res = elewiseBaseTiling.DoTiling(tiling->baseTiling);

    // 设置 workspace、TilingKey、BlockDim
    SetTilingData();
    return res;
}
```

**框架自动处理的事项：**
- 自动计算 blockDim 和 tile 大小
- 自动计算每个核的 tile 数和 tile 大小
- 自动处理尾块（最后一个核可能处理较少数据）

### 2.3 TilingData 结构

```cpp
struct XxxTilingData {
    EleBaseTilingData baseTiling;  // 框架计算的基础参数
    // 自定义字段（如属性值）
    float alpha;
};
```

`EleBaseTilingData` 包含的关键字段（由框架自动填充）：
- `blockNum`: 使用的核数
- `totalLength`: 总元素数
- 其他内部字段（tile 大小、循环次数等）

### 2.4 TilingKey 选择

常见的 TilingKey 设计模式：

```cpp
// 按 dtype 分 key（最常见）
constexpr uint64_t TILING_KEY_BF16 = 101;   // BF16 特殊处理路径
constexpr uint64_t TILING_KEY_OTHER = 102;   // 其他 dtype 通用路径

ge::graphStatus SetTilingData() {
    if (outputDtype == ge::DT_BF16) {
        tilingContext->SetTilingKey(TILING_KEY_BF16);
    } else {
        tilingContext->SetTilingKey(TILING_KEY_OTHER);
    }
    tilingContext->SetBlockDim(tiling->baseTiling.blockNum);
    return ge::GRAPH_SUCCESS;
}
```

### 2.5 手写 Elementwise Tiling（不使用 ElewiseBaseTiling）

当 `kernel_mode == "regbase"` 时，不使用 DAG 框架的 `ElewiseBaseTiling`，而是手写 tiling 逻辑。

**适用场景**：纯 regbase elementwise 算子（如 celu_v2, elu, segsum）

**TilingData 定义**：使用 `BEGIN_TILING_DATA_DEF` 宏（而非 `EleBaseTilingData baseTiling`）：

```cpp
// op_kernel/<op_name>_struct.h
BEGIN_TILING_DATA_DEF({ClassName}TilingData)
    TILING_DATA_FIELD_DEF(uint32_t, totalLength);
    TILING_DATA_FIELD_DEF(uint32_t, tileLength);
    TILING_DATA_FIELD_DEF(uint32_t, blockNum);
    TILING_DATA_FIELD_DEF(uint32_t, loopCount);
    TILING_DATA_FIELD_DEF(uint32_t, tailLength);
END_TILING_DATA_DEF;
```

**Tiling 计算要点**：
1. 获取平台核数和 UB 大小：`platform.GetCoreNumAiv()`, `platform.GetCoreMemSize()`
2. 计算总元素数并均分到多核
3. 每核内按 UB 容量（考虑双 buffer + 输入输出）分片
4. 对齐到 32 字节边界
5. 使用 `context->SetTilingKey()` 和 `context->SetBlockDim()` 设置

**与 ElewiseBaseTiling 的关键差异**：
- 不需要 `#include "atvoss/elewise/elewise_tiling.h"`
- 不需要 `#include "atvoss/elewise/elewise_base_struct.h"`
- _apt.cpp 不需要 `#include "atvoss/elewise/elewise_sch.h"`
- Kernel 入口直接调用 Regbase 类，不使用 `ElementwiseSch`

详细模板参见 `${PLATFORM_DIR}/regbase/tiling_manual.md`。

<!-- @keywords: BroadcastBaseTiling, schMode, GET_TPL_TILING_KEY, mixed dtype, REGISTER_OPS_TILING_TEMPLATE, broadcast -->
## 3. Broadcast Tiling

### 3.1 原理

Broadcast 算子（如 add, sub, mul）的特点：
- 两个输入的 shape 可能不同
- 需要按 NumPy 广播规则进行扩展
- 有多种调度模式（schMode）

### 3.2 使用框架 Tiling

```cpp
ge::graphStatus AddTiling::DoOpTiling()
{
    // 获取输入 dtype
    ge::DataType input0Dtype = context_->GetInputDesc(0)->GetDataType();
    ge::DataType input1Dtype = context_->GetInputDesc(1)->GetDataType();
    ge::DataType outputDtype = context_->GetOutputDesc(0)->GetDataType();

    ge::graphStatus ret;
    // 根据 dtype 选择不同的 tiling 参数
    BroadcastBaseTiling brcTiling(context_);
    ret = brcTiling.DoTiling();
    tilingKey = GET_TPL_TILING_KEY(brcTiling.GetSchMode());

    return ret;
}
```

### 3.3 SchMode 和 TilingKey

Broadcast 的 TilingKey 编码了调度模式（schMode），由框架根据输入 shape 的广播情况自动确定：

```cpp
// 获取框架计算的调度模式
uint64_t schMode = brcTiling.GetSchMode();

// 转换为 TilingKey
tilingKey = GET_TPL_TILING_KEY(schMode);
```

Kernel 端通过模板参数接收 schMode：

```cpp
template <uint64_t schMode>
__global__ __aicore__ void add(GM_ADDR x1, GM_ADDR x2, GM_ADDR y,
                               GM_ADDR workspace, GM_ADDR tiling)
{
    // 根据 schMode 和 TilingKey 分发到对应的 kernel 实现
    AddRegbase<DTYPE_X1> op;
    op.Init(x1, x2, y, tiling);
    op.Process();
}
```

### 3.4 Mixed Dtype 处理

某些二元算子支持混合精度输入：

```cpp
bool IsMixedDtype(ge::DataType dtype0, ge::DataType dtype1) {
    return (dtype0 == ge::DT_FLOAT16 && dtype1 == ge::DT_FLOAT) ||
           (dtype0 == ge::DT_FLOAT && dtype1 == ge::DT_FLOAT16) ||
           (dtype0 == ge::DT_BF16 && dtype1 == ge::DT_FLOAT) ||
           (dtype0 == ge::DT_FLOAT && dtype1 == ge::DT_BF16);
}

// Mixed dtype 时输出必须是 FP32
if (isMixedDtype && outputDtype != ge::DT_FLOAT) {
    OP_LOGE(..., "output must be fp32 for mixed dtype");
    return ge::GRAPH_FAILED;
}
```

### 3.5 Broadcast Tiling 注册

Broadcast 算子使用 Tiling 模板注册机制：

```cpp
// 在 tiling .cpp 末尾
IMPL_OP_OPTILING(OpName)
    .Tiling(TilingForXxx)
    .TilingParse<CompileInfo>(TilingPrepareForXxx);

// 注册 tiling 模板（broadcast 特有）
REGISTER_OPS_TILING_TEMPLATE(OpName, XxxTiling, PRIORITY);
```

其中 `XxxTiling` 类需要实现以下方法：

```cpp
class XxxTiling {
public:
    ge::graphStatus GetShapeAttrsInfo();   // 获取 shape/属性
    bool IsCapable();                       // 判断是否可处理
    ge::graphStatus DoOpTiling();           // 核心 tiling 逻辑
    ge::graphStatus DoLibApiTiling();       // LibAPI tiling（可空）
    uint64_t GetTilingKey() const;          // 返回 tiling key
    ge::graphStatus GetWorkspaceSize();     // workspace 大小
    ge::graphStatus PostTiling();           // 后处理
    ge::graphStatus GetPlatformInfo();      // 平台信息
};
```

<!-- @keywords: TilingPrepare, TilingParseContext, GetCompiledInfo, PlatformAscendC, GetCoreNumAiv, GetCoreMemSize, 编译期 -->
## 4. TilingPrepare 阶段

所有算子都需要在编译期获取平台信息：

```cpp
ge::graphStatus TilingPrepareForXxx(gert::TilingParseContext* context)
{
    // 获取编译信息结构
    auto compileInfo = context->GetCompiledInfo<XxxCompileInfo>();
    OP_CHECK_NULL_WITH_CONTEXT(context, compileInfo);

    // 获取平台信息
    fe::PlatFormInfos* platformInfo = context->GetPlatformInfo();
    OP_CHECK_NULL_WITH_CONTEXT(context, platformInfo);
    auto platform = platform_ascendc::PlatformAscendC(platformInfo);

    // 读取核数和 UB 大小
    compileInfo->coreNum = platform.GetCoreNumAiv();
    platform.GetCoreMemSize(platform_ascendc::CoreMemType::UB, compileInfo->ubSize);

    return ge::GRAPH_SUCCESS;
}
```

<!-- @keywords: workspace, GetWorkspaceSizes, 16MB, Device内存, 临时空间 -->
## 5. Workspace

Workspace 是临时工作空间，通过 Device 内存分配：

```cpp
ge::graphStatus SetTilingData() {
    // 申请 1 块 workspace，大小为 16MB
    size_t* workspace = tilingContext->GetWorkspaceSizes(1);
    workspace[0] = 16 * 1024 * 1024;  // 16MB

    tilingContext->SetTilingKey(key);
    tilingContext->SetBlockDim(blockDim);
    return ge::GRAPH_SUCCESS;
}
```

**常见 workspace 大小：**
- 简单 elementwise: 16MB (16777216)
- 复杂算子: 根据实际需求计算

<!-- @keywords: GetAttrs, GetAttrPointer, 属性位置, alpha, scale, TilingData传递, 运行时属性 -->
## 6. 带属性的 Tiling

### 6.1 Host 端读取属性

```cpp
ge::graphStatus XxxTiling::RunTiling()
{
    // ... tiling 计算 ...

    // 读取运行时属性
    auto attrs = tilingContext->GetAttrs();
    OP_CHECK_NULL_WITH_CONTEXT(tilingContext, attrs);

    // 按位置读取（位置对应 _def.cpp 中 Attr 的声明顺序）
    tiling->alpha = 1.0f;  // 默认值
    const float* alphaPtr = attrs->GetAttrPointer<float>(0);  // 第 0 个属性
    if (alphaPtr != nullptr) {
        tiling->alpha = *alphaPtr;
    }

    tiling->scale = 1.0f;
    const float* scalePtr = attrs->GetAttrPointer<float>(1);  // 第 1 个属性
    if (scalePtr != nullptr) {
        tiling->scale = *scalePtr;
    }
}
```

### 6.2 属性传递到 Kernel

属性值通过 TilingData 结构体传递：

```cpp
// TilingData 中的自定义字段
struct XxxTilingData {
    EleBaseTilingData baseTiling;
    float alpha;    // 属性值
    float scale;    // 属性值
};

// Kernel 中通过 TilingData 直接读取
GET_TILING_DATA_WITH_STRUCT(XxxTilingData, td, tiling);
float alpha = td.alpha;
float scale = td.scale;
```

<!-- @keywords: IsScalar, 标量输入, EnsureNotScalar, shape为空, g_vec_1_shape -->
## 7. Scalar 输入处理

某些算子的输入可能是标量（shape 为空）：

```cpp
// 在 tiling 中检查并处理标量 shape
const gert::Shape g_vec_1_shape = {1};

inline static const gert::Shape& EnsureNotScalar(const gert::Shape& shape) {
    if (shape.IsScalar()) {
        return g_vec_1_shape;  // 将标量视为长度为 1 的向量
    }
    return shape;
}

// 使用
auto inputStorageShape = tilingContext->GetInputShape(0);
const gert::Shape& inputShape = EnsureNotScalar(
    inputStorageShape->GetStorageShape());
```

<!-- @keywords: TilingPrepare, Tiling, Kernel, SetTilingKey, SetBlockDim, DoTiling, 流程图 -->
## 8. 完整 Tiling 流程图

```
TilingPrepare (编译期)
    |
    +-- 获取 coreNum (AI Core 数量)
    +-- 获取 ubSize (UB 大小)
            |
            v
   Tiling (运行期)
    |
    +-- 1. 检查 dtype 合法性
    +-- 2. 检查 shape（如 input == output shape）
    +-- 3. 调用框架 DoTiling（自动计算分片）
    |      +-- 计算 blockDim (使用核数)
    |      +-- 计算 tileNum / tileLength
    |      +-- 填充 baseTiling 结构
    +-- 4. 读取运行时属性（如有）
    +-- 5. 设置 Workspace 大小
    +-- 6. 设置 TilingKey
    +-- 7. 设置 BlockDim
            |
            v
      Kernel (Device 端)
    |
    +-- 读取 TilingData
    +-- 按 TilingKey 分发
    +-- 调度器执行 / kernel 分发
```
