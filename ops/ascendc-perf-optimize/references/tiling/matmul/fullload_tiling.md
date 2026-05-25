# A-Full-Load / B-Full-Load 分支 — Tiling 建模门禁与字段差量

> **本文件定位**：[`analysis.md`](analysis.md) **Step 2 驻留层** 的"减少重复载入"分支建模知识。仅含 *Tiling 侧* 的门禁、字段差量、相似性判定。L1 布局、`BlockMmad` 模板、事件释放等 Kernel 设计细节请阅 [`ascendc-performance-best-practices/reference/matmul/fullload_design.md`](../../../ascendc-performance-best-practices/reference/matmul/fullload_design.md)。

---

## 1. 适用性门禁（建模前必过）

按顺序校验以下五条；任何一条不过 → **不叠加本路径**，回退 SWAT。

```text
1. 策略条件
   未走 StreamK 分支
   └─ 否则标注「StreamK 分支下不叠加全载」并结束

2. 小侧矩阵容量（至少一侧通过）
   Bytes_A_side = baseM × Align(K, c0) × |dtype_A|
                + baseM × CeilDiv(K, 32) × |dtype_scale_A|     # 若有 Scale
   Bytes_B_side = Align(K, c0) × baseN × |dtype_B|
                + CeilDiv(K, 32) × baseN × |dtype_scale_B|
   要求：min(Bytes_A_side, Bytes_B_side) × L1_RESERVE_FACTOR(≈2) ≤ L1_SIZE
   └─ 两侧都放不下 → 标注「两侧均放不下 L1」并结束

3. 对侧重复次数 T ≥ 2
   T_A = N / (usedCoreNum · baseN)         # A 全载候选
   T_B = M / (usedCoreNum · baseM)         # B 全载候选
   └─ T = 1 → 收益 = 0，不开

4. 多核排布（A-Full-Load 为例，B 对称）
   mBlockCnt ≤ WINDOW_LEN(=4)
   aicNum % mBlockCnt == 0
   totalBlockCnt > aicNum                  # 避免尾轮主导耗时
   └─ 否则全载块被多核重复持有，不开

5. 流水健康度
   Bytes_opp = baseX × kL1 × |dtype| ≥ 20 KB（MTE2 带宽拐点）
   └─ < 20 KB 时全载收益被「假 MTE2 bound」反噬，需同时叠加 scale_coalescing
```

两侧都过 → 按 `min(Bytes_A_side, Bytes_B_side)` 选小侧全载（另一侧 T 更大、收益更高）。

> 与 [`tiling_gen.py::_can_use_a_full_load`](../../../scripts/tiling/matmul/tiling_gen.py) 对应：脚本已实现 A-Full-Load 门禁（mBlockCnt、aicNum 整除、totalBlockCnt > aicNum + `baseM × Align(K, c0) × dtype ≤ L1/2`）；B-Full-Load 按本文 §3.4 对称扩展。

---

## 2. 优化目标与节省量

把**小侧矩阵 + 随路 Scale** 的 MTE2 搬运次数从 T 降到 1，等效 MTE2 总字节下降 `(T - 1)/T`。典型 `T = 5` ⇒ 小侧字节下降 80%、Task 时间 −5% ~ −15%。

**净节省（以 A-Full-Load 为例）**：

$$
\Delta \mathrm{Bytes} = (T_A - 1) \cdot \big[ \mathrm{baseM} \cdot K \cdot |\mathrm{dtype}_A| + \mathrm{baseM} \cdot \mathrm{CeilDiv}(K, 32) \cdot |\mathrm{dtype}_{scale}| \big]
$$

> 收益必须显式给出**字节数**（不能只列公式）；动机背景与典型 shape 收益曲线见 [fullload_design.md §1–2](../../../ascendc-performance-best-practices/reference/matmul/fullload_design.md)。

---

## 3. Tiling 推导

### 3.1 字段差量 ΔTiling（vs SWAT 基线，strict）

