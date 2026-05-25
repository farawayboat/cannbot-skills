# MTE2 Preload（增强层 2）— Tiling 建模门禁与字段差量

> **本文件定位**：[`analysis.md`](analysis.md) **Step 4 增强层 2** 的"MTE2 预加载"建模知识。仅含 *Tiling 侧* 的门禁、字段差量、相似性判定。Kernel 主循环段 1/段 2/段 3 的指令时序、事件 SetFlag/WaitFlag 编排、伪代码请阅 [`ascendc-performance-best-practices/reference/matmul/mte2_preload_design.md`](../../../ascendc-performance-best-practices/reference/matmul/mte2_preload_design.md)。

> 本增强**与所有分支正交叠加**（含 StreamK，但收益有限），**零 TilingData 改动**——仅在 Kernel 侧改 MTE2 发射时序。建模产物的差异只体现在 *调度标志* `enableMte2Preload`。

---

## 1. 适用性门禁（建模前必过）

按顺序校验下列**四条门禁**。任一不过 → **不启用本增强**，保持上游分支基线 MTE2 时序。

```text
1. 前置：pingpong 双缓冲已启用
   上游 TilingData 中 nBufferNum ≥ 2 或 l1BufferNum ≥ 2
   └─ 否则 MTE2 Preload 无意义（不存在 PING/PONG），先走 pingpong 基线

2. K 循环次数足够
   kL1Iter = K / kL1 ≥ 2
   └─ 小 K 场景段 2 不触发，无收益

3. 指令队列阻塞风险（任一满足即可）
   a. 流水图显示 MTE2_PONG 起点 > MTE2_PING 终点（trace_core*.json 聚合）
   b. 各流水线 busy ≤ 60–70%，呈"pingpong 已开但吞吐未达理论"形态
   c. 单 kL1 内 (MTE1+MMAD)·iter1 ≥ 经验指令队列深度阈（≈ 32 条）
   d. kL1 已不能继续缩减
   └─ 全部不满足 → 阻塞概率低，收益 < 2%，不启用

4. MTE2 子类型 ≠ 真 bound（HBM 打满型）
   即：带宽利用率 < 85% 或 单次平均搬运量 < 20 KB
   └─ 真 HBM 打满 → 瓶颈在带宽不在发射，先上 A/B-Full-Load 或 baseK 调整
```

> 前置条件 1 未满足时应先走 [`ascendc-performance-best-practices`](../../../ascendc-performance-best-practices/) 的 pingpong 设计文档，再回头评估本增强。

---

## 2. 优化目标与收益

通过"首轮一次发两份 MTE2"的指令时序重排，使 **MTE2_PONG 提前发射在芯片指令队列深度内**，消除 PING/PONG 之间的发射阻塞 gap。

- 主指标：MTE2 段 cycle 下降（典型 −10% ~ −15%）
- 次指标：kernel 总 cycle 下降（典型 −3% ~ −10%，由 `mte2_ratio` 决定）
- 无精度损失、**无 L1 额外占用、无 Tiling 字段改动**

**净节省（近似）**：

$$
\frac{\Delta \mathrm{Cycle}_{\mathrm{MTE2}}}{\mathrm{Cycle}_{\mathrm{MTE2}}^{\mathrm{base}}} \approx \frac{C_{\mathrm{gap}}}{\mathrm{Cycle}_{\mathrm{MTE2\_PING}} + C_{\mathrm{gap}}}, \qquad C_{\mathrm{gap}} = \max(0, T_{\mathrm{inst}} - D_{\mathrm{queue}}) \cdot \overline{\mathrm{cycle}_{\mathrm{instr}}}
$$

经验值 `C_gap / Cycle_PING ∈ [0.1, 0.3]` ⇒ MTE2 段节省 10–23%；kernel 净节省再扣 1–3% 的 scalar/mte1 反噬。

> 详细 cycle 推导、典型实测（`M=1024, N=2048, K=4096` BF16：kernel 66.0μs → 63.3μs；MTE2 37.6μs → 32.7μs）见 [mte2_preload_design.md §1–2](../../../ascendc-performance-best-practices/reference/matmul/mte2_preload_design.md)。

---

## 3. Tiling 字段差量（vs 上游分支）

### 3.1 字段表（关键：全部不变）

