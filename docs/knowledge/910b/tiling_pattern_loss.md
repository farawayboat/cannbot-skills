<!-- @file: tiling_pattern_loss.md
     @topic: tiling, loss, smooth_l1, cross_entropy
     @agents: master_agent
     @platform: ascend910b -->
# Tiling Pattern: Loss (ascend910b)

> 910b implementation follows membase convention. Loss tiling on ascend910b uses hand-written tiling with membase paradigm. The dual-path (none vs reduce) pattern still applies.

<!-- @keywords: smooth_l1_loss, l1_loss, mse_loss, cross_entropy, kl_div, binary_cross_entropy, reduction, 损失函数 -->
## 1. 适用范围

### 算子特征识别
- 计算损失函数：先做逐元素运算，再根据 `reduction` 属性决定是否聚合
- 数学形式: `loss = reduce(elementwise_loss(predict, label), reduction)`
- **混合模式**：elementwise + reduction 的组合

### 适用算子
smooth_l1_loss, l1_loss, mse_loss, cross_entropy_loss, kl_div, binary_cross_entropy, soft_margin_loss

### 复杂度
- `reduction="none"` -> Level 1（纯 elementwise，简单）
- `reduction="sum"/"mean"` -> Level 3-4（需要 reduce，复杂）

---

<!-- @keywords: reduction, none, sum, mean, 手写tiling, elementwise, reduce -->
## 2. 框架 vs 手写决策

**关键决策**：Loss 算子的 tiling 策略由 `reduction` 属性决定。

| reduction | Tiling 策略 | 说明 |
|-----------|------------|------|
| `none` | 手写 elementwise tiling | 纯逐元素，输出 shape = 输入 shape |
| `sum` | 手写 elementwise + reduce tiling | 先 elementwise 计算，再 reduce sum |
| `mean` | 手写 elementwise + reduce tiling | 先 elementwise 计算，再 reduce mean |

ascend910b 上通常使用手写 tiling（不依赖 atvoss DAG 框架），通过 membase 范式实现。

---

<!-- @keywords: 双路径, reductionMode, BEGIN_TILING_DATA_DEF, meanFactor, blockFactor, TilingKey, DTYPE_2_INT_KEY -->
## 3. Tiling 算法

### 3.1 双路径架构

Loss 算子需要两条 tiling 路径：

1. **None 路径**（elementwise）：按元素均分到多核，每核内按 UB 大小分片
2. **Reduce 路径**（sum/mean）：先 elementwise 再全局 reduce

```
读取 reduction 属性（"none" / "sum" / "mean"）
  |-- "none"
  |   +-- 按元素数均分到多核
  |       -> 每核内按 UB 分片处理
  |       -> membase: CopyIn -> Compute(elementwise) -> CopyOut
  |
  |-- "sum" / "mean"
      +-- 按元素数均分到多核
          -> 每核内按 UB 分片处理
          -> membase: CopyIn -> Compute(elementwise + local reduce) -> ...
          -> 最终需要跨核聚合（或 workspace 中间结果）
```

### 3.2 TilingData 结构

ascend910b 使用 `BEGIN_TILING_DATA_DEF` 宏：

```cpp
// op_host/<op>_tiling.h
BEGIN_TILING_DATA_DEF(MyLossTilingData)
    // 基本分片信息
    TILING_DATA_FIELD_DEF(uint64_t, totalLength);
    TILING_DATA_FIELD_DEF(uint64_t, tileNum);
    TILING_DATA_FIELD_DEF(uint64_t, blockFactor);
    TILING_DATA_FIELD_DEF(uint64_t, lastBlockFactor);
    TILING_DATA_FIELD_DEF(uint32_t, usedCoreNum);
    // reduction 模式
    TILING_DATA_FIELD_DEF(uint32_t, reductionMode);    // 0=none, 1=sum, 2=mean
    // 算子特有参数
    TILING_DATA_FIELD_DEF(float, Sigma);
    TILING_DATA_FIELD_DEF(float, MultiplyValue);
    TILING_DATA_FIELD_DEF(float, AddsValue);
    TILING_DATA_FIELD_DEF(float, meanFactor);           // 1.0/totalLength (mean 预计算)
END_TILING_DATA_DEF;
```

### 3.3 TilingKey 编码

ascend910b 通常使用简单整数编码：

```cpp
// 编码方式：reduction * 100 + dtypeOffset
constexpr uint32_t LOSS_NONE_FP16 = 10;
constexpr uint32_t LOSS_NONE_FP32 = 20;
constexpr uint32_t LOSS_SUM_FP16 = 110;
constexpr uint32_t LOSS_SUM_FP32 = 120;
constexpr uint32_t LOSS_MEAN_FP16 = 210;
constexpr uint32_t LOSS_MEAN_FP32 = 220;
```

---

<!-- @keywords: TilingForMyLoss, GetAttrs, reductionStr, set_totalLength, set_reductionMode, set_meanFactor -->
## 4. Host Tiling 实现模板

### 4.1 ascend910b — `_tiling.cpp`