| 字段 | A-Full-Load 取值 | B-Full-Load 取值 | 差异说明 |
|------|-----------------|------------------|---------|
| `baseM` | 可能缩为 `mTailMain`（M 边缘合并时） | SWAT 基线值 | 边缘合并保证 A 块统一可驻留 |
| `baseN` | SWAT 基线值 | 可能缩为 `nTailMain` | 对称 |
| `stepKa` | **`CeilDiv(K, baseK)`** | SWAT 基线值 | A 一次覆盖全 K |
| `stepKb` | 由剩余 L1 反推（`_get_depth_b1_a_full_load`） | **`CeilDiv(K, baseK)`** | A 全载下 stepKb 由对侧空间决定 |
| `stepK` | `min(stepKa, stepKb)` 实际取 stepKb | 对称 | 流水主导取对侧 |
| `scaleFactorA` | **1** | SWAT 基线值 | scaleA 一次性全载 |
| `scaleFactorB` | 由剩余 L1 反推 | **1** | 对称 |
| `scaleKL1` | `min(scaleFactorA × stepKa × baseK, scaleFactorB × stepKb × baseK)` | 同左 | 公式不变，数值因 stepK 取满 K 而变大 |
| `nBufferNum` | 同 SWAT 公式（按剩余 L1 反推），全载占 L1 后通常落到 2 | 同上 | |
| `mTailTile` | **强制 1** | SWAT 基线 | A 全载禁止 M 尾再切（避免重新引入重复搬运） |
| `nTailTile` | SWAT 基线 | **强制 1** | 对称 |
| `isAFullLoad` | **true** | false | 路径开关字段（Kernel 据此选 `BlockMmad` 模板） |
| `isBFullLoad` | false | **true** | 同上；二者**互斥**（同时为 true 视为 Tiling 错误） |
| `usedCoreNum`、`dbL0c`、`baseK` | 沿用 SWAT | 沿用 SWAT | 不影响 |

### 3.2 Host 推导函数链（A-Full-Load）

`tiling_gen.py::TilingAFullLoad._do_op_tiling` 关键步骤（与 SWAT 共享 `_calc_basic_block` + `_optimize_edge_basic_block`）：

```text
_can_use_a_full_load()         # §1 门禁
_prepare_run_info()            # isAFullLoad=true；若 mBaseTailSplitCnt!=1 → baseM=mTailMain
_calc_tail_basic_block()       # mTailTile=1
_calc_path_specific_l1():
    stepKa = CeilDiv(K, baseK)
    left_l1 = L1_SIZE − A_L1_size − scaleA_L1_size
    stepKb       = _get_depth_b1_a_full_load(left_l1)
    scaleFactorB = _get_scale_factor_b_a_full_load(left_l1)
_calc_scale_kl1()              # scaleKL1 = min(factorA·stepKa·baseK, factorB·stepKb·baseK)
_calculate_n_buffer_num()      # 扣除 A 驻留空间
_build_tiling_data()
```

### 3.3 L1 预算不等式（硬约束）

$$
\underbrace{\mathrm{baseM} \cdot \mathrm{Align}(K, c_0) \cdot |\mathrm{dtype}_A|}_{A\ \text{全量驻留}}
+ \underbrace{\mathrm{baseM} \cdot \mathrm{CeilDiv}(K, 32) \cdot |\mathrm{dtype}_{scale}|}_{scaleA\ \text{全量驻留}}
+ \underbrace{(\mathrm{baseN} \cdot \mathrm{stepKb} \cdot \mathrm{baseK} \cdot |\mathrm{dtype}_B|) \cdot \mathrm{nBufferNum}}_{B\ \text{流式 + pingpong}}
+ \underbrace{\mathrm{baseN} \cdot \mathrm{CeilDiv}(\mathrm{scaleKL1}, 32) \cdot 2}_{scaleB\ pingpong}
\le L_1
$$

不过 → `_get_depth_b1_a_full_load` 自动收缩 `stepKb`；收缩到 `stepKb=1` 仍溢 → fallback SWAT。

