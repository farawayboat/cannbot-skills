---
title: AscendC 高阶量化操作API
ID: wiki_static_ascendc_guide_api_high_quantize
tags: [ascendc, api, quantize, dequantize, antiquantize]
sources: ["raw/static/ascendc/asc-devkit/docs/api/context/AntiQuantize.md", "raw/static/ascendc/asc-devkit/docs/api/context/AscendAntiQuant.md", "raw/static/ascendc/asc-devkit/docs/api/context/Dequantize.md", "raw/static/ascendc/asc-devkit/docs/api/context/AscendDequant.md", "raw/static/ascendc/asc-devkit/docs/api/context/Quantize.md", "raw/static/ascendc/asc-devkit/docs/api/context/AscendQuant.md"]
created: 2026-06-03
updated: 2026-06-03
---

# AscendC 高阶量化操作API

量化操作API提供三对量化/反量化/伪量化接口，每对包含标准版和 **Ascend** 版。量化（Quantize）将浮点转为整数，反量化（Dequantize）将整数转为浮点，伪量化（AntiQuantize）将低精度整数伪量化为浮点。

## API 总览

| 接口对 | 标准版 | Ascend版 | 运算方向 |
|--------|--------|----------|----------|
| 量化 | Quantize | AscendQuant | float/half → int8_t |
| 反量化 | Dequantize | AscendDequant | int32_t → half/float |
| 伪量化 | AntiQuantize | AscendAntiQuant | int8_t → half |

> **推荐使用标准版**（AntiQuantize/Dequantize/Quantize），接口形式更统一。Ascend版为旧版接口，功能类似但形式不同。

## AntiQuantize / AscendAntiQuant（伪量化）

将低精度整数（int8_t等）伪量化为浮点（half），支持4种量化策略：

```cpp
// AntiQuantize（推荐）
template <const AntiQuantizeConfig& config, typename DstT, typename SrcT, typename ScaleT, typename OffsetT>
void AntiQuantize(dstTensor, srcTensor, scale, offset, sharedTmpBuffer, params);
```

| 策略 | scale/offset shape | 说明 |
|------|-------------------|------|
| PER_TENSOR | [1] | 按张量量化，scale/offset 为标量 |
| PER_CHANNEL | [1, n] | 按通道量化，每个channel独立参数 |
| PER_TOKEN | [m, 1] | 按token量化，每组token共享参数 |
| PER_GROUP | 动态 | 按组量化，每groupSize个元素共享参数 |

- **AntiQuantizeConfig**：控制量化场景和kDim方向
- 支持 fp4x2_e2m1_t/fp4x2_e1m2_t（float4场景）和 int8_t/hifloat8_t/fp8_e5m2_t/fp8_e4m3fn_t（b8场景）
- **最多支持二维数据输入**

## Dequantize / AscendDequant（反量化）

将 int32_t 反量化为 half/float：

```cpp
template <typename DstT, typename SrcT>
void Dequantize(dstTensor, srcTensor, scale, sharedTmpBuffer, calCount);
```

- scale 可为标量或矢量（LocalTensor）
- **计算公式**：`dst = src * scale + offset`（offset可选）

## Quantize / AscendQuant（量化）

将 half/float 量化为 int8_t：

```cpp
template <typename DstT, typename SrcT>
void Quantize(dstTensor, srcTensor, scale, offset, sharedTmpBuffer, calCount);
```

- **计算公式**：`dst = round(src / scale + offset)` → clamp到int8_t范围

## 平台支持

| 接口 | 950PR/DT | A2/A3 | Kirin |
|------|----------|-------|-------|
| AntiQuantize | Yes | No | No |
| AscendAntiQuant | Yes | Yes | Yes |
| Dequantize | Yes | Yes | Yes |
| AscendDequant | Yes | Yes | Yes |
| Quantize | Yes | Yes | Yes |
| AscendQuant | Yes | Yes | Yes |

> AntiQuantize 仅支持 950PR/DT，AscendAntiQuant 支持更多平台。

## 约束说明

- LocalTensor 起始地址 **32字节对齐**
- AntiQuantize 最多二维输入
- Dequantize：scale/offset 的 shape 需与量化策略匹配
- Quantize：输出被 clamp 到 int8_t 范围 [-128, 127]
- scale 不能为0

## 与其他API的关系

- 基础 Cast 精度转换见 [[wiki/static/ascendc/guide/api/vector_cast.md]]
- CastDequant/AddDeqRelu 等融合量化见 [[wiki/static/ascendc/guide/api/vector_fusion.md]]
- Norm 归一化见 [[wiki/static/ascendc/guide/api/high_norm.md]]

## 参考文档

- [[raw/static/ascendc/asc-devkit/docs/api/context/AntiQuantize.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/AscendAntiQuant.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/Dequantize.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/AscendDequant.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/Quantize.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/AscendQuant.md]]