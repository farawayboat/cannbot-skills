# matmul_a16w16 — FullLoad 驻留 Tiling

> A 或 B 全载驻留 L1，消除 K 轴重复载入，减少 MTE2 搬移总量。
>
> FullLoad 的核心思想是：如果 A 矩阵（或 B 矩阵）足够小，能整个塞进 L1，那就把它一次载入后驻留不动。K 轴迭代时只需要滚动对面的大矩阵，小矩阵的数据始终在 L1 中复用。这样小矩阵的 MTE2 搬运次数从 T 次降为 1 次。

---

## 1. 门禁条件（五条，任一不过即回退 SWAT）

FullLoad 不是所有 Shape 都能用。五条门禁从不同维度校验可行性：策略兼容性、物理容量、收益空间、核间排布、流水效率。

**门禁 1 — 策略条件**：StreamK 与 FullLoad 互斥。StreamK 已经把 K 轴切分给多核，每个核只处理一段 K，小矩阵"全载"的概念自然失效（因为 K 被截断了）。如果上游已经选了 StreamK，直接跳过此门禁。

**门禁 2 — 小侧矩阵容量**：这是最关键的物理约束。至少 A 或 B 中有一侧小到能放进 L1 的一半空间内（另一半留给对侧流式数据和 pingpong）。注意 a16w16 没有 Scale，所以 Bytes 计算不含 Scale 项。

**门禁 3 — 对侧循环次数**：全载的收益来自减少 K 轴迭代时的重复搬移。如果对侧（大矩阵那侧）只需要循环 1 次（T=1），说明整个 K 轴一步就走完了，没有"重复搬移"可优化。此时全载无收益。

**门禁 4 — 多核排布**：全载侧的 blockCnt 不能超过 4（WINDOW_LEN），且总核数必须能被 blockCnt 整除。这保证了全载侧的数据在核间可以均匀分布，避免某些核持有冗余数据。同时 totalBlockCnt 必须大于 aicNum，否则尾轮会主导耗时，全载的收益被稀释。

**门禁 5 — 流水健康度**：对侧的每轮 MTE2 搬运量至少 20KB。如果搬运量太小，MTE2 带宽效率会很低（小数据搬移的启动开销主导耗时），此时全载节省的字节数被"假 MTE2 bound"反噬，实际收益甚至可能为负。

```
1. 策略条件: 未走 StreamK 分支
   └─ StreamK 下 K 已切给多核，"全载"语义失效

2. 小侧矩阵容量（至少一侧通过）:
   Bytes_A = baseM × Align(K, c0) × 2B（FP16，无 Scale 项）
   Bytes_B = Align(K, c0) × baseN × 2B
   条件: min(Bytes_A, Bytes_B) × 2 ≤ L1_SIZE

3. 对侧循环次数 T ≥ 2:
   T_A = N / (usedCoreNum × baseN)    # A 全载候选时，对侧 (N 方向) 的循环次数
   T_B = M / (usedCoreNum × baseM)    # B 全载候选时，对侧 (M 方向) 的循环次数
   └─ T = 1 → 收益为 0，不开

4. 多核排布 (以 A-Full-Load 为例):
   mBlockCnt ≤ WINDOW_LEN(=4)
   aicNum % mBlockCnt == 0
   totalBlockCnt > aicNum              # 避免尾轮主导耗时

5. 流水健康度:
   Bytes_opp = baseX × kL1 × 2B ≥ 20 KB  # MTE2 带宽拐点
   └─ < 20 KB 时全载收益被"假 MTE2 bound"反噬
```

两侧都通过时，选择 min(Bytes_A, Bytes_B) 中更小的那侧做全载 —— 小侧全载占用的 L1 更少，留给对侧流式的空间更大。

---

## 2. 优化目标

全载的收益来自消除小矩阵在 K 轴方向上的重复搬移。在 SWAT 流式策略下，每个 K 分段都需要重新搬入小矩阵的数据；全载后只需搬一次。

节省量等于 `(T - 1)` 次完整搬移的字节数。

