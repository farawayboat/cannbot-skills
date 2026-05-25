# matmul_a16w16 — SWAT 流式基线 Tiling

> FP16/BF16 基线变体，无 Scale。SWAT（默认）Tiling 的完整推导流程。
>
> SWAT 是 MatMul Tiling 的默认策略。它的核心思想是 **K 轴流式迭代**：数据沿 K 轴分段载入 L1，每次只驻留一小段，计算完即滚动到下一段。这种方式通用性最强，不依赖特殊的 Shape 条件，是所有 MatMul 变体的基线。

---

## 1. 适用场景

SWAT 策略适用于所有 MatMul Shape，是回退保障。当 StreamK 和 FullLoad 的门禁不通过时，自动退回到 SWAT。

- A、B: FP16 / BF16（同 dtype, 2B/element）
- Scale: 无
- Bias: 可选，FP32（`hasBias = true` 时占 1KB BT）
- 转置: `isATrans` / `isBTrans`

---

## 2. 关键常量

这些常量定义了硬件的基本约束，是整个 Tiling 推导的边界条件。

| 常量 | 值 | 含义 |
|------|----|----|
| `CUBE_BLOCK` | 16 | Cube 单元最小粒度，所有分块尺寸必须对齐到 16 |
| `DB_SIZE` | 2 | Double buffer 深度，L1 中 A/B 各保留 2 份实现 pingpong |
| `WINDOW_LEN` | 4 | 边缘合并时滑动窗口大小，一次最多合并 4 个基本块 |
| `BASEM_BASEN_RATIO` | 2 | baseM/baseN 最大比例，防止某一维度过大导致另一维度欠利用 |

---

## 3. SWAT 完整推导流程

整个 SWAT Tiling 通过 7 个步骤依次完成。每一步的输出是下一步的输入，形成一条完整的推导链。

```
DoOpTiling():
  ├── _calc_basic_block()              # §3.1 初始分块 + 核利用率调整
  ├── _optimize_edge_basic_block()     # §3.2 M 方向边缘合并 (SWAT 机制 B)
  ├── _calc_tail_basic_block()        # §3.3 尾块拆分
  ├── _init_l0c_buffer_mode()         # §3.4 L0C 双缓冲判定
  ├── _calc_path_specific_l1()        # §3.5 L1 深度 + stepK
  ├── _calculate_n_buffer_num()       # §3.6 L1 缓冲数 (4 or 2)
  └── _build_tiling_data()            # §3.7 组装
```

### 3.1 `_calc_basic_block()` — 初始分块

这是 Tiling 的起点。需要确定 Cube 单元一次计算多大的块（baseM × baseN × baseK）。

基本块的选取需要权衡：块太大则核数不够用，并行度不足；块太小则 Cube 利用率下降，且循环开销增大。

首先取初始候选值：M 方向取 M 和 256 的最小值并对齐到 16（Cube 最小粒度），K 方向受 L0A 容量约束 —— baseK 不能超过 L0A 能装下的最大值，否则数据无法从 L1 喂给 Cube。

```
1. 候选值:
   baseM = align(min(M, 256), 16)
   baseN = align(min(N, 256), 16)
   baseK = min(align(K, 16), l0aSize / (DB_SIZE × sizeof(FP16) × max(baseM, baseN)))
```

然后检查核利用率：用当前的 baseM/baseN 算出总共需要多少块（mBlockCnt × nBlockCnt）。如果总块数少于可用核数，说明分块太粗、核用不满，需要调小 baseM 或 baseN 来增加块数。

```
2. 核利用率检查:
   mBlockCnt = CeilDiv(M, baseM)
   nBlockCnt = CeilDiv(N, baseN)
   totalBlockCnt = mBlockCnt × nBlockCnt
   若 totalBlockCnt < aicNum → _adjust_basic_block() 重平衡
```

调整时优先改动块数较少的方向（因为那个方向更需要拆分），同时保持 baseM 和 baseN 的比例不超过 2:1（防止维度失衡导致 Cube 内部效率下降）。调整后需要重新计算 baseK，因为 baseM/baseN 变了，L0A 能容纳的最大 K 也会变。

```
3. _adjust_basic_block():
   - 优先调 tile 数较少的方向
   - 迭代至 baseN ≤ baseM×2 ∧ baseM ≤ baseN×2
   - 重算 baseK = min(align(K, 16), L0A 可容纳最大 K)
```

### 3.2 `_optimize_edge_basic_block()` — 边缘合并 (SWAT 机制 B)

