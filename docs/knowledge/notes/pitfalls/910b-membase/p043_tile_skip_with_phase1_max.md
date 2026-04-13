---
name: Tile-skip optimization using Phase 1 metadata
platform: 910b
type: pitfall
verified: true
tags: [performance, verified, optimization]
---

# Tile-Skip: 利用 Phase 1 元数据跳过冷 tile

## 问题

对大规模数据做多轮阈值扫描（如二分搜索），每轮都扫描全部 tile 非常耗时。但大多数 tile 不包含任何 >= 当前阈值的元素，完全是浪费。

## 解决方案

在前序阶段（如 TopK）记录每个 tile 的最大值，后续阶段根据 tileMax < threshold 跳过整个 tile。

```cpp
// Phase 1: 为每个 tile 写 1 个标量 max 到 workspace
float rowMax = dstV.GetValue(0);  // 当前 tile TopK 结果的第一个值 = tile 最大值
tileMaxWs[gRow * kAligned] = rowMax;

// Phase 3: 先按当前分配顺序预加载 tileMax，再决定是否跳过
for (int r = 0; r < myRowCount; r++) {
    int32_t gRow = blockIdx + r * numCores;  // 交错分配示例；连续分配时换成对应 gRow
    tileMax[r] = tileMaxWs[gRow * kAligned];
    if (tileMax[r] < threshold) continue;   // 跳过冷 tile
    // ... 扫描热 tile ...
}
```

## 效果

对抗数据（200 热 tile / 37661 总 tile）：
- 不跳过: 每次 VectorCount 扫 ~942 tiles/核 ≈ 5ms
- 跳过后: 每次 VectorCount 扫 ~5 tiles/核 ≈ 0.03ms

## 注意
- tileMax 需要在前序阶段就写入 workspace，后续阶段通过 DataCopy 读取
- 如果使用交错 tile 分配（核 c 处理 tile c, c+40, c+80...），需要在交错顺序下读取 tileMax
