# matmul_mxfp4/mxfp8 — StreamK Tiling

> 门禁框架和函数链同 [a16w16 StreamK](../a16w16/streamk.md)。差异仅在 dtype 宽度影响 K 阈值，以及 Scale 在 StreamK 下的处理。

---

## 1. 门禁条件

门禁公式与 a16w16 完全一致，但 `sizeof(dtype_AB)` 不同，导致 K 阈值不同。

| 子模式 | 判定条件 |
|--------|---------|
| **SK** | `Align(K, 256) ≥ max(8192, aicNum×256) / sizeof(dtype_AB)` 且 `mCnt×nCnt ≤ aicNum/2` |
| **DP+SK** | `M%256==0 ∧ N%256==0` ∧ `K ≥ max(8192, aicNum×128) / sizeof(dtype_AB)` ∧ `mCnt×nCnt ≥ aicNum` ∧ `(mCnt×nCnt) % aicNum ∈ (0, aicNum/2]` |

**dtype 对 K 阈值的影响**：

| dtype | sizeof | K 阈值 (SK, aicNum=32) | 命中难度 |
|-------|--------|------------------------|---------|
| FP16 (a16w16) | 2B | `max(8192, 8192) / 2 = 4096` | 基准 |
| FP8 (mxfp8) | 1B | `max(8192, 8192) / 1 = 8192` | 更难 |
| FP4 (mxfp4) | 0.5B | `max(8192, 8192) / 0.5 = 16384` | 最难 |

mxfp4 虽然数据量更小（更容易满足 L1 容量），但 K 阈值反而更高（更难命中 StreamK）。这是因为 StreamK 的 K 阈值是按元素个数衡量的，而非字节数。这体现了不同优化策略之间的非单调关系：dtype 对 FullLoad 和 StreamK 的影响方向可能相反。

---

## 2. Host 函数链差异

全程同 [a16w16 StreamK §2](../a16w16/streamk.md#2-host-tiling-完整函数链)，差异点：

### 2.1 `CalBaseK`

对齐值和上限都由 dtype 宽度决定。mxfp4 的 baseKAlignValue 高达 256（因为 128/0.5=256），mxfp8 为 128。

```
baseKAlignValue = 128 / sizeof(dtype_AB)    # mxfp4: 256, mxfp8: 128
kValueMax = FloorAlign(l0aSize / DB_SIZE / sizeof(dtype_AB) / max(baseM, baseN),
                       baseKAlignValue)
baseK = min(singleCoreK, kValueMax)
```

### 2.2 Scale 在 StreamK 下的处理

StreamK 把 K 切给多核后，每个核处理的 K 段变短。Scale 段也相应变短，但每段的绝对大小可能仍然 >= 20KB（因为 K 段本身很长）。因此 StreamK 下不需要 Scale 合并载入增强 —— Scale 段天然够大。

---

## 3. 字段差量

| 字段 | 修改 |
|------|------|
| `skSingleCoreK` | 同 a16w16 推导，K 阈值按 sizeof(dtype_AB) 调整 |
| `kL1` | `baseK × min(stepKa, stepKb, STEPKA_THRESHOLD=4)` |
| `l1BufferNum` | 强制 2 |
| `l0cDB` | 强制 1 |
| `scaleFactorA/B` | StreamK 下 Scale 段天然 ≥ 20KB，无需额外处理 |
| `mBaseTailSplitCnt/nBaseTailSplitCnt` | 强制 1（关闭 SWAT 机制 B） |

---

## 4. Workspace

```
aicNum × 256² × sizeof(FP32) + RPC_WORKSIZE × MB_SIZE
```

---

## 5. 约束

- FullLoad 跳过（语义互斥）
- 须同时产出 SWAT 基线 TilingData 对照
- mxfp4 的 K 阈值最高（sizeof=0.5B），StreamK 命中率低于 mxfp8