| 字段 | SWAT / A-Full / B-Full / StreamK 基线 | 启用 MTE2 Preload | 差异 |
|------|----------------------------------------|------------------|------|
| `m`, `n`, `k`, `baseM`, `baseN`, `baseK` | 上游基线 | **相同** | — |
| `stepK` / `stepKa` / `stepKb` / `kL1` / `scaleKL1` | 上游基线 | **相同** | — |
| `nBufferNum` / `l1BufferNum`（≥ 2） | 上游基线 | **相同** | 前置条件 |
| `mTailTile` / `nTailTile` / `usedCoreNum` | 上游基线 | **相同** | — |
| `isAFullLoad` / `isBFullLoad` / `scaleL1BufferNum` / `scaleBufferNum` | 上游基线 | **相同** | — |
| `skSingleCoreK` / `tailInfo.kCnt` | StreamK 上游基线 | **相同** | — |
| **Kernel 调度标志** `enableMte2Preload`（非 TilingData 字段） | `false` | **`true`** | 编译期常量或 runtime 参数；不下发到 TilingData |

> **关键：本增强"零 Tiling 改动"**。建模报告只需显式标注"启用 MTE2 Preload"；下游策略/实施专家按 [mte2_preload_design.md §4](../../../ascendc-performance-best-practices/reference/matmul/mte2_preload_design.md) 改 Kernel 主循环。

### 3.2 与三层决策的组合矩阵

| 分支层 | 驻留层 | 增强 1（Scale 合并载入） | 增强 2（MTE2 Preload） |
|--------|--------|-------------------------|-----------------------|
| SWAT | — | 可选 | **可选（推荐）** |
| SWAT | A-Full-Load | 可选 | **可选（推荐）** |
| SWAT | B-Full-Load | 可选 | **可选（推荐）** |
| StreamK (SK) | — | ❌ 互斥 | 可选但收益 < 3% |
| StreamK (DP+SK) | — | ❌ 互斥 | 可选但收益 < 3% |

---

## 4. 与其他分支的叠加关系

| 叠加对象 | 兼容性 | 说明 |
|---------|-------|------|
| **pingpong 双缓冲**（前置） | ✅ 前置 | 否则本增强无意义 |
| **SWAT 机制 A/B/C** | ✅ 强兼容 | SWAT 改 `GetTileIdx` 顺序，不影响 MTE2 发射时序 |
| **A-Full-Load / B-Full-Load** | ✅ 兼容 | 全载侧首轮只搬一次；对侧仍 pingpong，可对对侧施加 Preload |
| **Scale 合并载入** | ✅（建议先合并再 Preload） | 合并载入减少 PING/PONG 间指令数 → 间接降低阻塞；仍阻塞则叠加 Preload 兜底 |
| **StreamK** | ✅ 但收益 < 3% | StreamK 下每核 MTE2 段天然够长，阻塞概率低 |
| **Scalar 瘦身 / 头开销优化** | ✅ 正交 | 不同流水线 |

> Kernel 侧主循环（含 A-Full-Load 叠加场景下 B 侧 PING/PONG 的段 1/段 2/段 3 切分、`MTE2_MTE1` 首轮双发 SetFlag、`MTE1_MTE2` Init 预置）的伪代码与事件编排细节见 [mte2_preload_design.md §4](../../../ascendc-performance-best-practices/reference/matmul/mte2_preload_design.md)。

---

## 5. 典型建模判定示例

### 5.1 M=1024, N=2048, K=4096（BF16，aicNum=32）→ 启用

```
门禁:
  1. pingpong 已启用 (nBufferNum=2)               ✔
  2. kL1Iter = 4096/256 = 16 ≥ 2                   ✔
  3. 流水图：MTE2_PONG 起点比 PING 终点延迟 ~1.1μs；
     各流水 busy ≤ 70%；指令数 48 > 32           ✔
  4. MTE2 带宽 ~75%，单次 ~16 KB（非 HBM 打满）   ✔
→ 启用

TilingData = SWAT 基线（baseM=baseN=256, baseK=64, kL1=256, stepK=2, nBufferNum=2, usedCoreNum=32）
Kernel 调度标志：enableMte2Preload = true
预期：MTE2 段 37.6 → 32.7μs (−13%); kernel 66.0 → 63.3μs (−4.1%)
```

### 5.2 M=N=K=256（BF16）→ 不启用

```
门禁 2: kL1Iter = 1 < 2 ✘ → 段 2 永不触发，收益=0，不启用
```

### 5.3 M=128, N=81920, K=4096（MXFP4 + A-Full-Load）→ 叠加

