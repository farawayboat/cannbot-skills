<!-- @file: tiling_pattern_norm.md
     @topic: tiling, normalization, rms_norm, layer_norm
     @agents: master_agent
     @platform: ascend950 -->
# Tiling Pattern: Normalization (ascend950)

<!-- @keywords: normalization, rms_norm, layer_norm, group_norm, batch_norm, add_layer_norm, 归一化, 统计量 -->
## 1. 适用范围

### 算子特征识别
- 对张量的某一维度（通常是最后一维 / 特征维）计算统计量（均值、方差、RMS），然后归一化
- 数学形式: `y = (x - mean) / sqrt(var + eps) * gamma + beta`（或其变体）
- 需要完整行数据才能计算统计量 -> **不能跨核拆分一行**

### 适用算子
rms_norm, layer_norm, group_norm, batch_norm, add_layer_norm, add_rms_norm, lp_norm, instance_norm

### 复杂度
Level 4（复杂模式）：全局聚合（行级），多遍遍历（可能需要 two-pass）

---

<!-- @keywords: 手写tiling, 无框架, 融合norm, add_rms_norm -->
## 2. 框架 vs 手写决策

| 场景 | 方案 | 说明 |
|------|------|------|
| 标准 norm | **手写 tiling** | 无通用 norm tiling 框架，必须自定义 |
| 融合 norm（add_rms_norm 等） | 手写 tiling | 多输入融合，需要自定义内存规划 |

**关键决定**：Norm 算子**没有**框架 tiling（不像 elementwise 有 `ElewiseBaseTiling`）。全部需要手写 tiling 逻辑。

---

<!-- @keywords: Full-Load, Split, numCol, numRow, ubFactor, blockFactor, colFoldFactor, epsilon, avgFactor, UB预算 -->
## 3. Tiling 算法

### 3.1 多遍模式选择决策树

```
numCol（特征维长度）<= UB 可容纳量?
  |-- YES -> Full-Load（单遍，所有数据一次载入 UB）
  |        - 一次加载完整行到 UB
  |        - 在 UB 内完成统计量计算 + 归一化
  |        - TilingKey: RMSNORM_REGBASE_NORMAL
  |
  +-- NO -> Split 模式（多遍遍历）
           - 将行分段加载（每段 ubFactor 个元素）
           - Pass 1: 分段累加 sum(x^2)（或 sum(x) + sum(x^2)）
           - Pass 2: 重新加载 x，应用归一化
           - TilingKey: RMSNORM_REGBASE_SPLIT
```

### 3.2 UB 内存预算计算

**Full-Load 模式**：
```
fullLoadCost = numColAlign * elemByteX * 2 * DOUBLE_BUFFER_NUM   // x 输入（双 buffer）
             + numColAlign * elemByteGamma                        // gamma 权重
             + FLOAT_BYTE_SIZE * (DOUBLE_BUFFER_NUM + 1)          // reduce 临时 + rstd
             + firstVcaddLength                                    // 二分累加
             + RETAINED_SIZE_1K                                    // 保留空间
```

判断条件：`ubSize >= fullLoadCost` 且 `numColAlign <= FULL_LOAD_R_MAX`

**Split 模式**：
```
splitTileCost = ubFactor * elemByte * buffer_count
              + reduce 累加器空间
              + gamma 缓存空间
```
`ubFactor` 通过倍增搜索找到最大适配 UB 的分片大小。

### 3.3 TilingData 结构模板

ascend950 regbase 使用 plain C struct：

```cpp
// op_kernel/_struct.h — plain struct
struct MyNormTilingData {
    uint64_t num_row;
    uint64_t num_col;
    uint64_t num_col_align;
    uint64_t block_factor;
    uint64_t last_block_factor;
    uint64_t ub_factor;
    uint64_t col_flod_factor;
    float epsilon;
    float avg_factor;
};
```

### 3.4 TilingKey 编码方案

Norm 算子通常使用简单整数编码（不用 `GET_TPL_TILING_KEY` 宏）：

```cpp
constexpr uint32_t RMSNORM_REGBASE_NORMAL = 601;  // Full-Load 模式
constexpr uint32_t RMSNORM_REGBASE_SPLIT = 602;   // Split 模式

// 如果 BF16 需要单独路径：
constexpr uint32_t RMSNORM_REGBASE_NORMAL_BF16 = 611;
constexpr uint32_t RMSNORM_REGBASE_SPLIT_BF16 = 612;
```

---

<!-- @keywords: arch35, _tiling_arch35.cpp, GetCoreNum, GetCoreMemSize, SetTilingKey, numColAlign, 二分累加, avgFactor -->
## 4. Host Tiling 实现模板

### 4.1 arch35 (ascend950) — 核心 tiling 逻辑

