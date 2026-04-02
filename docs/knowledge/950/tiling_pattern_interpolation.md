<!-- @file: tiling_pattern_interpolation.md
     @topic: tiling, interpolation, bilinear, upsample
     @agents: master_agent
     @platform: ascend950 -->
# Tiling Pattern: Interpolation (ascend950)

<!-- @keywords: interpolation, upsample, bilinear, bicubic, nearest, resize, grid_sample, 空间维度 -->
## 1. 适用范围

### 算子特征识别
- 空间维度上下采样（H/W 或 D/H/W 轴），产生比输入更大或更小的空间分辨率
- 数学形式: `y[n,c,h_out,w_out] = interpolate(x, h_out, w_out, mode)`
- 输出空间坐标需要反向映射到输入空间坐标，计算邻域加权
- **不是按扁平元素数 tiling**，而是按空间维度（H/W）tiling

### 适用算子
upsample_bicubic2d, upsample_bilinear2d, upsample_nearest2d, upsample_nearest3d, resize_bicubic, resize_bilinear, grid_sample

### 复杂度
Level 3-4：空间维度 tiling + 坐标映射 + 邻域计算

---

<!-- @keywords: 手写tiling, nearest, bilinear, bicubic, 无框架 -->
## 2. 框架 vs 手写决策

| 场景 | 方案 | 说明 |
|------|------|------|
| 所有 interpolation 算子 | **手写 tiling** | 无框架支持 |
| nearest 模式（最简单） | 手写但简化 | 无邻域系数，只需坐标映射 |
| bilinear / bicubic | 手写 | 需要邻域系数预计算 |

---

<!-- @keywords: 空间维度分区, FindBest2DTiling, FindBest3DTiling, ComputeScale, align_corners, UB预算, 坐标映射, H_out, W_out -->
## 3. Tiling 算法

### 3.1 空间维度分区策略

Interpolation 的 tiling 在空间维度（H/W）上进行，而非按元素数扁平化：

**2D 空间分区（H*W 输出）**：
```
输出: [N, C, H_out, W_out]

多核分配策略：
  - 沿 N（batch）维分核：每核处理若干 batch
  - 沿 H_out 维分核：每核处理若干行
  - 组合策略：FindBest2DTiling(N, H_out, coreNum)
```

**3D 空间分区（D*H*W 输出）**：
```
输出: [N, C, D_out, H_out, W_out]

多核分配：FindBest3DTiling(N, D_out, coreNum)
  -> 找到 (nFactor, dFactor) 使 CeilDiv(N, nFactor) * CeilDiv(D, dFactor) ~ coreNum
```

### 3.2 坐标映射

输出坐标到输入坐标的映射由 `scale` 和 `align_corners` 决定：

```cpp
float ComputeScale(float scaleAttr, int64_t lenSrc, int64_t lenDst)
{
    if (scaleAttr > 0) return 1.0f / scaleAttr;
    if (alignCorners && lenDst > 1) {
        return static_cast<float>(lenSrc - 1) / (lenDst - 1);
    }
    return static_cast<float>(lenSrc) / lenDst;
}
```

### 3.3 UB 内存预算

```
输出行缓存: W_out * elemByte * DOUBLE_BUFFER
输入行缓存: W_in * elemByte * kernel_size   // kernel_size: nearest=1, bilinear=2, bicubic=4
坐标缓存: W_out * sizeof(float) * 2          // 坐标 + 权重（bilinear/bicubic）
系数缓存: W_out * sizeof(float) * kernel_size // 邻域插值系数

// nearest 模式最省 UB，bicubic 最耗 UB（4x4 邻域）
```

### 3.4 TilingData 结构模板

ascend950 regbase 使用 plain C struct：

```cpp
// op_kernel/_struct.h
struct UpsampleTilingData {
    int64_t batchSize;
    int64_t channels;
    int64_t inputH;
    int64_t inputW;
    int64_t outputH;
    int64_t outputW;
    float scaleH;
    float scaleW;
    int32_t alignCorners;
    int64_t usedCore;
    int64_t nPerCore;
    int64_t hPerCore;
    int64_t tailHPerCore;
    int64_t ubTileH;
    int64_t ubTileW;
};
```

### 3.5 TilingKey 编码

通常按插值模式 + 特殊条件编码：
```cpp
constexpr int64_t TILING_KEY_SIMT_NCDHW = 30001;           // 3D nearest NCDHW
constexpr int64_t TILING_KEY_SIMT_NCDHW_IDX64 = 30003;     // 3D nearest 大 index
constexpr int64_t TILING_KEY_BILINEAR_NORMAL = 20001;       // 2D bilinear 正常
constexpr int64_t TILING_KEY_BICUBIC_NORMAL = 10001;        // 2D bicubic 正常
```

---

<!-- @keywords: arch35, _tiling_arch35.cpp, scaleH, scaleW, channels, batchSize, SetBlockDim, UpsampleTilingData -->
## 4. Host Tiling 实现模板

### 4.1 arch35 (ascend950) — `_tiling_arch35.cpp`

