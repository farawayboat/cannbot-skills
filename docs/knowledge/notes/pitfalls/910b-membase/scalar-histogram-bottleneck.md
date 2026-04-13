---
name: Scatter-add histogram is inherently scalar on DaVinci
description: Building histograms via GetValue + array increment cannot be vectorized; use vectorized binary search as alternative for threshold finding
type: pitfall
platform: 910b
verified: true
tags: [performance, verified]
---

# P: 标量直方图是 DaVinci 上的性能瓶颈

## 现象

逐元素提取 bf16/fp32 值，取高字节作为桶号，对 localHist[bucket]++ 的操作本质上是 scatter-add，无法向量化。

```cpp
// 每个元素 ~6ns (GetValue + bit extract + array increment)
for (int j = 0; j < 4096; j++) {
    float val = fp32L.GetValue(j);
    uint32_t fb = *reinterpret_cast<uint32_t*>(&val);
    localHist[(uint8_t)(fb >> 24)]++;
}
```

4096 元素/tile × 942 tiles/core ≈ 3.86M 次 GetValue → ~25ms/核。这是 Radix-Select 算法在 910B 上的主要瓶颈。

## 替代方案

1. **向量化二分搜索**: 用 Compares+ReduceSum 做 count(>= threshold)，通过二分搜索找阈值。每轮 ~0.5ms（tile-skip 后），~11 轮 ≈ 6ms，比标量直方图快 4x
2. **TopK API**: 硬件 TopK 指令 ~10ms 处理 154M 元素，比标量扫描快且输出有序
3. **如果必须做直方图**: 在 bf16 候选（通过 TopK 预筛后的 2.4M 元素）上做，而非全量数据
