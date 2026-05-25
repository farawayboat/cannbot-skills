# MatMul 族 Tiling 理论建模

> MatMul 族（matmul / matmul_a16w16 / matmul_mxfp4 / matmul_mxfp8 / batch_matmul / group_matmul）Tiling 建模入口。
> 按 **找相似变体 → 进入变体目录 → SWAT/全载/StreamK 算法选择** 三层递进。

---

## 1. 路由流程

```
给定：算子名 + Shape + dtype

Step 0 — 找相似变体：
  ├─ dtype = FP16/BF16, 无 Scale, 无 batch/group → a16w16/
  ├─ dtype = FP4/FP8, 有 per-group Scale         → mxfp4/
  ├─ 有 batch 维 (B, M, K) × (B, K, N)           → batch_matmul/
  ├─ 有 group 维 (g groups, M_i 不等)             → group_matmul/
  └─ 未匹配 → 找最相似的已知变体，参考其 tiling 实现，标注差异

Step 1 — 算法选择（在各变体目录内）：
  ├─ SWAT（默认基线）           → <variant>/swat.md
  ├─ FullLoad（A/B 驻留 L1）    → <variant>/fullload.md
  └─ StreamK（K 轴切分多核）     → <variant>/streamk.md
```

---

## 2. 变体速查

| 变体 | dtype | Scale | 特有维度 | 目录 |
|------|-------|-------|---------|------|
| matmul_a16w16 | FP16/BF16 (2B) | 无 | — | [a16w16/](a16w16/) |
| matmul_mxfp4/8 | FP4(0.5B) / FP8(1B) | per-group=32 | — | [mxfp4/](mxfp4/) |
| batch_matmul | 随子路径 | 随子路径 | batch (B) | [batch_matmul/](batch_matmul/) |
| group_matmul | 随子路径 | 随子路径 | group (g) | [group_matmul/](group_matmul/) |

---

## 3. 算法选择决策树

```
给定变体 + Shape (M, K, N, [B/g])

Step 1 — StreamK 判定
  ├─ 门禁通过 → streamk.md
  │   （K 轴切分给多核，l1BufferNum=2, l0cDB=1 强制）
  └─ 不通过 → 进入 Step 2

Step 2 — FullLoad 判定
  ├─ 门禁通过 → fullload.md
  │   （A 或 B 全载驻留 L1，isAFullLoad/isBFullLoad 互斥）
  └─ 不通过 → SWAT 流式基线（swat.md）
```

> **互斥**：StreamK ⊥ FullLoad（StreamK 下 K 分散到多核，驻留语义失效）。
> batch_matmul (B≥2) 和 group_matmul 默认不启用 StreamK。

---

## 4. 共享字段参考

跨变体字段语义定义见 [tiling-fields.md](tiling-fields.md)。
