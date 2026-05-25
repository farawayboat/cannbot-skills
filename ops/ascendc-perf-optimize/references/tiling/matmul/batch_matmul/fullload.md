# batch_matmul — FullLoad 驻留 Tiling

> 门禁框架同对应 dtype 子路径的 FullLoad（[a16w16](../a16w16/fullload.md) 或 [mxfp4](../mxfp4/fullload.md)）。
> 关键适配：**按单 batch 判定门禁，Bytes_side 不乘 B**。

---

## 1. 门禁适配

每个 batch 在核上是独立处理的。一个核可能先后处理多个 batch，每处理一个 batch 时 L1 都会被重新填充。因此 FullLoad 的门禁只需按单个 batch 来判定 —— 不需要考虑 B 有多大。

五条门禁与对应 dtype 子路径一致，batch 维度适配如下：

1. **非 StreamK** — B≥2 默认不启用 StreamK（batch 维与 K 切核冲突），自然满足
2. **Bytes_side** — 按单 batch 的 baseM/baseN 计算，**不乘 B**。因为每个 batch 是独立处理的，L1 内同一时刻只有一个 batch 的数据
3. **T ≥ 2** — 按单 batch 的对侧循环次数。即使 B 很大，如果单个 batch 的 M 很小（T=1），全载也无收益
4. **多核排布** — 按 M×N 维度计算（不含 B），因为 batch 维的并行是独立的
5. **流水健康度** — Bytes_opp ≥ 20KB，同单 matmul

---

## 2. 字段差量

| 字段 | 修改 |
|------|------|
| `isAFullLoad` / `isBFullLoad` | 同单 matmul 规则，按单 batch 判定 |
| 全载侧 `stepK` | `CeilDiv(K, baseK)` |
| `singleCoreBatch` | 不变（batch 维不受全载影响） |
| Scale 退化（mx 子路径） | 同 [mxfp4 FullLoad](../mxfp4/fullload.md#2-scale-退化规则) |

---

## 3. 约束

- 每个 batch 独立全载，batch 间切换时需要重新加载 L1（重新搬入小矩阵）
- 如果 batch 很大而 M 或 N 很小，全载的收益会乘以 B（每个 batch 都节省 MTE2 搬移），这是最理想的场景
