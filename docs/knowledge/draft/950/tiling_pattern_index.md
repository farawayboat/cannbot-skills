<!-- @file: tiling_pattern_index.md
     @topic: tiling, index, gather, scatter
     @agents: master_agent
     @platform: ascend950 -->
# Tiling Pattern: Index/Scatter (ascend950)

<!-- @keywords: gather, scatter, index, index_put, gather_nd, scatter_nd, random access, 非连续内存 -->
## 1. 适用范围

### 算子特征识别
- 根据索引张量从源张量中收集（gather）或向目标张量中分散写入（scatter）
- 数学形式: `y[i] = x[index[i]]`（gather）或 `y[index[i]] = x[i]`（scatter）
- 非连续内存访问模式（random access）

### 适用算子
gather_elements, scatter_elements, index_put, gather_nd, scatter_nd, masked_scatter, index_select

### 复杂度
Level 3-4：随机内存访问，性能敏感，需要精细的 UB 管理

---

<!-- @keywords: 手写tiling, 无框架, index算子 -->
## 2. 框架 vs 手写决策

| 场景 | 方案 | 说明 |
|------|------|------|
| 所有 index/scatter 算子 | **手写 tiling** | 无框架支持，必须自定义 |

**原因**：Index/scatter 的内存访问模式是非连续的（取决于 index 内容），不像 elementwise 可以自动均分。

---

<!-- @keywords: index均分, stride计算, CalcStride, MAX_DIM_LEN, TilingKey, dimNum, INT32, INT64, UB预算 -->
## 3. Tiling 算法

### 3.1 数据分区策略

Index 算子的核心挑战：index tensor 的值决定了实际访问的数据位置，Host 端无法预知。

**通用策略**：按 index tensor 的元素数均分到多核
```
totalElements = index tensor 的总元素数
perCoreNum = totalElements / usedCore
tailCoreNum = perCoreNum + (totalElements % usedCore)
```

每个核处理一段连续的 index 元素，但访问的 data 位置可能分散。

### 3.2 UB 内存预算计算

UB 需同时容纳 index tensor 和 data tensor 的分片：
```
availableUb = ubSize - RESERVED_UB_SIZE        // 通常保留 2KB
maxIndexPerCore = availableUb / (2 * indexDtypeSize)  // 留余量给 data 缓存
```

### 3.3 Stride 计算

将多维索引展平为线性偏移，需要预计算 stride 数组：

```cpp
static void CalcStride(const int64_t* shape, int64_t dimNum, int64_t* stride)
{
    stride[dimNum - 1] = 1;
    for (int64_t i = dimNum - 2; i >= 0; i--) {
        stride[i] = stride[i + 1] * shape[i + 1];
    }
}
```

### 3.4 TilingData 结构模板

ascend950 regbase 使用 plain C struct：

```cpp
// op_kernel/_struct.h -- plain struct
constexpr int64_t MAX_DIM_LEN = 8;

struct GatherElementsTilingData {
    int64_t axis;
    int64_t xShape[MAX_DIM_LEN];
    int64_t indexShape[MAX_DIM_LEN];
    int64_t xStrideArr[MAX_DIM_LEN];
    int64_t indexStrideArr[MAX_DIM_LEN];
    int64_t usedCore;
    int64_t perCoreNum;
    int64_t tailCoreNum;
    int64_t xLoadInUbNum;
    int64_t indexLoadInUbNum;
    int64_t xUbFactor;
    int64_t indexUbFactor;
    int64_t xAfterAxis;
    int64_t idxAfterAxis;
};
```

### 3.5 TilingKey 编码方案

Index 算子通常根据 **维度数 + index dtype** 编码：
```cpp
// 编码方式：dimNum * 100 + dtypeOffset
static int64_t CalcTilingKey(int64_t dimNum, int64_t indexDtypeSize)
{
    int64_t base = (indexDtypeSize == 4) ? 0 : 10;  // INT32 vs INT64
    return base + dimNum * 100;
}
// 例如：3维 INT32 -> 300，3维 INT64 -> 310，4维 INT32 -> 400
```

---

<!-- @keywords: arch35, _tiling_arch35.cpp, GetCoreNumAiv, GetCoreMemSize, SetTilingKey, SetBlockDim, workspace -->
## 4. Host Tiling 实现模板

### 4.1 arch35 (ascend950) — `_tiling_arch35.cpp`