```
ΔBytes = (T - 1) × baseM × K × |dtype|    # A-Full-Load（无 Scale）
```

典型场景 T=5 时，小侧 MTE2 字节下降 80%，Task 时间降低 5% 到 15%。收益不是线性的，因为节省的是 MTE2 时间，而 MTE2 通常不是唯一耗时单元。

---

## 3. 字段差量（相对 SWAT 基线）

全载路径在 SWAT 基线上只修改少数关键字段。理解这些差量的设计意图很重要：

- **stepK 的变化**：全载侧 stepK 直接取 CeilDiv(K, baseK)，因为需要覆盖整个 K 轴。对侧 stepK 由剩下 L1 空间反推，空间越小、stepK 越小。
- **tailTile 强制为 1**：全载侧禁止尾块拆分 —— 整个小矩阵已经一次载入，再拆尾块意味着部分数据需要重新搬入，违背了"全载"的出发点。
- **baseM/baseN 可能缩为 tailMain**：当边缘合并存在时，全载侧用合并后的统一尺寸替换 baseM/baseN，保证全载块大小一致。
- **nBufferNum 通常回退到 2**：全载占用更多 L1 后，剩余空间不足以支撑 4 缓冲。

| 字段 | A-Full-Load | B-Full-Load |
|------|------------|------------|
| `stepKa` | **CeilDiv(K, baseK)** | SWAT 基线值 |
| `stepKb` | 由剩余 L1 反推 | **CeilDiv(K, baseK)** |
| `isAFullLoad` | **true** | false |
| `isBFullLoad` | false | **true** |
| `mTailTile` (全载侧) | **强制 1** | SWAT 基线 |
| `nTailTile` (全载侧) | SWAT 基线 | **强制 1** |
| `baseM` | 可能缩为 `mTailMain`（边缘合并） | SWAT 基线 |
| `baseN` | SWAT 基线 | 可能缩为 `nTailMain` |
| `nBufferNum` | 全载占 L1 后通常回退到 2 | 同上 |
| `usedCoreNum`, `dbL0c`, `baseK` | 沿用 SWAT | 沿用 SWAT |

**isAFullLoad 与 isBFullLoad 互斥，严禁同时为 true。** 两侧都全载等于回到无 K 轴迭代的朴素实现，L1 肯定装不下。

---

## 4. Host 推导函数链（A-Full-Load）

以 A-Full-Load 为例，函数链与 SWAT 共享前两步（基本块和边缘合并），从 `_prepare_run_info` 开始分叉：

```
_can_use_a_full_load()           # §1 五条门禁，逐条校验
_prepare_run_info()              # 设置 isAFullLoad=true
                                 # 若边缘合并存在 (mBaseTailSplitCnt > 1)，
                                 #   用 mTailMain 替换 baseM（保证 A 块统一）
_calc_tail_basic_block()         # 全载侧 tailTile=1，禁止拆分
_calc_path_specific_l1():
    stepKa = CeilDiv(K, baseK)   # A 覆盖全 K
    left_l1 = L1_SIZE - A_L1 - scaleA_L1     # 扣除 A 驻留
    stepKb = _get_depth_b1_a_full_load(left_l1)  # B 流式深度由剩余 L1 反推
_calculate_n_buffer_num()        # 扣除 A 驻留后判定 4→2
_build_tiling_data()
```

关键区别在 `_calc_path_specific_l1`：SWAT 对 A/B 做对称深度搜索，而 A-Full-Load 先给 A 预留全 K 的空间，剩下的才给 B 做流式分配。

---

## 5. L1 预算不等式（硬约束）

这是全载路径最核心的容量约束。A-Full-Load 下 L1 必须同时装下：
1. A 矩阵全 K 范围（驻留不动）
2. B 矩阵的流式 pingpong 数据（K 轴迭代时滚动更换）

```
A_full_load + B_streaming_pingpong ≤ L1_SIZE

baseM × Align(K, c0) × 2B                           # A 全量驻留
+ (baseN × stepKb × baseK × 2B) × nBufferNum        # B 流式 pingpong
≤ L1_SIZE
```