```cpp
#include "<op_name>_tiling.h"
#include "register/op_impl_registry.h"
#include "tiling/tiling_api.h"
#include "tiling/platform/platform_ascendc.h"

namespace optiling {

static const map<ge::DataType, uint32_t> DTYPE_2_INT_KEY{
    {ge::DT_FLOAT16, 10}, {ge::DT_FLOAT, 20}, {ge::DT_BF16, 30}
};

ge::graphStatus TilingForMyLoss(gert::TilingContext* context)
{
    // 1. 平台信息
    auto ascendcPlatform = platform_ascendc::PlatformAscendC(context->GetPlatformInfo());
    uint32_t coreNum = ascendcPlatform.GetCoreNum();
    uint64_t ubSize;
    ascendcPlatform.GetCoreMemSize(platform_ascendc::CoreMemType::UB, ubSize);

    // 2. shape 和 dtype
    auto inputShape = context->GetInputShape(0);
    uint64_t totalLength = inputShape->GetStorageShape().GetShapeSize();
    auto inputDesc = context->GetInputDesc(0);
    ge::DataType dtype = inputDesc->GetDataType();
    uint32_t elemByte = ge::GetSizeByDataType(dtype);

    // 3. 读取 reduction 属性
    auto attrs = context->GetAttrs();
    const char* reductionStr = attrs->GetAttrPointer<char>(REDUCTION_ATTR_IDX);
    uint32_t reductionMode = 0;
    if (strcmp(reductionStr, "sum") == 0) reductionMode = 1;
    else if (strcmp(reductionStr, "mean") == 0) reductionMode = 2;

    // 4. 多核分配
    uint32_t usedCore = std::min(coreNum, (uint32_t)totalLength);
    uint64_t blockFactor = (totalLength + usedCore - 1) / usedCore;

    // 5. UB 分片
    uint64_t tileSize = ubSize / (elemByte * 4);  // 双 buffer + 临时
    tileSize = std::min(tileSize, blockFactor);

    // 6. 填充 TilingData
    auto* tilingData = context->GetTilingData<MyLossTilingData>();
    tilingData->set_totalLength(totalLength);
    tilingData->set_tileNum(tileSize);
    tilingData->set_blockFactor(blockFactor);
    tilingData->set_lastBlockFactor(totalLength - (usedCore - 1) * blockFactor);
    tilingData->set_usedCoreNum(usedCore);
    tilingData->set_reductionMode(reductionMode);

    // 读取算子特有属性（如 sigma）
    // ...

    if (reductionMode == 2) {
        tilingData->set_meanFactor(1.0f / static_cast<float>(totalLength));
    }

    // 7. 设置 TilingKey
    uint32_t dtypeKey = DTYPE_2_INT_KEY.at(dtype);
    context->SetTilingKey(reductionMode * 100 + dtypeKey);
    context->SetBlockDim(usedCore);

    // 8. Workspace
    if (reductionMode == 0) {
        size_t* ws = context->GetWorkspaceSizes(1);
        ws[0] = 16 * 1024 * 1024;
    }

    return ge::GRAPH_SUCCESS;
}

IMPL_OP_OPTILING(MyLoss).Tiling(TilingForMyLoss);
} // namespace optiling
```

---

<!-- @keywords: smooth_l1_loss_v2, mse_loss_v2, l2_loss, ops-nn, 参考算子 -->
## 5. 标杆参考算子

### 主参考：smooth_l1_loss_v2（membase 版本）
- **路径**: `{workspace_root}/ops-nn/loss/smooth_l1_loss_v2/`
- **阅读要点**:
  - 查找 `op_host/<op>_tiling.cpp`（membase tiling，如有）
  - 关注 reduction 属性如何影响 tiling 路径选择

### 辅参考：mse_loss_v2
- **路径**: `{workspace_root}/ops-nn/loss/mse_loss_v2/`
- **差异点**: elementwise 部分是 `(x-y)^2`，其余结构相同

### 辅参考：l2_loss
- **路径**: `{workspace_root}/ops-nn/loss/l2_loss/`
- **差异点**: 固定 reduction=sum，无 none 路径，更简单

---

<!-- @keywords: reduction=none, 全轴reduce, TilingKey编码, workspace, meanFactor, set_, 跨tile累加 -->
## 6. 模式专属陷阱

### 6.1 reduction="none" 时不能用 Reduce 逻辑（致命）
none 路径是纯 elementwise，输出 shape = 输入 shape。不能走 reduce 路径。

### 6.2 Reduce 路径的 axes 是全轴
Loss 的 reduce 是全 reduce（所有轴），不是部分轴：
```cpp
// 全轴 reduce
for (size_t i = 0; i < dimNum; i++) {
    axes.push_back(i);
}
```

### 6.3 TilingKey 必须同时编码 reduction 和 dtype
仅编码 dtype 不够——kernel 需要知道是 none/sum/mean 以选择正确的计算路径。

### 6.4 none 路径需要 workspace，reduce 路径可能不需要
```cpp
if (reductionMode == 0) {
    size_t* ws = context->GetWorkspaceSizes(1);
    ws[0] = 16 * 1024 * 1024;
}
```

### 6.5 mean 需要预计算 1/totalLength
`reduction="mean"` 需要除以总元素数。在 Host 端预计算 `meanFactor = 1.0f / totalLength` 传入 TilingData，避免 kernel 中做除法。

### 6.6 TilingData 使用 set_ 方法
ascend910b 的 `BEGIN_TILING_DATA_DEF` 生成 setter，**不能**直接赋值字段。Kernel 侧通过 `GET_TILING_DATA` 宏读取。

### 6.7 membase 中 reduce 的跨 tile 累加
在 membase 范式下，reduce 路径的 Compute 阶段需要维护跨 tile 的累加结果。每个 tile 的 elementwise 结果需要累加到一个局部 sum 中，所有 tile 处理完后才写出最终结果。
