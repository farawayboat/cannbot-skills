---
name: Vectorized counting pattern for large-scale selection
description: Use Compares+Select+ReduceSum instead of scalar GetValue loops for counting elements matching a condition
type: pitfall
platform: 910b
verified: true
tags: [performance, verified, vectorization]
---

# 向量化计数模式：替代标量 GetValue 循环

## 症状

在 UB 中对大量元素做条件计数时，使用标量 `GetValue` + 分支循环，性能极差。例如统计 4096 个 fp32 元素中 >= threshold 的个数：

```cpp
// 慢：~27μs/tile，154M 元素需 ~50ms/核
int32_t count = 0;
for (int32_t j = 0; j < TILE; j++) {
    if (fp32L.GetValue(j) >= threshold) count++;
}
```

## 根因

`GetValue` 是标量操作，每次从 UB 读一个元素到标量寄存器，约 2-3 个周期/次。4096 次 GetValue + 分支判断 ≈ 27μs/tile。

## 解决方案

使用向量化 Compares + Select + ReduceSum 链：

```cpp
// 快：~3μs/tile，约 9x 加速
auto cmpMask = cmpBuf.Get<uint8_t>();                     // TILE/8 bytes
Compares(cmpMask, fp32L, threshold, CMPMODE::GE, TILE);   // 向量比较 → bitmask
auto indicator = indBuf.Get<float>();
Select(indicator, cmpMask, onesVec, 0.0f,                 // bitmask → 1.0/0.0
       SELMODE::VSEL_TENSOR_SCALAR_MODE, TILE);
auto tmp = tmpBuf.Get<float>();
ReduceSum(indicator, indicator, tmp, TILE);                // 求和 → count
PipeBarrier<PIPE_V>();
int32_t count = (int32_t)indicator.GetValue(0);
```

## 前置条件

- `onesVec`：预填充为 1.0f 的 LocalTensor（`Duplicate(onesVec, 1.0f, TILE)`)
- `cmpBuf`：至少 TILE/8 字节（bitmask）
- `indBuf`/`tmpBuf`：至少 TILE × sizeof(float) 字节

## 适用场景

- 大规模阈值筛选的计数阶段（如 TopK、Radix-Select）
- 任何需要统计满足条件的元素个数的向量化替代
