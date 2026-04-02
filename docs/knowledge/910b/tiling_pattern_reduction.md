<!-- @file: tiling_pattern_reduction.md
     @topic: tiling, reduction, reduce_sum, reduce_max
     @agents: master_agent
     @platform: ascend910b -->
# Tiling Pattern: Reduction (ascend910b)

> 910b implementation follows membase convention. This document covers the shared reduction tiling concepts applicable to ascend910b's membase paradigm.

<!-- @keywords: reduce_sum, reduce_max, reduce_min, reduce_mean, reduce_prod, dot, l2_loss, reduction -->
## 1. 适用范围

### 算子特征识别
- 输入张量沿一个或多个轴聚合为标量或降维输出
- 数学形式: `y = reduce_op(x, axes)`，其中 reduce_op ∈ {sum, max, min, mean, prod}
- spec.json 中 `shape_constraint: "reduction"`

### 适用算子
reduce_sum, reduce_max, reduce_min, reduce_mean, reduce_prod, dot, l2_loss, square_sum_v2

### 复杂度
Level 4（复杂模式）：全局聚合，可能需要多遍遍历

---

<!-- @keywords: 手写tiling, membase, CopyIn, Compute, CopyOut, 三级流水 -->
## 2. 框架 vs 手写决策

| 场景 | 方案 | 说明 |
|------|------|------|
| 标准 reduce 算子（单操作聚合） | 手写 tiling | ascend910b 通常使用手写 membase tiling |
| 融合 reduce（如 loss+reduce） | 手写 tiling | 多输入融合，需要自定义内存规划 |
| 非标准 reduce（如 argmax） | 手写 tiling | 框架不支持 argmax 类索引归约 |

**决策规则**：ascend910b 上的 reduction 算子通常使用手写 tiling，通过 membase 范式的 CopyIn/Compute/CopyOut 三级流水实现。

---

<!-- @keywords: totalLength, blockFactor, lastBlockFactor, tileSize, ubSize, BEGIN_TILING_DATA_DEF, REDUCE_PIPELINE_NORMAL -->
## 3. Tiling 算法

### 3.1 数据分区策略

ascend910b 上的 reduction tiling 核心是将数据按行或块分配到多核，每核内部按 UB 容量分片处理：

```
totalElements = input tensor 总元素数
perCoreNum = totalElements / usedCore
tailCoreNum = perCoreNum + (totalElements % usedCore)
```

对于按轴 reduce，需确保分配单位与 reduce 轴对齐（不能在 reduce 轴中间切分）。

### 3.2 UB 内存预算

手写 tiling 需要手动计算 UB 预算：

```
输入 buffer: tileSize * elemByte * DOUBLE_BUFFER_NUM
输出 buffer: tileSize * elemByte（或标量大小）
临时 buffer: reduce 累加器空间
保留空间: RETAINED_SIZE（通常 1-2KB）
```

### 3.3 TilingData 结构模板

ascend910b 使用 `BEGIN_TILING_DATA_DEF` 宏：

```cpp
// op_host/<op>_tiling.h 或 op_kernel/<op>_tiling_data.h
BEGIN_TILING_DATA_DEF(MyReduceTilingData)
    TILING_DATA_FIELD_DEF(uint64_t, totalLength);
    TILING_DATA_FIELD_DEF(uint64_t, tileNum);
    TILING_DATA_FIELD_DEF(uint64_t, blockFactor);
    TILING_DATA_FIELD_DEF(uint64_t, lastBlockFactor);
    TILING_DATA_FIELD_DEF(int64_t, axis);
    TILING_DATA_FIELD_DEF(uint32_t, usedCoreNum);
END_TILING_DATA_DEF;
```

### 3.4 TilingKey 编码方案

ascend910b 通常使用简单整数编码：

```cpp
constexpr uint32_t REDUCE_PIPELINE_NORMAL = 101;
constexpr uint32_t REDUCE_PIPELINE_SPLIT = 102;
```

---

<!-- @keywords: TilingForMyReduce, GetInputShape, GetShapeSize, set_totalLength, SetBlockDim, SetTilingKey -->
## 4. Host Tiling 实现模板

### 4.1 ascend910b — `_tiling.cpp`

