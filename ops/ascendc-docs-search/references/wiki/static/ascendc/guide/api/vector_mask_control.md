---
title: AscendC 基础API掩码控制与量化设置
ID: wiki_static_ascendc_guide_api_vector_mask_control
tags: [ascendc, api, mask, set-mask, reset-mask, deq-scale, counter-mode, normal-mode]
sources: ["raw/static/ascendc/asc-devkit/docs/api/context/SetMaskCount.md lines 1-50", "raw/static/ascendc/asc-devkit/docs/api/context/SetMaskNorm.md lines 1-50", "raw/static/ascendc/asc-devkit/docs/api/context/SetVectorMask.md lines 1-165", "raw/static/ascendc/asc-devkit/docs/api/context/ResetMask.md lines 1-44", "raw/static/ascendc/asc-devkit/docs/api/context/SetDeqScale.md lines 1-172"]
created: 2026-06-03
updated: 2026-06-03
---

# AscendC 基础API掩码控制与量化设置

本文汇总 AscendC 基础API中 5 个掩码控制与量化设置接口。掩码控制决定矢量计算哪些元素参与运算，量化设置配合 CastDeq/AddDeqRelu 等反量化融合接口。

## 掩码模式

AscendC Vector 计算支持两种 Mask 模式：

| 模式 | 说明 | 设置接口 |
|---|---|---|
| **Normal** | bit位掩码，逐bit控制元素是否参与计算 | `SetVectorMask(maskHigh, maskLow)` |
| **Counter** | 连续前N个元素参与计算 | `SetMaskCount()` 切入；`SetVectorMask(0, count)` 配置 |

**模式切换**：
- 默认为 Normal 模式
- `SetMaskCount()` → 切换到 Counter 模式
- `SetMaskNorm()` → 切换回 Normal 模式
- `ResetMask()` → 重置为全1掩码（Normal模式，所有元素参与）

## SetVectorMask — 设置掩码值

**Normal模式原型**：
```c++
void SetVectorMask(uint64_t maskHigh, uint64_t maskLow)
```
- maskHigh：高位128bit掩码
- maskLow：低位128bit掩码
- 共256bit，每个bit对应1个元素（half/float时bit粒度不同）

**Counter模式原型**：
```c++
void SetVectorMask(uint64_t maskHigh = 0, uint64_t maskLow)
```
- maskHigh置0
- maskLow = 参与计算的元素个数

**流水类型**：`PIPE_S`（非PIPE_V，是配置类指令）

## SetMaskCount / SetMaskNorm / ResetMask

| 接口 | 功能 | 流水 |
|---|---|---|
| `SetMaskCount()` | 切换到Counter模式 | PIPE_S |
| `SetMaskNorm()` | 切换回Normal模式 | PIPE_S |
| `ResetMask()` | 重置掩码为全1（所有元素参与计算） | PIPE_S |

**使用模式**：
```c++
SetMaskCount();                          // 切Counter模式
SetVectorMask(0, actualCount);           // 设置前N个元素
// ... 矢量计算
SetMaskNorm();                           // 切回Normal模式
SetVectorMask(maskHigh, maskLow);        // 恢复bit掩码
```

## SetDeqScale — 反量化缩放因子设置

为 CastDeq/AddDeqRelu/MulCastDeq 等反量化融合接口设置 scale 值。

**3种函数原型**：
1. half scale（CastDeq s322f16）：`void SetDeqScale(half deqScale)`
2. float+offset+signMode（CastDeq isVecDeq=false）：`void SetDeqScale(float deqScale, float deqOffset, int8_t signMode)`
3. LocalTensor+vdeqInfo（isVecDeq=true，per-token量化）：`void SetDeqScale(LocalTensor<float>& deqScale, LocalTensor<float>& deqOffset, int8_t signMode, const DeqVadInfo& vadInfo)` — per-token反量化

**signMode 参数**：
- 0：量化src为有符号（int32→float）
- 1：量化src为无符号（uint32→float）

**配合接口**：
- `CastDeq`：Cast + 反量化融合
- `AddDeqRelu`：Add + 反量化 + Relu融合
- `MulCastDeq`：Mul + Cast反量化融合

## 与其他API的关系

- 矢量融合运算（CastDeq/AddDeqRelu等）：[[wiki/static/ascendc/guide/api/vector_fusion.md]]
- 精度转换：[[wiki/static/ascendc/guide/api/vector_cast.md]]
- 归约运算（掩码配合）：[[wiki/static/ascendc/guide/api/vector_reduce.md]]
- C API UB层Mask控制：[[wiki/static/ascendc/guide/api/c_api_vector_compute_mask_sort_dequant_format.md]]
- 高阶API量化：[[wiki/static/ascendc/guide/api/high_quantize.md]]
- C API基础设施（atomic/struct）：[[wiki/static/ascendc/guide/api/c_api_infra.md]]

## 参考文档

- [[raw/static/ascendc/asc-devkit/docs/api/context/SetVectorMask.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/SetMaskCount.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/SetMaskNorm.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/ResetMask.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/SetDeqScale.md]]