```cpp
#include "rms_norm_tiling.h"              // TilingData 定义
#include "register/op_impl_registry.h"
#include "tiling/tiling_api.h"
#include "tiling/platform/platform_ascendc.h"
#include "log/log.h"

namespace optiling {

ge::graphStatus TilingForMyNorm(gert::TilingContext* context)
{
    // 1. 获取平台信息
    auto platformInfo = context->GetPlatformInfo();
    auto ascendcPlatform = platform_ascendc::PlatformAscendC(platformInfo);
    uint32_t coreNum = ascendcPlatform.GetCoreNum();
    uint64_t ubSize;
    ascendcPlatform.GetCoreMemSize(platform_ascendc::CoreMemType::UB, ubSize);

    // 2. 获取 shape：将 N 维 shape 解释为 [numRow, numCol]
    auto inputShape = context->GetInputShape(0);
    const gert::Shape& shape = inputShape->GetStorageShape();
    int64_t dimNum = shape.GetDimNum();
    uint64_t numCol = shape.GetDim(dimNum - 1);         // 最后一维 = 特征维
    uint64_t numRow = 1;
    for (int64_t i = 0; i < dimNum - 1; i++) {
        numRow *= shape.GetDim(i);                       // 其余维 = batch
    }

    // 3. 获取 dtype 信息
    auto inputDesc = context->GetInputDesc(0);
    ge::DataType dtype = inputDesc->GetDataType();
    uint32_t elemByte = ge::GetSizeByDataType(dtype);

    // 4. 计算对齐
    uint64_t blockSize = 32;  // ONE_BLK_SIZE
    uint64_t numColAlign = (numCol * elemByte + blockSize - 1) / blockSize * blockSize / elemByte;

    // 5. 多核分配（行级分配，不能跨核拆行）
    uint64_t blockFactor = (numRow + coreNum - 1) / coreNum;
    uint32_t useCoreNum = (numRow + blockFactor - 1) / blockFactor;
    context->SetBlockDim(useCoreNum);

    // 6. UB 预算判断 -> 选择模式
    uint64_t fullLoadCost = numColAlign * elemByte * 2 * 2   // 输入双 buffer
                          + numColAlign * elemByte             // gamma
                          + 1024;                              // 保留空间

    auto* tilingData = context->GetTilingData<MyNormTilingData>();

    if (ubSize >= fullLoadCost && numColAlign <= 65536) {
        // Full-Load 模式
        float avgFactor = (numCol == 0) ? 0.0f : 1.0f / static_cast<float>(numCol);
        uint64_t colFoldFactor = /* largest power of 2 < numColAlign */;

        tilingData->num_row = numRow;
        tilingData->num_col = numCol;
        tilingData->num_col_align = numColAlign;
        tilingData->block_factor = blockFactor;
        tilingData->last_block_factor = numRow - (useCoreNum - 1) * blockFactor;
        tilingData->ub_factor = std::min(blockFactor, ubFactor);
        tilingData->col_flod_factor = colFoldFactor;
        tilingData->epsilon = epsilon;
        tilingData->avg_factor = avgFactor;
        context->SetTilingKey(RMSNORM_REGBASE_NORMAL);
    } else {
        // Split 模式 -- 列分片
        uint64_t ubFactor = 1;
        while (ComputeSplitBufSize(ubFactor * 2, elemByte) < ubSize) {
            ubFactor *= 2;
        }
        // ... 填充 split 模式的 tiling data
        context->SetTilingKey(RMSNORM_REGBASE_SPLIT);
    }

    return ge::GRAPH_SUCCESS;
}

} // namespace optiling
```

### 4.2 关键计算细节

**二分累加折叠点（colFoldFactor）**：
```cpp
// 用于 vcadd 树状归约：找到 < numColAlign 的最大 2 的幂
uint64_t powerFactor = std::floor(std::log(numColAlign - 1) / std::log(2));
uint64_t colFoldFactor = std::pow(2, powerFactor);
```

**avgFactor 预计算**：
```cpp
// 避免 kernel 中做除法（除法在 AI Core 上很慢）
float avgFactor = 1.0f / static_cast<float>(numCol);
```

---

<!-- @keywords: rms_norm, add_rms_norm, layer_norm_v3, ops-nn, 参考算子 -->
## 5. 标杆参考算子

### 主参考：rms_norm
- **路径**: `{workspace_root}/ops-nn/norm/rms_norm/`
- **阅读要点**:
  - `op_host/rms_norm_tiling_arch35.cpp` — Full-Load vs Split 决策逻辑
  - `op_host/rms_norm_tiling.h` — TilingData 定义 + 常量
  - Arch35 专用 TilingData（`RMSNormArch35TilingData`）比 pipeline 版本更精简

### 辅参考：add_rms_norm
- **路径**: `{workspace_root}/ops-nn/norm/add_rms_norm/`
- **差异点**: 多了一个 add 输入，UB 预算需要额外空间。融合 add + norm 的计算流程。

### 辅参考：layer_norm_v3
- **路径**: `{workspace_root}/ops-nn/norm/layer_norm_v3/`
- **差异点**: 需要额外计算均值（不只是 RMS），TilingData 字段更多

---

<!-- @keywords: 跨核拆行禁止, 32B对齐, epsilon传递, Full-Load行循环, colFoldFactor, 二分累加精度 -->
## 6. 模式专属陷阱

### 6.1 不能跨核拆分一行（致命）
Norm 需要完整行的统计量。每个核必须处理完整的若干行，**不能**让两个核各处理半行。
```cpp
// 正确：按行分配
blockFactor = CeilDiv(numRow, coreNum);  // 每核 blockFactor 行

// 错误：按元素数分配
blockFactor = CeilDiv(totalElements, coreNum);  // 可能在行中间切分
```

### 6.2 numCol 对齐必须按 blockSize
UB 内的 DataCopy 要求 32B 对齐。numCol 不对齐会导致越界读写。
```cpp
uint64_t numColAlign = CeilDiv(numCol * elemByte, blockSize) * blockSize / elemByte;
```

### 6.3 epsilon 通过 TilingData 传递
epsilon 是运行时属性（通常来自 attrs），不能硬编码在 kernel 中。必须通过 TilingData 传递。

### 6.4 Full-Load 不意味着忽略 tile 循环
即使 numCol 可以 full-load，numRow 仍可能很大。kernel 需要循环处理每一行：
```
for row in blockFactor:
    load row -> compute norm -> store row
```

### 6.5 二分累加精度
使用 vcadd 树状归约时，`colFoldFactor` 必须是 2 的幂，且 < numColAlign。计算错误会导致部分数据未被归约。
