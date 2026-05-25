# group_matmul — FullLoad 驻留 Tiling

> split-M 路径可叠加 FullLoad。split-N 路径不叠加（N 段已切到 ≤256，相当于天然的 B 侧小矩阵）。

---

## 1. 门禁条件（split-M）

门禁框架同对应 dtype 子路径的 FullLoad（[a16w16](../a16w16/fullload.md) 或 [mxfp4](../mxfp4/fullload.md)）。group 维度的适配：

1. **非 StreamK** — group_matmul 默认不启用 StreamK
2. **Bytes_side** — 按单个 group 的 M_i 计算。不同 group 的 M_i 不同，保守起见按**最大 M_i** 判定（如果最大的 group 都放不下，较小的 group 更放不下）
3. **T ≥ 2** — 按最大 M_i 对应的 group 计算对侧循环次数
4. **多核排布** — split-M 下各 group 独立判定。一个核可能负责多个 group 的 M 段，全载在 group 间需要重载 L1
5. **流水健康度** — Bytes_opp ≥ 20KB

---

## 2. 字段差量

| 字段 | 修改 |
|------|------|
| `isAFullLoad` / `isBFullLoad` | 同单 matmul 规则 |
| 全载侧 `stepK` | `CeilDiv(K, baseK)`（各 group K 轴相同） |
| `kAL1` / `kBL1` | 全载侧 = baseK × CeilDiv(K, baseK) |
| Scale 退化 | 同 [mxfp4 FullLoad](../mxfp4/fullload.md#2-scale-退化规则) |
| `groupListGm` | 不变 |

---

## 3. split-N 路径：不叠加

split-N 下 N 方向已经切成 ≤256 的小段，B 矩阵天然很小，不需要全载。此外 split-N 的 TilingData 结构与 FullLoad 的字段集不兼容。