### 3.4 B-Full-Load 对称扩展（脚本未实现，建模手工推导）

| A-Full-Load | B-Full-Load |
|-------------|-------------|
| `baseM × Align(K, c0) × dtype_A ≤ L1/2` | `Align(K, c0) × baseN × dtype_B ≤ L1/2` |
| `mBlockCnt ≤ WINDOW_LEN`、`aicNum % mBlockCnt == 0` | `nBlockCnt ≤ WINDOW_LEN`、`aicNum % nBlockCnt == 0` |
| `stepKa = CeilDiv(K, baseK)`；`stepKb` 反推 | `stepKb = CeilDiv(K, baseK)`；`stepKa` 反推 |
| `scaleFactorA = 1`、`mTailTile = 1` | `scaleFactorB = 1`、`nTailTile = 1` |
| `isAFullLoad = true` | `isBFullLoad = true` |
| `T = N / (usedCoreNum · baseN)` | `T = M / (usedCoreNum · baseM)` |

> 触发场景：M 长 / N 短（如 transpose B 的 back-pass：`M=81920, N=128, K=4096`）。
> Kernel 模板（`BlockMmadMxAFullLoad` / `BlockMmadMxBFullLoad`）的 L1 偏移与事件释放细节见 [fullload_design.md §3–4](../../../ascendc-performance-best-practices/reference/matmul/fullload_design.md)。

---

## 4. 与其他分支的叠加关系

| 叠加对象 | 兼容性 | 说明 |
|---------|-------|------|
| **SWAT 机制 A/B/C** | ✅ | 全载只改 L1 驻留与 `stepKa/b`；`mTailTile/nTailTile` 已被全载强制为 1 |
| **pingpong 双缓冲** | ✅ | B 侧仍开 pingpong；A 侧只驻 1 份（有意为之）|
| **Scale 合并载入** | ✅（有优先级） | 全载已使 `scaleFactorA=1`；合并载入主要作用于对侧 scaleB；门禁 1 把"当前分支"标记为 A-Full-Load（**非 StreamK**）|
| **StreamK** | ❌ | StreamK 已切 K，"全载"语义失效，且 `l1BufferNum=2` 与全载 L1 预算冲突 |

**叠加顺序**：分核（SWAT 或 StreamK）→ 全载 → Scale 合并载入。

---

## 5. 典型 TilingData 产出示例

### 5.1 M=128, N=81920, K=4096（MXFP4，aicNum=32）→ A-Full-Load

```
门禁:
  mBlockCnt = 1 ≤ 4 ✔；32 % 1 = 0 ✔
  Bytes_A_side = 128 × 4096 × 0.5 = 256 KB ≤ L1/2 ✔
  totalBlockCnt = 1 × 160 = 160 > 32 ✔
  T_A = 81920 / (32 × 512) = 5 ≥ 2 ✔
→ 通过

TilingData:
  baseM=128, baseN=512, baseK=128
  stepKa = ceil(4096/128) = 32           # A 覆盖全 K
  stepKb = 2 (剩余 L1 反推)
  scaleFactorA = 1, scaleFactorB = ...
  scaleKL1 = min(1×32×128, factorB×2×128) = 256
  nBufferNum=2, dbL0c=1
  mTailTile=1, nTailTile=1
  isAFullLoad=true, isBFullLoad=false, usedCoreNum=32

MTE2 字节（单核）:
  SWAT 基线 6.63 MB → A-Full-Load 5.57 MB（−16%）
  Task 时间 183.87μs → 170.07μs（−7.5%）
```

### 5.2 M=81920, N=128, K=4096 → B-Full-Load（手工推导）

```
TilingData:
  baseM=512, baseN=128, baseK=128
  stepKb = 32 (覆盖全 K), stepKa = 2 (反推)
  scaleFactorB = 1
  isAFullLoad=false, isBFullLoad=true
```

### 5.3 M=N=1024, K=4096 → 不开全载