```cpp
#include "<op_name>_tiling_arch35.h"
#include "tiling/tiling_api.h"
#include "tiling/platform/platform_ascendc.h"
#include "register/op_def_registry.h"
#include "register/tilingdata_base.h"

namespace optiling {

constexpr int64_t ONE_BLOCK_SIZE = 32;

// 多核分配：找到 N 和 H 维的最佳分割
void FindBest2DTiling(int64_t n, int64_t h, int64_t coreNum,
                      int64_t& bestN, int64_t& bestH)
{
    bestN = 1;
    bestH = coreNum;
    int64_t minDiff = std::abs(CeilDiv(n, bestN) * CeilDiv(h, bestH) - coreNum);
    for (int64_t nf = 1; nf <= std::min(n, coreNum); nf++) {
        int64_t hf = coreNum / nf;
        if (hf < 1) continue;
        int64_t diff = std::abs(CeilDiv(n, nf) * CeilDiv(h, hf) - coreNum);
        if (diff < minDiff) {
            minDiff = diff;
            bestN = nf;
            bestH = hf;
        }
    }
}

ge::graphStatus TilingForUpsample(gert::TilingContext* context)
{
    // 1. 平台信息
    auto ascendcPlatform = platform_ascendc::PlatformAscendC(context->GetPlatformInfo());
    int64_t coreNum = ascendcPlatform.GetCoreNumAiv();
    uint64_t ubSize;
    ascendcPlatform.GetCoreMemSize(platform_ascendc::CoreMemType::UB, ubSize);

    // 2. 解析输入 shape: [N, C, H_in, W_in]
    auto inputShape = context->GetInputShape(0);
    const auto& shape = inputShape->GetStorageShape();
    int64_t N = shape.GetDim(0);
    int64_t C = shape.GetDim(1);
    int64_t H_in = shape.GetDim(2);
    int64_t W_in = shape.GetDim(3);

    // 3. 计算输出 size
    auto outputShape = context->GetOutputShape(0);
    const auto& outShape = outputShape->GetStorageShape();
    int64_t H_out = outShape.GetDim(2);
    int64_t W_out = outShape.GetDim(3);

    // 4. 计算 scale
    auto attrs = context->GetAttrs();
    bool alignCorners = /* 从 attrs 读取 */;
    float scaleH = ComputeScale(0, H_in, H_out, alignCorners);
    float scaleW = ComputeScale(0, W_in, W_out, alignCorners);

    // 5. 多核分配（空间维度优先）
    int64_t bestN, bestH;
    FindBest2DTiling(N, H_out, coreNum, bestN, bestH);
    int64_t usedCore = CeilDiv(N, bestN) * CeilDiv(H_out, bestH);
    context->SetBlockDim(usedCore);

    // 6. 填充 TilingData（plain struct 直接赋值）
    auto* tilingData = context->GetTilingData<UpsampleTilingData>();
    tilingData->batchSize = N;
    tilingData->channels = C;
    tilingData->inputH = H_in;
    tilingData->inputW = W_in;
    tilingData->outputH = H_out;
    tilingData->outputW = W_out;
    tilingData->scaleH = scaleH;
    tilingData->scaleW = scaleW;
    // ...

    context->SetTilingKey(TILING_KEY_NORMAL);
    return ge::GRAPH_SUCCESS;
}

} // namespace optiling
```

---

<!-- @keywords: upsample_nearest3d, resize_bicubic_v2, grid_sample, ops-cv, 参考算子 -->
## 5. 标杆参考算子

### 主参考：upsample_nearest3d
- **路径**: `{workspace_root}/ops-cv/image/upsample_nearest3d/`
- **阅读要点**:
  - `op_host/arch35/upsample_nearest3d_tiling_arch35.cpp` — FindBest3DTiling 多核分配
  - SIMT 模式用于大规模并行
  - Scale 计算和坐标映射逻辑

### 辅参考：resize_bicubic_v2
- **路径**: `{workspace_root}/ops-cv/image/resize_bicubic_v2/`
- **差异点**: Bicubic 需要 4x4 邻域系数，UB 预算更大

### 辅参考：grid_sample
- **路径**: `{workspace_root}/ops-cv/image/grid_sample/`
- **差异点**: 坐标由额外的 grid tensor 提供，更接近 index pattern

---

<!-- @keywords: 空间维度tiling, 输入重叠, align_corners, NCHW, NHWC, grad算子, 原子加 -->
## 6. 模式专属陷阱

### 6.1 空间维度 tiling，不是元素数 tiling（致命）
```cpp
// 错误：按总元素数扁平化分配
int64_t total = N * C * H_out * W_out;
int64_t perCore = total / coreNum;

// 正确：按 N 和 H_out 维分配
FindBest2DTiling(N, H_out, coreNum, bestN, bestH);
```

### 6.2 输入区域可能有重叠
一个输出像素的邻域可能与相邻输出像素的邻域重叠。Kernel 需要处理输入行的复用和边界 padding。

### 6.3 align_corners 影响坐标映射
`align_corners=true` 和 `align_corners=false` 产生不同的 scale 值和坐标偏移。这是精度问题的常见来源。

### 6.4 NCHW vs NHWC layout
确认输入的 format（通常是 NCHW）。不同 format 会改变哪个维度是空间维度，影响 tiling 策略。

### 6.5 Grad 算子的 tiling 方向相反
Upsample 的 backward（grad）算子是"下采样"，tiling 策略可能不同——多个输出梯度映射到同一个输入梯度，需要原子加。