如果溢出，`_get_depth_b1_a_full_load` 会自动收缩 B 侧的 stepKb（每次载入更短的 K 段），直到不等式成立。如果 stepKb 缩到 1 仍然溢出，说明 L1 实在装不下，fallback 到 SWAT。

---

## 6. B-Full-Load 对称扩展

B-Full-Load 与 A-Full-Load 完全对称，只是把 M 和 N 互换。适用场景也不同：A-Full-Load 适合 M 小 N 大的 Shape（如 MatMul 前向），B-Full-Load 适合 M 大 N 小的 Shape（如 MatMul 反向传播中的 grad_input 计算）。

| A-Full-Load | B-Full-Load |
|-------------|-------------|
| `baseM × Align(K, c0) × 2B ≤ L1/2` | `Align(K, c0) × baseN × 2B ≤ L1/2` |
| `mBlockCnt ≤ 4, aicNum % mBlockCnt == 0` | `nBlockCnt ≤ 4, aicNum % nBlockCnt == 0` |
| `stepKa = CeilDiv(K, baseK)` | `stepKb = CeilDiv(K, baseK)` |
| `isAFullLoad = true, mTailTile = 1` | `isBFullLoad = true, nTailTile = 1` |
| `T = N / (usedCoreNum × baseN)` | `T = M / (usedCoreNum × baseM)` |

---

## 7. 选型决策

选型的关键是判断"瓶颈是否在 MTE2"。如果瓶颈在 CUBE 或 Vector 单元，即使全载节省了 MTE2 的搬移，整体性能也不会改善（因为 MTE2 本来就在等其他单元）。

| 场景 | 策略 | 原因 |
|------|------|------|
| 两侧 > L1/2 | SWAT | 物理不可行，L1 装不下任何一侧 |
| 小侧 ≤ L1/2, T=1 | SWAT | K 轴只需一次迭代，无重复搬移可消除 |
| 小侧 ≤ L1/2, T≥2, **真 MTE2 bound** (带宽 ≥ 85%) | **FullLoad** | MTE2 是瓶颈，节省搬移直接转化为性能提升 |
| 小侧 ≤ L1/2, T≥2, 假 MTE2 bound (带宽 < 70%) | SWAT | MTE2 看似忙碌实则等数据，瓶颈不在搬移 |
| 已走 StreamK | **不叠加** | StreamK 下 K 已切散，全载语义不成立 |

---

## 8. 典型示例

### M=128, N=81920, K=4096 (mxfp4, aicNum=32) → A-FullLoad

M 很小（128），N 很大（81920），这是典型的 A-Full-Load 场景。

```
门禁:
  Bytes_A = 128 × 4096 × 0.5B = 256 KB ≤ 256 KB (L1/2) ✔
  mBlockCnt = 1 ≤ 4 ✔
  aicNum(=32) % 1 = 0 ✔
  totalBlockCnt = 1 × 160 = 160 > 32 ✔
  T_A = 81920 / (32 × 512) = 5 ≥ 2 ✔
  → 全部门禁通过，走 A-Full-Load

结果:
  stepKa = ceil(4096/128) = 32    # A 覆盖全 K
  stepKb = 2                       # 剩余 L1 反推
  isAFullLoad = true
  MTE2 字节: SWAT 6.63 MB → FullLoad 5.57 MB (−16%)
  Task 时间: 183.87μs → 170.07μs (−7.5%)
```

注意 MTE2 字节下降 16% 但 Task 时间只降 7.5%。这是因为 MTE2 只是流水线的一部分，CUBE 计算时间不变。

### 不开全载的典型场景

当 M 和 N 都很大时，两侧矩阵都远超 L1/2，全载在物理上就不可行。

```
M=N=1024, K=4096:
  Bytes_A = Bytes_B = 1024 × 4096 × 0.5 = 2 MB > L1/2(=256 KB) ✘
  → 两侧均放不下，回退 SWAT
```