```cpp
#include "<op_name>_tiling_arch35.h"
#include "tiling/tiling_api.h"
#include "tiling/platform/platform_ascendc.h"

namespace optiling {

constexpr int64_t RESERVED_UB_SIZE = 2048;
constexpr int64_t MAX_DIM_LEN = 8;

ge::graphStatus TilingForGatherElements(gert::TilingContext* context)
{
    // 1. 获取平台信息
    auto* platformInfoPtr = context->GetPlatformInfo();
    auto ascendcPlatform = platform_ascendc::PlatformAscendC(platformInfoPtr);
    int64_t coreNum = ascendcPlatform.GetCoreNumAiv();
    uint64_t ubSizePlatform;
    ascendcPlatform.GetCoreMemSize(platform_ascendc::CoreMemType::UB, ubSizePlatform);
    int64_t ubSize = static_cast<int64_t>(ubSizePlatform);

    // 2. 获取 shape 和 dtype
    auto indexShape = context->GetInputShape(1);
    auto& storageShape = indexShape->GetStorageShape();
    int64_t dimNum = storageShape.GetDimNum();
    int64_t totalElements = storageShape.GetShapeSize();

    auto indexDesc = context->GetInputDesc(1);
    ge::DataType indexDtype = indexDesc->GetDataType();
    int64_t indexDtypeSize = (indexDtype == ge::DT_INT32) ? 4 : 8;

    auto xDesc = context->GetInputDesc(0);
    int64_t xDtypeSize = ge::GetSizeByDataType(xDesc->GetDataType());

    // 3. 填充 shape 和 stride 数组
    MyTilingData tilingData;
    memset(&tilingData, 0, sizeof(tilingData));

    for (int64_t i = 0; i < MAX_DIM_LEN; i++) {
        tilingData.xShape[i] = 1;
        tilingData.indexShape[i] = 1;
    }

    auto xShape = context->GetInputShape(0);
    auto& xStorageShape = xShape->GetStorageShape();
    for (int64_t i = 0; i < dimNum; i++) {
        tilingData.xShape[MAX_DIM_LEN - dimNum + i] = xStorageShape.GetDim(i);
        tilingData.indexShape[MAX_DIM_LEN - dimNum + i] = storageShape.GetDim(i);
    }

    int64_t xOffset = MAX_DIM_LEN - dimNum;
    CalcStride(tilingData.xShape + xOffset, dimNum, tilingData.xStrideArr + xOffset);
    CalcStride(tilingData.indexShape + xOffset, dimNum, tilingData.indexStrideArr + xOffset);

    // 4. 计算 UB 和多核分配
    int64_t availableUb = ubSize - RESERVED_UB_SIZE;
    int64_t maxIndexPerCore = availableUb / (2 * indexDtypeSize);

    int64_t usedCore = (totalElements + maxIndexPerCore - 1) / maxIndexPerCore;
    usedCore = std::min(usedCore, coreNum);
    usedCore = std::max(usedCore, (int64_t)1);

    int64_t perCoreNum = totalElements / usedCore;
    int64_t tailCoreNum = perCoreNum + (totalElements % usedCore);

    tilingData.usedCore = usedCore;
    tilingData.perCoreNum = perCoreNum;
    tilingData.tailCoreNum = tailCoreNum;

    // 5. 设置 TilingKey
    int64_t tilingKey = CalcTilingKey(dimNum, indexDtypeSize);
    context->SetTilingKey(tilingKey);
    context->SetBlockDim(usedCore);

    // 6. Workspace（index 算子通常需要 workspace）
    size_t* currentWorkspace = context->GetWorkspaceSizes(1);
    currentWorkspace[0] = 16 * 1024 * 1024;  // 16MB

    return ge::GRAPH_SUCCESS;
}

} // namespace optiling
```

---

<!-- @keywords: gather_elements_v3, scatter_elements, index_put_v2, ops-nn, 参考算子 -->
## 5. 标杆参考算子

### 主参考：gather_elements_v3
- **路径**: `{workspace_root}/ops-nn/index/gather_elements_v3/`
- **阅读要点**:
  - `op_host/arch35/gather_elements_v3_tiling_arch35.cpp` — Stride 计算、UB 分配、多核均分
  - `op_host/gather_elements_v3_tiling.h` — TilingData 结构定义
  - `op_kernel/arch35/` — Kernel 中如何用 stride 做 random access

### 辅参考：scatter_elements
- **路径**: `{workspace_root}/ops-nn/index/scatter_elements/`（如存在）
- **差异点**: 写入方向相反（scatter vs gather），需要原子写或排序策略避免冲突

### 辅参考：index_put_v2
- **路径**: `{workspace_root}/ops-nn/index/index_put_v2/`（如存在）
- **差异点**: 多个 index tensor，每个对应不同维度

---

<!-- @keywords: index dtype, INT32, INT64, shape填充, axis归一化, workspace必需, ElewiseBaseTiling禁止 -->
## 6. 模式专属陷阱

### 6.1 Index dtype 检查（致命）
Index tensor 只能是 INT32 或 INT64。其他类型会导致 stride 计算错误。
```cpp
if (indexDtype != ge::DT_INT32 && indexDtype != ge::DT_INT64) {
    OP_LOGE(context, "index dtype must be INT32 or INT64");
    return ge::GRAPH_FAILED;
}
```

### 6.2 Shape 填充到 MAX_DIM_LEN
Kernel 侧使用固定长度数组。Host 必须将实际 shape 右对齐到 MAX_DIM_LEN 位置，前面填 1。
```cpp
// 3D shape [2, 3, 4] 填充到 8D: [1, 1, 1, 1, 1, 2, 3, 4]
for (int64_t i = 0; i < dimNum; i++) {
    tilingData.xShape[MAX_DIM_LEN - dimNum + i] = xStorageShape.GetDim(i);
}
```

### 6.3 Axis 归一化
负数 axis 需要转换。axis = -1 表示最后一个维度。
```cpp
if (axis < 0) axis += dimNum;
```

### 6.4 Workspace 通常必需
Index 算子的随机访问模式意味着可能需要 workspace 作为中间缓冲。通常分配 16MB。

### 6.5 不要用 ElewiseBaseTiling
Index 算子的内存访问模式不是 elementwise 的。使用 ElewiseBaseTiling 会产生错误的分片。
