<!-- @file: tiling_pattern_interpolation.md
     @topic: tiling, interpolation, bilinear, upsample
     @agents: master_agent
     @platform: ascend910b -->
# Tiling Pattern: Interpolation (ascend910b)

> 910b implementation follows membase convention. Interpolation tiling on ascend910b uses hand-written tiling with membase paradigm.

<!-- @keywords: upsample, bilinear, bicubic, nearest, resize, grid_sample, interpolation, 上下采样 -->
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

<!-- @keywords: 手写tiling, nearest, bilinear, bicubic, 邻域系数 -->
## 2. 框架 vs 手写决策

| 场景 | 方案 | 说明 |
|------|------|------|
| 所有 interpolation 算子 | **手写 tiling** | 无框架支持 |
| nearest 模式（最简单） | 手写但简化 | 无邻域系数，只需坐标映射 |
| bilinear / bicubic | 手写 | 需要邻域系数预计算 |

---

<!-- @keywords: 空间维度, H_out, W_out, FindBest2DTiling, ComputeScale, align_corners, scaleH, scaleW, BEGIN_TILING_DATA_DEF -->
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
坐标缓存: W_out * sizeof(float) * 2          // 坐标 + 权重
系数缓存: W_out * sizeof(float) * kernel_size // 邻域插值系数
```

### 3.4 TilingData 结构模板

ascend910b 使用 `BEGIN_TILING_DATA_DEF` 宏：

```cpp
// op_host/<op>_tiling.h
BEGIN_TILING_DATA_DEF(UpsampleTilingData)
    TILING_DATA_FIELD_DEF(int64_t, batchSize);
    TILING_DATA_FIELD_DEF(int64_t, channels);
    TILING_DATA_FIELD_DEF(int64_t, inputH);
    TILING_DATA_FIELD_DEF(int64_t, inputW);
    TILING_DATA_FIELD_DEF(int64_t, outputH);
    TILING_DATA_FIELD_DEF(int64_t, outputW);
    TILING_DATA_FIELD_DEF(float, scaleH);
    TILING_DATA_FIELD_DEF(float, scaleW);
    TILING_DATA_FIELD_DEF(int32_t, alignCorners);
    TILING_DATA_FIELD_DEF(int64_t, usedCore);
    TILING_DATA_FIELD_DEF(int64_t, nPerCore);
    TILING_DATA_FIELD_DEF(int64_t, hPerCore);
    TILING_DATA_FIELD_DEF(int64_t, tailHPerCore);
    TILING_DATA_FIELD_DEF(int64_t, ubTileH);
    TILING_DATA_FIELD_DEF(int64_t, ubTileW);
END_TILING_DATA_DEF;
```

### 3.5 TilingKey 编码

通常按插值模式 + 特殊条件编码：
```cpp
constexpr int64_t TILING_KEY_NEAREST_NORMAL = 30001;
constexpr int64_t TILING_KEY_BILINEAR_NORMAL = 20001;
constexpr int64_t TILING_KEY_BICUBIC_NORMAL = 10001;
```

---

<!-- @keywords: TilingForUpsample, GetInputShape, GetOutputShape, set_batchSize, set_scaleH, SetBlockDim -->
## 4. Host Tiling 实现模板

### 4.1 ascend910b — `_tiling.cpp`

```cpp
#include "<op_name>_tiling.h"
#include "tiling/tiling_api.h"
#include "tiling/platform/platform_ascendc.h"

namespace optiling {

constexpr int64_t ONE_BLOCK_SIZE = 32;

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
    int64_t coreNum = ascendcPlatform.GetCoreNum();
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

    // 6. 填充 TilingData（使用 set_ 方法）
    auto* tilingData = context->GetTilingData<UpsampleTilingData>();
    tilingData->set_batchSize(N);
    tilingData->set_channels(C);
    tilingData->set_inputH(H_in);
    tilingData->set_inputW(W_in);
    tilingData->set_outputH(H_out);
    tilingData->set_outputW(W_out);
    tilingData->set_scaleH(scaleH);
    tilingData->set_scaleW(scaleW);
    // ...

    context->SetTilingKey(TILING_KEY_NEAREST_NORMAL);
    return ge::GRAPH_SUCCESS;
}

} // namespace optiling
```

---

<!-- @keywords: upsample_nearest3d, resize_bicubic_v2, grid_sample, ops-cv, 参考算子 -->
## 5. 标杆参考算子

### 主参考：upsample_nearest3d（membase 版本）
- **路径**: `{workspace_root}/ops-cv/image/upsample_nearest3d/`
- **阅读要点**:
  - 查找 `op_host/<op>_tiling.cpp`（membase tiling，如有）
  - Scale 计算和坐标映射逻辑

### 辅参考：resize_bicubic_v2
- **路径**: `{workspace_root}/ops-cv/image/resize_bicubic_v2/`
- **差异点**: Bicubic 需要 4x4 邻域系数，UB 预算更大

### 辅参考：grid_sample
- **路径**: `{workspace_root}/ops-cv/image/grid_sample/`
- **差异点**: 坐标由额外的 grid tensor 提供

---

<!-- @keywords: 空间维度tiling, align_corners, NCHW, NHWC, grad, 原子加, set_ -->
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
`align_corners=true` 和 `align_corners=false` 产生不同的 scale 值。这是精度问题的常见来源。

### 6.4 NCHW vs NHWC layout
确认输入的 format。不同 format 会改变哪个维度是空间维度，影响 tiling 策略。

### 6.5 Grad 算子的 tiling 方向相反
Upsample 的 backward（grad）算子是"下采样"，多个输出梯度映射到同一个输入梯度，需要原子加。

### 6.6 TilingData 使用 set_ 方法
ascend910b 的 `BEGIN_TILING_DATA_DEF` 生成 setter，**不能**直接赋值字段。Kernel 侧通过 `GET_TILING_DATA` 宏读取。