```
门禁:
  1. A-Full-Load 下 B 侧 pingpong 仍开            ✔
  2. kL1Iter = 16                                  ✔
  3. B 侧 PING/PONG 与 SWAT 同形指令阻塞            ✔
  4. 非 HBM 打满型                                 ✔
→ 叠加 Preload 在 B 侧

TilingData = A-Full-Load 基线（不变）
Kernel 调度标志：enableMte2Preload = true（作用于 B 侧 pingpong）
预期：在 170μs 基础上再 −3% ~ −5% → ~162-165μs
```

### 5.4 M=N=8192, K=2048（FP16 真 MTE2 bound）→ 不作首选

```
门禁 4: MTE2 带宽 92%，HBM 打满型 ✘
→ 先走 A/B-Full-Load 或 baseK 调整消化压力，再考虑叠加
```

---

## 6. 双流程 / 双 Tiling 相似性判定

| 判定项 | 相似条件 | 差异解释方向 |
|-------|---------|-------------|
| **TilingData 数值** | 与上游分支一致 | 本增强不引入任何 Tiling 数值差异；判定逻辑沿用上游分支 |
| **Kernel 外层 MTE2** | 含段 1（首轮首分片）+ 段 2（预取下一分片）两段判断 | 每轮统一搬一次 → 未启用；条件在但 `kL1Iter < 2` → 启用但不触发，应标注不适用 |
| **`MTE2_MTE1` 首轮 SetFlag 数量** | 首轮 `iter0==0` 发 2 次（PING + PONG） | 只发 1 次 → 未完全启用；多发但 `curL1BufId` 没切 → 数据覆写、精度错 |
| **`MTE1_MTE2` Init 预置** | 发 `SetFlag(0)` 与 `SetFlag(1)` 各 1 次 | 只预置 1 次 → 首轮段 1 会 hang |
| **段 2 边界** | 含 `iter0 + 1 < kL1TileNum` | 漏写 → 越界预取 → GM 非法访问 |
| **段 1/段 2 WaitFlag 位置** | 各段独立 `WaitFlag<MTE1_MTE2>`；消费在段 3 `WaitFlag<MTE2_MTE1>` | 位置错放 → hang 或精度错 |

---

## 7. 选型决策（与策略专家共享）

| 场景 | 建议 | 原因 |
|------|------|------|
| pingpong 未启用 | 先开 pingpong | 前置条件 |
| pingpong 已开，`kL1Iter==1` | 不开 | 段 2 不触发 |
| pingpong 已开，流水图有 PING/PONG gap | **开** | 直接命中信号 |
| pingpong 已开，各流水 busy ≤ 70% 准无 bound | **开** | 命中门禁 3b |
| pingpong 已开，真 MTE2 bound（HBM 打满） | 不作首选 | 瓶颈在带宽，先上 A/B-Full-Load |
| pingpong 已开，假 MTE2 bound（小数据块密集） | 先 Scale 合并载入，再叠加 Preload 兜底 | 合并载入减少指令数；Preload 消除剩余阻塞 |
| StreamK 分支 | 可叠加但收益 < 3% | StreamK 下 MTE2 段天然大 |

---

## 8. 自检清单

- [ ] 已确认上游分支（SWAT / A-Full / B-Full / StreamK）TilingData 已产出且 pingpong 已开（`nBufferNum ≥ 2` 或 `l1BufferNum ≥ 2`）
- [ ] 已校验 `kL1Iter = K/kL1 ≥ 2`
- [ ] 已根据流水图 / profiling 证据确认指令队列阻塞信号（§1 门禁 3 的 a/b/c/d 任一）
- [ ] 已确认 MTE2 子类型**不是真 bound（HBM 打满型）**
- [ ] 报告中显式标注 `Kernel 调度标志：enableMte2Preload = true / false` 及理由
- [ ] **TilingData 数值完全沿用上游分支**，不因本增强改动任何字段
- [ ] 输出中已指出实施专家应阅 [mte2_preload_design.md §4](../../../ascendc-performance-best-practices/reference/matmul/mte2_preload_design.md) 改 Kernel 段 1/段 2/段 3 三段结构

任一未达 → 返回"MTE2 Preload 在本 Shape 下不适用"，保持上游分支基线。

---

## 9. 参考

- 设计/Kernel 实施：[`ascendc-performance-best-practices/reference/matmul/mte2_preload_design.md`](../../../ascendc-performance-best-practices/reference/matmul/mte2_preload_design.md)
- 上游分支：[streamk_tiling.md](streamk_tiling.md) / [fullload_tiling.md](fullload_tiling.md)
- 可前置增强：[scale_coalescing_tiling.md](scale_coalescing_tiling.md)
