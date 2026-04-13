---
type: pitfall
platform: 910b
tags: [performance, load-balance, multi-core, tile-assignment]
verified: true
---

# P043: 交错 Tile 分配解决多核负载不均

## 问题

多核并行处理 tile 时，连续分配（Core 0 处理 tiles 0~941，Core 1 处理 tiles 942~1883，...）在数据分布不均时导致严重的负载倾斜。

**典型场景**：TopK 算子的二分搜索阶段，只有"热 tile"需要扫描。若热 tile 集中在一小段范围（如 tiles 100~299），连续分配下 Core 0 处理全部 200 个热 tile，其余 39 核空闲。

实测影响：对抗性数据下单次 VectorCount 从 ~0.5ms（均匀分配）退化到 ~5ms（单核瓶颈），11 轮二分搜索导致回退路径慢 55ms。

## 解决方案

关键阶段（尤其是多轮迭代的阶段）使用交错分配替代连续分配：

```cpp
// 连续分配（默认）: Core 0 → tile 0~941, Core 1 → tile 942~1883, ...
int32_t gRow = myRowStart + r;

// 交错分配: Core 0 → tile 0,40,80,...  Core 1 → tile 1,41,81,...
int32_t gRow = blockIdx + r * numCores;
```

## 注意事项

1. **阶段间数据一致性**: 如果 Phase 1 用连续分配写入 workspace，Phase 3 用交错分配读取，tile 数据的 GM 位置以 gRow（全局 tile 索引）寻址，不依赖 Core 本地偏移。两种分配方式可混用，只要寻址基于全局 tile 号。

2. **tileMax skip 需配套调整**: 交错分配时 tileMax 数组的索引不再对应连续 tile，预加载时需按交错顺序从 workspace 读取：
```cpp
for (int32_t r = 0; r < myRowCount; r++) {
    int32_t gRow = blockIdx + r * numCores;
    wsOff = gRow * kAligned;
    tileMax[r] = wsVal[wsOff]; // 从 Phase 1 workspace 读该 tile 的 max
}
```

3. **不影响正确性**: 只影响负载均衡，最终结果与分配方式无关（每个 tile 的计算是独立的）。

## 量化效果

| 场景 | 连续分配 | 交错分配 |
|------|---------|---------|
| 对抗数据 (200 热 tile / 37661 总) | 28.8ms | 11.8ms |
| 均匀数据 | 差异极小 | 差异极小 |