```cpp
#include "<op_name>_tiling.h"
#include "register/op_impl_registry.h"
#include "tiling/tiling_api.h"
#include "tiling/platform/platform_ascendc.h"

namespace optiling {

static ge::graphStatus TilingForMyReduce(gert::TilingContext* context)
{
    // 1. 获取平台信息
    auto platformInfo = context->GetPlatformInfo();
    auto ascendcPlatform = platform_ascendc::PlatformAscendC(platformInfo);
    uint32_t coreNum = ascendcPlatform.GetCoreNum();
    uint64_t ubSize;
    ascendcPlatform.GetCoreMemSize(platform_ascendc::CoreMemType::UB, ubSize);

    // 2. 获取 shape 和 dtype
    auto inputShape = context->GetInputShape(0);
    const auto& shape = inputShape->GetStorageShape();
    uint64_t totalLength = shape.GetShapeSize();

    auto inputDesc = context->GetInputDesc(0);
    ge::DataType dtype = inputDesc->GetDataType();
    uint32_t elemByte = ge::GetSizeByDataType(dtype);

    // 3. 获取 reduce axes
    auto attrs = context->GetAttrs();
    // ... 读取 axes 属性 ...

    // 4. 计算多核分配
    uint32_t usedCore = std::min(coreNum, (uint32_t)totalLength);
    uint64_t blockFactor = (totalLength + usedCore - 1) / usedCore;

    // 5. 计算 UB 分片
    uint64_t tileSize = ubSize / (elemByte * 4);  // 双 buffer + 临时空间
    tileSize = std::min(tileSize, blockFactor);

    // 6. 填充 TilingData
    auto* tilingData = context->GetTilingData<MyReduceTilingData>();
    tilingData->set_totalLength(totalLength);
    tilingData->set_tileNum(tileSize);
    tilingData->set_blockFactor(blockFactor);
    tilingData->set_lastBlockFactor(totalLength - (usedCore - 1) * blockFactor);
    tilingData->set_usedCoreNum(usedCore);

    context->SetBlockDim(usedCore);
    context->SetTilingKey(REDUCE_PIPELINE_NORMAL);

    return ge::GRAPH_SUCCESS;
}

IMPL_OP_OPTILING(MyReduceOp).Tiling(TilingForMyReduce);
} // namespace optiling
```

---

<!-- @keywords: reduce_sum_v2, l2_loss, ops-nn, ops-math, 参考算子 -->
## 5. 标杆参考算子

### 主参考：reduce_sum_v2（如有 910b 版本）
- 查找 ops-nn 或 ops-math 中是否有 ascend910b 的 membase tiling 实现
- 关注 `op_host/<op>_tiling.cpp`（而非 arch35 子目录）

### 辅参考：l2_loss
- **路径**: `{workspace_root}/ops-nn/loss/l2_loss/`
- **差异点**: 固定 reduction=sum，包含 membase tiling 实现

---

<!-- @keywords: dtype分发, BF16, axes, 负数axis, reduce轴禁止切分, 跨tile累加, set_ -->
## 6. 模式专属陷阱

### 6.1 dtype 分发必须覆盖所有支持类型
BF16 和 FP16 都是 2 字节。如果需要区分 BF16 的计算路径，需额外检查 dtype。

### 6.2 axes 处理
- `axes` 可能从 attr 读取，也可能从第二个输入 tensor 读取
- 空 axes 表示全 reduce（所有维度）
- 负数 axis 需要转换为正数：`axis < 0 ? axis + dimNum : axis`

### 6.3 不要在 reduce 轴中间切分数据
每核必须处理完整的 reduce 单元。例如按最后一维 reduce 时，每核处理完整的行。

### 6.4 membase 三级流水与 reduce 的冲突
Reduce 操作需要累加器状态跨 tile 保持。membase 的 CopyIn/Compute/CopyOut 流水中，Compute 阶段需要维护一个跨 tile 的累加结果，在所有 tile 处理完后才写出最终结果。

### 6.5 TilingData 使用 BEGIN_TILING_DATA_DEF 宏
ascend910b 的 tiling 文件使用 `set_xxx()` setter 填充字段，kernel 侧通过 `GET_TILING_DATA` 宏读取。不要使用 plain struct 直接赋值。
