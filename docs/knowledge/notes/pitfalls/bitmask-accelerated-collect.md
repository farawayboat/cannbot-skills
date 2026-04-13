---
name: Bitmask-accelerated collect for sparse threshold filtering
platform: 910b
verified: true
tags: [performance, verified, bitmask, collect, sparse]
---

# Bitmask 加速的稀疏收集

## 问题

从 UB 中的 4096 个元素中收集满足条件（如 >= threshold）的元素。满足条件的元素通常很少（如 0.5%~1%），但朴素方法逐元素检查每个元素。

## 朴素实现（慢）

```cpp
// 4096 次 GetValue + 比较，每个 ~10 cycles → ~27μs/tile
for (int j = 0; j < TILE; j++) {
    float val = fp32L.GetValue(j);
    if (val >= threshold) {
        output.SetValue(cnt++, val);
    }
}
```

## 优化实现

先向量化生成 bitmask，再只遍历非零字节：

```cpp
// Step 1: 向量化比较 → bitmask（~1μs）
Compares(cmpMask, fp32L, threshold, CMPMODE::GE, TILE);
PipeBarrier<PIPE_V>();

// Step 2: 只遍历非零字节（512 字节中通常只有 <5 个非零）
for (int byteIdx = 0; byteIdx < TILE / 8; byteIdx++) {
    uint8_t b = cmpMask.GetValue(byteIdx);
    if (b == 0) continue;  // 跳过 8 个元素
    for (int bit = 0; bit < 8; bit++) {
        if (b & (1 << bit)) {
            int j = byteIdx * 8 + bit;
            // 只对匹配元素做 GetValue
            float val = fp32L.GetValue(j);
            // ... collect ...
        }
    }
}
```

## 性能对比

| 方法 | 每 tile 耗时 | 说明 |
|------|-------------|------|
| 朴素 GetValue 循环 | ~27μs | 4096 次 GetValue + 分支 |
| bitmask + 字节级跳过 | ~3-5μs | 512 次字节读 + 稀疏 GetValue |

加速比取决于匹配密度。TopK 场景（0.5% 匹配率）下约 5-8x 加速。