当 M 不能被 baseM 整除时，末尾会有一个不完整的"尾块"。如果尾块单独处理，它的计算量可能远小于一个完整的 baseM 块，导致 Cube 利用率骤降。

边缘合并的思路是：把最后几个完整的 baseM 块和尾块合并，重新划分为若干个大小均匀的块。这样虽然所有块的尺寸都略小于 baseM，但避免了"超小尾块"的出现，整体效率更高。

搜索时用一个大小为 WINDOW_LEN(4) 的滑动窗口，尝试不同的合并方案，选择总计算量（perf_res）最小的那个。

```
当 M % baseM > 0 且 K 内轴满足 cacheline 对齐时:

滑动窗口 (WINDOW_LEN=4) 搜索最优合并方案
若干 baseM 块与尾块合并为统一大小 mTailMain
目标: 最小化窗口总计算量 perf_res

输出: mBaseTailSplitCnt, mTailMain, nBaseTailSplitCnt, nTailMain
```

### 3.3 `_calc_tail_basic_block()` — 尾块拆分

边缘合并之后仍然可能存在尾块（比如合并后只剩 1 个不完整块）。这时需要把尾块进一步拆分 —— 将一个大尾块切成多个小块，分给不同的核并行处理。

拆分策略是交替增长 mTailTile 和 nTailTile，优先拆分尾块更大的方向（因为大方向拆分的收益更明显）。约束是每个方向的拆分数不能超过 baseM/16（即不能切得比 Cube 最小粒度还细）。

```
当 tailBlockCnt > 0:
- 优先拆分 M/N 中尾块更大的方向
- 交替增长 mTailTile, nTailTile
- 约束: mTailTile ≤ CeilDiv(baseM, 16), nTailTile ≤ CeilDiv(baseN, 16)
```

### 3.4 `_init_l0c_buffer_mode()` — L0C 双缓冲

L0C 是 Cube 的累加器输出缓冲区。如果 L0C 容量够大，可以开双缓冲（dbL0c=2）：一份被 Cube 写入时，另一份被 DMA 读出到 UB，实现计算和搬移的 overlap。

判断条件很直接：两块 baseM×baseN 的 FP32 累加结果能否同时放入 L0C。FP32 占 4 字节，dbL0c=2 需要两份。

```
dbL0c = (baseM × baseN × sizeof(FP32) × DB_SIZE ≤ l0cSize) ? 2 : 1
```

### 3.5 `_calc_path_specific_l1()` — L1 深度 + stepK

这一步决定 K 轴方向的分段策略。L1 中需要同时存放 A 和 B 的数据，两者的容量分配决定了每次能载入多长的 K 段。

首先算出 A 和 B 各一个基本块需要的字节数。然后通过 `_get_depth_a1b1` 做倍增搜索：从 depth=1 开始，逐次翻倍，直到 A+B 超过 L1 容量。这个过程类似二分搜索，能快速逼近 L1 的最优利用率。

depth 确定后，stepK = depth / 2（因为 depth 已经是 double buffer 的深度，stepK 是实际的 K 步进数）。stepKa 和 stepKb 需要互为整数倍（保证流水对齐），最终上限为 4（防止单个 kL1 过大挤占 pingpong 空间）。

```
1. 每块占用:
   base_a_size = baseM × baseK × sizeof(FP16)
   base_b_size = baseN × baseK × sizeof(FP16)

2. 对称深度搜索:
   depth_init = _get_depth_a1b1(l1Size, base_l1_size)  # 倍增搜索

3. stepK:
   stepKa = depthA1 / DB_SIZE
   stepKb = depthB1 / DB_SIZE
   # 对齐互为倍数; 上限 4; 不超过 K/baseK
```

### 3.6 `_calculate_n_buffer_num()` — L1 缓冲数

nBufferNum 控制 L1 中 pingpong 缓冲的数量。4 缓冲比 2 缓冲能更好地隐藏 MTE2 搬移延迟，但占用更多 L1 空间。

决策逻辑：先按 4 缓冲算出需要的 L1 总大小（A 侧 4 份 + B 侧 4 份），如果不超过 L1 容量就用 4，否则回退到 2。

```
kl1 = min(stepKa, stepKb) × baseK
used_4buf = baseN × kl1 × 4 + baseM × kl1 × 4  (pingpong × 4)
nBufferNum = (used_4buf < l1Size) ? 4 : 2
```

### 3.7 `_build_tiling_data()` — 组装

最后一步将 RunInfo（内部中间态）组装为 TilingData（下发给 Kernel 的最终字段）。

