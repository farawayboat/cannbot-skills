<!-- @file: tiling_manual.md
     @topic: tiling, manual_tiling, regbase, hand_written
     @agents: implementer, master_agent
     @platform: ascend950 -->
# 手写 Tiling 指南（regbase 模式，不使用 ElewiseBaseTiling）

本指南适用于 `kernel_mode == "regbase"` 的算子。这类算子不使用 DAG 框架的 `ElewiseBaseTiling`，
而是手写 tiling 逻辑，直接计算分片参数。

<!-- @keywords: 手写tiling, regbase, ElewiseBaseTiling, kernel_mode, dag, 控制流, 多输入多输出, workspace -->
## 1. 何时使用手写 Tiling

| 场景 | 使用手写 Tiling | 使用 ElewiseBaseTiling |
|------|---------------|---------------------|
| 纯 regbase elementwise | ✓ | |
| 需要复杂控制流 | ✓ | |
| 多输入多输出（>3 tensor） | ✓ | |
| 需要 workspace 或跨核同步 | ✓ | |
| spec.json `kernel_mode: "regbase"` | ✓（强制） | |
| spec.json `kernel_mode: "dag"` | | ✓（强制） |

<!-- @keywords: BEGIN_TILING_DATA_DEF, TILING_DATA_FIELD_DEF, set_xxx, get_xxx, private成员, host侧, kernel侧 -->
## 2. TilingData 结构定义

### 2.1 Host 侧（_tiling_arch35.h/.cpp 中使用）

使用 `BEGIN_TILING_DATA_DEF` 宏，字段自动生成 `set_xxx()`/`get_xxx()` 访问器：

```cpp
// op_kernel/<op_name>_struct.h（host 和 kernel 共享）
#ifndef {OP_NAME}_STRUCT_H
#define {OP_NAME}_STRUCT_H

#include "register/tilingdata_base.h"

namespace {ClassName}Ns {

BEGIN_TILING_DATA_DEF({ClassName}TilingData)
    TILING_DATA_FIELD_DEF(uint32_t, totalLength);    // 总元素数
    TILING_DATA_FIELD_DEF(uint32_t, tileLength);      // 每次处理的元素数
    TILING_DATA_FIELD_DEF(uint32_t, blockNum);         // 使用的核数
    TILING_DATA_FIELD_DEF(uint32_t, loopCount);        // 每核循环次数
    TILING_DATA_FIELD_DEF(uint32_t, tailLength);       // 尾块元素数
    // 自定义属性
    // TILING_DATA_FIELD_DEF(float, alpha);
END_TILING_DATA_DEF;

}  // namespace {ClassName}Ns
#endif
```

### 2.2 访问规则（致命陷阱）

| 侧 | 访问方式 | 示例 |
|----|---------|------|
| Host (tiling.cpp) | `set_xxx()` / `get_xxx()` | `tiling->set_totalLength(1024);` |
| Kernel (_regbase.h) | 直接访问 | `tilingData->totalLength` |

**错误**：在 host 侧直接写 `tiling->totalLength = 1024;`（编译错误：private 成员）

<!-- @keywords: 均分模式, GetCoreNumAiv, GetCoreMemSize, 32字节对齐, SetTilingKey, SetBlockDim, perCoreLength, tileLength, loopCount, tailLength -->
## 3. Tiling 计算模板

### 3.1 基础均分模式

最常见的 tiling 模式：将数据均分到多个核上，每核内按 UB 容量分片。