```
Bytes_A = Bytes_B = 1024 × 4096 × 0.5 = 2 MB > L1/2(=256 KB) ✘
→ 两侧均放不下，回退 SWAT
```

---

## 6. 选型决策（与策略专家共享）

| 场景 | 走 | 原因 |
|------|----|----|
| 两侧 > L1/2 | SWAT | 物理不可行 |
| 小侧 ≤ L1/2，T = 1 | SWAT | 无收益 |
| 小侧 ≤ L1/2，T ≥ 2，MTE2 非 bound | SWAT | 瓶颈不在 MTE2；CUBE bound 时全载反而拖慢 |
| 小侧 ≤ L1/2，T ≥ 2，**真 MTE2 bound**（带宽 ≥ 85%） | **A/B-Full-Load**（小侧选） | 节省 `(T-1)/T · Bytes_side` |
| 小侧 ≤ L1/2，T ≥ 2，**假 MTE2 bound**（带宽 < 70%） | **全载 + Scale 合并载入双层叠加** | 全载消除对侧循环，合并载入压小数据块到 ≥ 20 KB |
| 已走 StreamK | **不叠加** | StreamK 与全载语义互斥 |

---

## 7. 双流程 / 双 Tiling 相似性判定

| 判定项 | 相似条件 | 差异解释方向 |
|-------|---------|-------------|
| **分支选型** | `isAFullLoad/isBFullLoad` 与 §1 判定一致 | 走 SWAT 但应全载 → 未启用；启用全载但不满足门禁 → 漏校验 |
| **`stepKa`（A 全载）** | `= CeilDiv(K, baseK)` | 沿用 SWAT 公式 → 未识别分支；超出 → A 数据越界 |
| **`stepKb`（A 全载）** | 反推于剩余 L1 | 沿用 SWAT → L1 溢出；过小 → pingpong 失效 |
| **`scaleFactorA`（A 全载）** | **1** | > 1 → scaleA 重复搬运，与全载冲突 |
| **`mTailTile`（A 全载）** | **1** | > 1 → A 在 M 方向再次切分，重新引入重复搬运 |
| **L1 字节分配** | A 驻留 + scaleA + B pingpong + scaleB pingpong ≤ L1 | 未扣除 A → L1 溢出 |
| **Kernel `BlockMmad` 选型** | `BlockMmadMxAFullLoad` / `BlockMmadMxBFullLoad` | 仍用 `BlockMmadMxSwat` → Tiling 与 Kernel 不匹配 |

---

## 8. 自检清单

- [ ] §1 五条门禁全过，A、B 两侧候选结果记录在报告中
- [ ] §2 `ΔBytes` 给出**具体字节数**，含单核与总节省换算
- [ ] §3.3 L1 预算不等式给出**具体字节数**（含 A/scaleA + B pingpong + scaleB pingpong 四项）
- [ ] `stepKa/stepKb/scaleFactorA/scaleFactorB/mTailTile/nTailTile/isAFullLoad/isBFullLoad` 八项**逐条写明数值与推导出处**
- [ ] §6 选型结论给出（A-Full-Load / B-Full-Load / 不开 / 叠加合并载入）
- [ ] StreamK 互斥判断已完成
- [ ] 实施细节问题（L1 偏移、`abL1LoopCnt_` 语义、事件释放、scaleA 切片偏移）一律转引 [fullload_design.md](../../../ascendc-performance-best-practices/reference/matmul/fullload_design.md)

---

## 9. 参考

- 可叠加增强：[scale_coalescing_tiling.md](scale_coalescing_tiling.md)
- 互斥分支：[streamk_tiling.md](streamk_tiling.md)
- 参考生成器：[`tiling_gen.py`](../../../scripts/tiling/matmul/tiling_gen.py) 中 `TilingAFullLoad` 类（A 已实现；B 按 §3.4 手推）
- 设计/Kernel 实施：[`ascendc-performance-best-practices/reference/matmul/fullload_design.md`](../../../ascendc-performance-best-practices/reference/matmul/fullload_design.md)