usedCoreNum 通常取满 aicNum。但当总块数很少（totalBlockCnt ≤ 1）且有尾块时，实际需要的核数可能更少，此时按尾块拆分后的实际 tile 数计算。

kL1 是 Kernel 端使用的关键字段：它表示一次 L1 载入覆盖的 K 轴长度。取 stepKa 和 stepKb 的较小值乘以 baseK。

```
usedCoreNum = (totalBlockCnt > 1 || tailBlockCnt == 0) ? aicNum
            : tailBlockCnt × mTailTile × nTailTile
kL1 = baseK × min(stepKa, stepKb)
```

---

## 4. 字段集 (TilingData)

TilingData 是 Host 端下发给 Kernel 的最终产物。Kernel 根据这些字段决定如何分块、如何搬移数据、如何调度。

| 字段 | 含义 | 来源 |
|------|------|------|
| `m`, `n`, `k` | 输入规模 | 用户输入 |
| `baseM`, `baseN`, `baseK` | Cube 基本块大小 | §3.1 |
| `mL1`, `nL1`, `kL1` | L1 单 buffer 覆盖范围 | §3.7 |
| `mBlockCnt`, `nBlockCnt` | 多核切分块数 | §3.1 |
| `mTailTile`, `nTailTile` | 尾块进一步拆分数 | §3.3 |
| `mBaseTailSplitCnt`, `nBaseTailSplitCnt` | 边缘合并后的块数 | §3.2 |
| `mTailMain`, `nTailMain` | 合并后尾块的统一大小 | §3.2 |
| `usedCoreNum` | 实际使用核数 | §3.7 |
| `l1BufferNum` | L1 缓冲数 (2 or 4) | §3.6 |
| `dbL0c` | L0C 双缓冲 (1 or 2) | §3.4 |

> a16w16 不下发 `stepKa`/`stepKb`/`depthA1`/`depthB1`，它们仅作为 RunInfo 中间态存在。Kernel 端通过 `kL1 / baseK` 即可还原 stepK，无需额外字段。

---

## 5. SWAT 机制 A: BLOCK_TABLE 负载均衡 (a16w16 专属)

除了上面描述的机制 B（边缘合并），a16w16 还有一个专属的 **机制 A：BLOCK_TABLE 负载均衡**。

这个机制解决一个问题：默认的 baseM/baseN（各 256）在某些 Shape 下会导致各核任务量不均衡。比如 M=512, N=4096 时，如果 M 方向只分 2 块、N 方向分 16 块，M 方向的 2 块虽然等大，但 N 方向的 16 块不一定能均匀分配给各核。

BLOCK_TABLE 是一个预制的查找表，表中记录了不同 (baseM, baseN) 组合下的负载均衡评分。当默认配置的均衡度低于 0.88 时，触发重选，查表找一个更好的 (baseM, baseN) 组合。

```
触发条件:
  singleBlockNum = mBlockCnt × nBlockCnt / aicNum
  defaultBalance = CalcMultiCoreBalance(M, N, aicNum, baseM, baseN)
  needReselect = (1.0 ≤ singleBlockNum ≤ 10.0) ∧ (defaultBalance < 0.88)

若触发:
  - lowerSingleX ≥ minMN → HandleLargeSingleSide (一维退化: 一个方向块数很少，
    另一个方向块数很多，退化为纯一维切分)
  - lowerSingleX < minMN  → HandleLargeBothSides (二维查表:
    在 BLOCK_TABLE 中按 (baseM, baseN) 查找预制评分)
    阈值: LOAD_BALANCING_THRESHOLD=0.98       # 负载均衡度目标
          MIN_EQUALIZATION_COEFFICIENT=1.02   # 相对当前方案的改善倍数
          BALANCE_REDUNDANT_THRESHOLD=0.97    # 可接受的冗余度
```

---

## 6. 分支场景覆盖

SWAT 需要处理多种 Shape 和 dtype 组合，每种都有对应的调整策略。

| 维度 | 条件 | 策略 |
|------|------|------|
| dtype | fp16 / bf16 | sizeof=2B，所有容量计算代入 2 字节 |
| 转置 | NN/NT/TN/TT | 按转置选择 RowMajor/ColumnMajor 布局 |
| 大 shape | M×N >> singleCoreM×singleCoreN | 充分利用多核切分，核间负载均衡 |
| 小 shape | M/K/N 小 | 减少核数，避免核切换开销超过计算收益 |
| ODD-M | M 奇数 | UB 视图 M 向上取偶，Epilogue 仅写有效行 |
| ODD-N | N 非 8 倍数 | UB 视图 N 对齐到 32B，DataCopyPad 按实际 N 搬移 |
