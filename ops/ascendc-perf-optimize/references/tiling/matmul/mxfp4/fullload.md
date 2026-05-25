# matmul_mxfp4/mxfp8 — FullLoad 驻留 Tiling

> 门禁框架同 [a16w16 FullLoad](../a16w16/fullload.md)。核心差异：Scale 数据随小侧矩阵一起全载，全载侧的 Scale 因子退化为 1。

---

## 1. 门禁条件（五条）

五条门禁与 a16w16 相同的框架，但门禁 2 的 Bytes_side 计算必须**包含 Scale 数据**。Scale 虽然占比小（约 1/32），但在 L1 紧张的边缘场景下可能是"压死骆驼的最后一根稻草"。

```
1. 非 StreamK 分支

2. 小侧矩阵容量（含 Scale，至少一侧通过）:
   Bytes_A = baseM × Align(K, c0) × |dtype_A|
           + baseM × CeilDiv(K, 32) × |dtype_scale|     # ★ Scale 参与容量计算
   Bytes_B = Align(K, c0) × baseN × |dtype_B|
           + CeilDiv(K, 32) × baseN × |dtype_scale|
   条件: min(Bytes_A, Bytes_B) × 2 ≤ L1_SIZE

3. 对侧循环次数 T ≥ 2
   T_A = N / (usedCoreNum × baseN)
   T_B = M / (usedCoreNum × baseM)

4. 多核排布: 全载侧 blockCnt ≤ 4, aicNum % blockCnt == 0

5. 流水健康度: Bytes_opp ≥ 20 KB
```

---

## 2. Scale 退化规则

这是 mxfp4/mxfp8 FullLoad 与 a16w16 FullLoad 最关键的差异。

当 A-Full-Load 启用时，A 矩阵全 K 驻留 L1，ScaleA 自然也随 A 一起驻留 —— 不需要复用，scaleFactorA 直接置 1。B 侧的 Scale 仍然流式复用，由剩余 L1 空间决定复用因子。

| 路径 | scaleFactorA | scaleFactorB |
|------|:-----------:|:-----------:|
| A-Full-Load | **1** (ScaleA 随 A 全载) | 由剩余 L1 反推 |
| B-Full-Load | 由剩余 L1 反推 | **1** (ScaleB 随 B 全载) |
| SWAT | §4.2 对称推导 | §4.2 对称推导 |

---

## 3. 字段差量（相对 mxfp4 SWAT 基线）

相比 a16w16 FullLoad，这里多了 Scale 字段的处理。全载侧的 Scale 因子退化为 1，scaleKL1 也需要重新计算。

| 字段 | A-Full-Load | B-Full-Load |
|------|------------|------------|
| `stepKa` | **CeilDiv(K, baseK)** | 由剩余 L1 反推 |
| `stepKb` | 由剩余 L1 反推 | **CeilDiv(K, baseK)** |
| `scaleFactorA` | **1** | 由剩余 L1 反推 |
| `scaleFactorB` | 由剩余 L1 反推 | **1** |
| `scaleKL1` | `min(1×stepKa×baseK, factorB×stepKb×baseK)` | `min(factorA×stepKa×baseK, 1×stepKb×baseK)` |
| `isAFullLoad` | **true** | false |
| `isBFullLoad` | false | **true** |
| 全载侧 `mTailTile`/`nTailTile` | **强制 1** | **强制 1** |

---

## 4. L1 预算不等式（A-Full-Load, 含 Scale）

相比 a16w16 的 L1 预算，这里多了 ScaleA 驻留和 ScaleB pingpong 两项。Scale 的绝对字节数不大，但当 L1 紧张时，这几 KB 可能就是过和不过的区别。

```
baseM × Align(K, c0) × |dtype_A|                        # A 数据驻留
+ baseM × CeilDiv(K, 32) × |dtype_scale|                # ScaleA 驻留（随 A 全载）
+ (baseN × stepKb × baseK × |dtype_B|) × nBufferNum     # B 数据流式 pingpong
+ baseN × CeilDiv(scaleKL1, 32) × 2                     # ScaleB pingpong
≤ L1_SIZE
```

---

## 5. mxfp4 vs mxfp8 差异

由于 FP4 (0.5B) 的元素比 FP8 (1B) 小一半，mxfp4 在门禁 2 的容量计算中更容易通过。同样的 Shape，mxfp4 可能满足 FullLoad 条件，而 mxfp8 不能 —— 这是 dtype 选择对 Tiling 策略的间接影响。

---

## 6. 选型决策

| 场景 | 策略 |
|------|------|
| 两侧 > L1/2 (含 Scale) | SWAT |
| 小侧 ≤ L1/2, T=1 | SWAT |
| 小侧 ≤ L1/2, T≥2, MTE2 bound (≥85%) | **FullLoad**（Scale 随数据侧退化） |
| 已走 StreamK | 不叠加 |