```cpp
// op_host/arch35/<op_name>_tiling_arch35.cpp
#include "<op_name>_tiling_arch35.h"
#include "../../op_kernel/<op_name>_struct.h"
#include "register/op_def_registry.h"
#include "tiling/platform/platform_ascendc.h"

using namespace ge;

namespace optiling {

static ge::graphStatus TilingArch35{ClassName}(gert::TilingContext* context) {
    // 1. 获取平台信息
    auto platformInfo = context->GetPlatformInfo();
    auto platform = platform_ascendc::PlatformAscendC(platformInfo);
    uint32_t coreNum = platform.GetCoreNumAiv();
    uint64_t ubSize = 0;
    platform.GetCoreMemSize(platform_ascendc::CoreMemType::UB, ubSize);

    // 2. 计算总元素数
    auto inputShape = context->GetInputShape(0);
    uint32_t totalLength = 1;
    for (uint32_t i = 0; i < inputShape->GetStorageShape().GetDimNum(); i++) {
        totalLength *= inputShape->GetStorageShape().GetDim(i);
    }

    // 3. 计算分片参数
    // 每核分配的元素数
    uint32_t blockNum = std::min((uint32_t)coreNum, totalLength);
    uint32_t perCoreLength = (totalLength + blockNum - 1) / blockNum;

    // UB 容量限制（考虑双 buffer + 输入输出）
    uint32_t maxTileLength = ubSize / (2 * sizeof(float) * 2);  // 2 buffers * 2 tensors
    maxTileLength = (maxTileLength / 32) * 32;  // 32 字节对齐

    uint32_t tileLength = std::min(perCoreLength, maxTileLength);
    tileLength = (tileLength / 32) * 32;  // 对齐
    uint32_t loopCount = (perCoreLength + tileLength - 1) / tileLength;
    uint32_t tailLength = perCoreLength - (loopCount - 1) * tileLength;

    // 4. 写入 TilingData
    auto tiling = context->GetTilingData<{ClassName}Ns::{ClassName}TilingData>();
    tiling->set_totalLength(totalLength);
    tiling->set_tileLength(tileLength);
    tiling->set_blockNum(blockNum);
    tiling->set_loopCount(loopCount);
    tiling->set_tailLength(tailLength);

    // 5. 设置 TilingKey 和 BlockDim
    context->SetTilingKey(5000UL);
    context->SetBlockDim(blockNum);

    // 6. Workspace（如不需要则设为 0）
    size_t* ws = context->GetWorkspaceSizes(1);
    ws[0] = 0;

    return ge::GRAPH_SUCCESS;
}

IMPL_OP_OPTILING({ClassName}).Tiling(TilingArch35{ClassName});

}  // namespace optiling
```

### 3.2 对齐计算

```cpp
// 32 字节对齐（DataCopy 要求）
uint32_t alignUp32B(uint32_t bytes) {
    return (bytes + 31) & ~31;
}

// 元素数按 VL 对齐（向量化要求）
constexpr uint32_t VL = AscendC::VECTOR_REG_WIDTH / sizeof(float);
uint32_t alignUpVL(uint32_t count) {
    return (count + VL - 1) / VL * VL;
}
```

### 3.3 尾块处理

regbase 模式通过 `UpdateMask` 自动处理尾块：

```cpp
// kernel 侧
uint32_t sreg = tailLength;  // 尾块实际元素数
MaskReg mask = UpdateMask<float>(sreg);  // 自动设置正确的 mask
// 后续计算只处理 mask 覆盖的有效元素
```

**重要**：`UpdateMask` 会原地修改 `sreg`（`sreg -= VL`），多次循环时必须在每次迭代开始重新赋值。

### 3.4 属性读取

```cpp
// tiling.cpp 中读取 _def.cpp 声明的属性
auto attrs = context->GetAttrs();
const float* alphaPtr = attrs->GetAttrPointer<float>(0);  // 第 0 个属性
float alpha = alphaPtr ? *alphaPtr : 1.0f;  // OPTIONAL 属性可能为 nullptr
tiling->set_alpha(alpha);
```

<!-- @keywords: 均分尾块, 行模式, Full-Load, 快速路径, 二维数据 -->
## 4. 常见 Tiling 计算模式

### 4.1 均分 + 尾块
```
核 0: [0, perCore)         → loopCount 次 tileLength + 尾块 tailLength
核 1: [perCore, 2*perCore) → 同上
...
核 N-1: [剩余部分]         → 可能少于 perCore
```

### 4.2 行模式（二维数据）
```
按行分配到核，每核处理若干行。
每行按 UB 容量分片为多个 tile。
```

### 4.3 Full-Load 快速路径
```
如果整行数据能放入 UB（totalLength * sizeof(T) < ubSize / 2），
使用单次加载-计算-存储，无需循环。
使用独立 TilingKey（如 5002UL）。
```

<!-- @keywords: regbase vs DAG, BEGIN_TILING_DATA_DEF, EleBaseTilingData, elewise_sch.h, ElementwiseSch, 灵活性 -->
## 5. 与 DAG 模式的关键差异

| 方面 | 手写 Tiling (regbase) | ElewiseBaseTiling (DAG) |
|------|---------------------|----------------------|
| TilingData 定义 | `BEGIN_TILING_DATA_DEF` | `EleBaseTilingData baseTiling` |
| Tiling 实现 | 手写计算逻辑 | `DoTiling<OpDag>(baseTiling)` |
| _apt.cpp include | 无 `elewise_sch.h` | 含 `elewise_sch.h` |
| Kernel 调度 | 直接调用 Regbase 类 | `ElementwiseSch<...>` |
| 灵活性 | 高（可自定义任何分片策略） | 低（框架控制） |
| 复杂度 | 需手写更多代码 | 框架自动处理 |
