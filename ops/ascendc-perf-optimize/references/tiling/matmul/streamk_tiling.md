# StreamK 分支 — Tiling 建模门禁与字段差量

> **本文件定位**：[`analysis.md`](analysis.md) **Step 1 分支层** 的"StreamK 分支"建模知识。仅含 *Tiling 侧* 的门禁、字段差量、相似性判定。架构原理、Kernel 实现、跨核同步、Workspace 布局等设计细节请阅 [`ascendc-performance-best-practices/reference/matmul/streamk_design.md`](../../../ascendc-performance-best-practices/reference/matmul/streamk_design.md)。

---

## 1. 触发条件（门禁）

StreamK 是一条独立 host tiling 分支（`matmul_a16w16_tiling_streamk.h::IsCapable()`），仅当 Shape 命中下表任一子模式时启用，否则回退到 SWAT / Full-Load。

| 子模式 | 判定条件 | 含义 |
|--------|---------|------|
| **SK（纯 Stream-K）** | `Align(K, 256) ≥ max(8192, aicNum·256) / sizeof(dtype_AB)` 且 `mCnt·nCnt ≤ aicNum/2`（`mCnt = CeilDiv(M, 256)`，`nCnt = CeilDiv(N, 256)`） | MN 欠并行 + 长 K：所有 MN tile 都沿 K 切 `kCnt = aicNum/(mCnt·nCnt)` 段 |
| **DP+SK** | `M % 256 == 0` ∧ `N % 256 == 0` ∧ `K ≥ max(8192, aicNum·128) / sizeof(dtype_AB)` ∧ `mCnt·nCnt ≥ aicNum` ∧ `mCnt·nCnt % aicNum ≠ 0` ∧ `(mCnt·nCnt) % aicNum ≤ aicNum/2` | 稳态轮走 DP，仅末轮 `tailMNCnt = mCnt·nCnt % aicNum` 个 tile 沿 K 切 |

> 不同 dtype 影响阈值：FP16=2B、BF16=2B、FP8=1B、FP4=0.5B 反推 K 比较值。
> **背景动机**与子模式选择见 [streamk_design.md §1–2.2](../../../ascendc-performance-best-practices/reference/matmul/streamk_design.md)。

不通过任一条件 → 本建模文档应输出"该 Shape 不适用 StreamK，请回退到 SWAT/Full-Load"。

---

## 2. 优化目标（用于解释 ΔTiling 的"为何"）

- 并行度：`usedCoreNum = aicNum`（把闲核拉去切 K）
- 负载均衡：逐核 cycle 离散度 ≤ 5%
- 精度：部分和 FP32 落 workspace，AIV 归约后再 Cast，不引入额外损失

---

## 3. Host Tiling 函数链与字段推导

`MatmulA16W16TilingStreamK::DoOpTiling` 流程：

```
DoOpTiling()
  IsCapable()              # §1 门禁；不通过直接 exit
  ResetBase()              # 基础常量：baseM=baseN=256, baseK=128/sizeof(dtype_AB)
  FormulateBasicBlock()    # §3.1 kCnt / skSingleCoreK
  CalBaseK()               # §3.2 baseK 上限（L0A 容量约束）
  CalL1Tiling()            # §3.3 depthA1/B1、stepKa/b
  AdjustL1Tiling()         # §3.4 对称化 + hasBias 回退
  BuildTilingData()        # §3.5 写入 + STEPKA_THRESHOLD=4 截断
```

### 3.1 `FormulateBasicBlock`：`kCnt` / `skSingleCoreK`

```text
mCnt = CeilDiv(M, 256), nCnt = CeilDiv(N, 256), totalMNCnt = mCnt * nCnt

if totalMNCnt <= aicNum/2:                  # SK 子模式
    if mCnt ∈ (aicNum/3, aicNum/2): mCnt = aicNum/2     # 把半活跃维扩到 aicNum/2
    if nCnt ∈ (aicNum/3, aicNum/2): nCnt = aicNum/2
    totalMNCnt = mCnt * nCnt
    baseM = Align(CeilDiv(M, mCnt), 16)                 # SK 下 baseM/N 可 < 256
    baseN = Align(CeilDiv(N, nCnt), 16)
    tailInfo.kCnt = aicNum / totalMNCnt
    singleCoreK   = CeilDiv(K, tailInfo.kCnt)
else:                                       # DP+SK 子模式
    tailInfo.kCnt = aicNum / (totalMNCnt % aicNum)
    skSingleCoreK = CeilDiv(K, tailInfo.kCnt)
    tailInfo.kCnt = CeilDiv(K, skSingleCoreK)           # 反求对齐的 kCnt
    singleCoreK   = skSingleCoreK
```

> SK 下 `baseM/baseN` 可在 16 粒度上扩展到 ≤ 256；DP+SK 下严格 256。

### 3.2 `CalBaseK`：L0A 容量约束

```text
baseKAlignValue = (!isATrans || isBTrans) ? 128/sizeof(dtype_AB) : 16
kValueMax = FloorAlign(l0aSize / DB_SIZE(=2) / sizeof(dtype_AB) / max(baseM, baseN),
                       baseKAlignValue)
baseK = min(singleCoreK, kValueMax)
```

典型 FP16 / `l0aSize=65536` / `baseM=baseN=256` ⇒ `baseK = 64`。

### 3.3 `CalL1Tiling`：depth / stepK

```text
depthA1 = l1Size / 2 / baseM / baseK / sizeof(dtype_AB)
depthB1 = l1Size / 2 / baseN / baseK / sizeof(dtype_AB)

# 超 L1 预算时降半
if (depthA1*baseM + depthB1*baseN) * baseK * sizeof(dtype_AB) > l1Size - reserveBT:
    if baseM <= baseN: depthA1 = max(depthA1/2, 1)
    else:              depthB1 = max(depthB1/2, 1)

stepKa = max(depthA1 / 2, 1)
stepKb = max(depthB1 / 2, 1)

# 严格 256 对齐情形封顶（避免 SK 段 kL1 过长）
if baseM==baseN==256 and M%16==N%16==K%16==0 and singleCoreK <= 256:
    stepKa = min(stepKa, 2); stepKb = min(stepKb, 2)

# 互为倍数对齐
if stepKa >= stepKb: stepKa = (stepKa / stepKb) * stepKb
else:                stepKb = (stepKb / stepKa) * stepKa

depthA1 = stepKa * 2; depthB1 = stepKb * 2
```

### 3.4 `AdjustL1Tiling`

```text
if baseM==baseN and depthB1 == 2*depthA1:           # 对称化
    depthA1 *= 2; depthB1 /= 2
    stepKa = depthA1/2; stepKb = depthB1/2

if totalMNCnt > aicNum and hasBias:                 # 极少见：DP+SK 非整数倍 + bias
    stepKa = stepKb = 3
```

### 3.5 `BuildTilingData`

```text
tilingData.skSingleCoreK = singleCoreK
tilingData.mL1 = min(Align(M, 16), baseM); nL1 = min(Align(N, 16), baseN)

stepK_eff = min(stepKa, stepKb, STEPKA_THRESHOLD=4)   # ★ 关键上限
tilingData.kL1 = baseK * stepK_eff

tilingData.mTailCnt = tailInfo.mCnt; nTailCnt = tailInfo.nCnt
tilingData.usedCoreNum = aicNum
tilingData.l1BufferNum = 2          # 固定
tilingData.l0cDB       = 1          # 固定（每段独立初始化 L0C）
tilingData.mBaseTailSplitCnt = nBaseTailSplitCnt = 1   # 关闭 SWAT 机制 B
tilingData.mTailMain = nTailMain = 0
```

### 3.6 Workspace（host `GetWorkSpace()` 返回值）

```text
GetWorkSpace() = aicNum × 256² × sizeof(FP32)        # 部分和区
               + RPC_WORKSIZE × MB_SIZE              # 跨核通信区
```

> Workspace 的具体偏移布局、AIV 归约时的读取顺序、`SkPreloadSwap` 等 Kernel 侧细节见 [streamk_design.md §3.2–3.3 / §4](../../../ascendc-performance-best-practices/reference/matmul/streamk_design.md)。

---

## 4. 字段差量 ΔTiling（vs. SWAT 基线，strict）

| 字段 | StreamK 取值 | SWAT 取值 | 差异原因 |
|------|-------------|----------|---------|
| `skSingleCoreK` | §3.1 推导 | **不存在** | StreamK 专属：单核 SK 段 K 长度 |
| `tailInfo.kCnt` | `aicNum/(mCnt·nCnt)` (SK) 或 `aicNum/tailMNCnt` (DP+SK) | **不存在** | K 方向分段数，决定归约次数 |
| `kL1` | `baseK × min(stepKa, stepKb, 4)` | `_cal_step_ks` 推导，无 4 截断 | 防止 SK 段 `kL1` 过长挤掉 pingpong |
| `l1BufferNum` | **2** 固定 | 2 或 4（`_calculate_default_n_buffer_num`） | StreamK 当前版本不支持 4 缓冲 |
| `l0cDB` | **1** 固定 | 1 或 2（`_init_l0c_buffer_mode`） | 每段独立 `cmatrixInitVal` 初始化 |
| `mBaseTailSplitCnt` / `nBaseTailSplitCnt` | **1** 固定 | SWAT 机制 B 搜索 | StreamK 关闭机制 B |
| `mTailMain` / `nTailMain` | **0** 固定 | SWAT 边缘合并产出 | 同上 |
| `usedCoreNum` | **aicNum** 固定 | 可 < aicNum（小 shape） | StreamK 主旨即拉满 |
| `baseM` / `baseN` | SK 下 16 对齐扩展，DP+SK 下严格 256 | SWAT 自由搜索 | DP+SK 下违反将触发 `CheckStreamKDPSKTiling` |

---

## 5. 探索约束（硬件 / 对齐）

| 项 | 约束 |
|----|------|
| **L0A** | `baseK ≤ FloorAlign(l0aSize/4/max(baseM,baseN), 64)`（FP16/256: 64） |
| **L1** | `(depthA1·baseM + depthB1·baseN) · baseK · sizeof(dtype_AB) ≤ l1Size - reserveBT` |
| **L0C** | 强制 `dbL0c = 1` |
| **DB_SIZE** | 固定 2，`depthA1 = 2·stepKa`、`depthB1 = 2·stepKb` |
| **STEPKA_THRESHOLD** | `≤ 4` |
| **MN 对齐** | SK 子模式：M、N ≥ 16 对齐；DP+SK 子模式：严格 256 对齐 |
| **Workspace** | `aicNum × 256² × sizeof(FP32) + RPC_WORKSIZE × MB_SIZE` |
| **Subscene 判定** | `tilingData.skSingleCoreK < K` ⇒ 进入 SK / DP+SK 路径；scheduler 通过 `CheckIsSkScene(tileIdx)` 区分段类型 |

---

## 6. 典型 TilingData 产出示例（FP16 / aicNum=24）

### 6.1 M=512, N=512, K=16384 → SK

```
mCnt=2, nCnt=2, totalMNCnt=4 ≤ 12 → SK
tailInfo.kCnt = 24 / 4 = 6;  skSingleCoreK = ceil(16384/6) = 2732
baseM=256, baseN=256, baseK=64
depthA1 ≈ 8, stepKa = min(4, STEPKA_THRESHOLD) = 4; kL1 = 64×4 = 256
TilingData: skSingleCoreK=2732, kL1=256, usedCoreNum=24, l1BufferNum=2, l0cDB=1
Workspace: 24 × 256² × 4 + RPC ≈ 6.3 MB
```

### 6.2 M=2560, N=2560, K=8192 → DP+SK

```
mCnt=10, nCnt=10, totalMNCnt=100; 100%24=4, 4 ≤ 12 → DP+SK
tailInfo.kCnt = 24/4 = 6; skSingleCoreK = ceil(8192/6) = 1366（仅末轮 4 个 tile 用）
稳态 96 个 tile 走 DP（singleCoreK=K=8192）
TilingData: 同 6.1 baseM/baseN/baseK，skSingleCoreK=1366，其余字段相同
```

---

## 7. 双流程 / 双 Tiling 相似性判定

对用户 TilingData 做相似性判定：

| 判定项 | 相似条件 | 差异解释方向 |
|--------|---------|-------------|
| **子模式** | 与 §1 推导一致 | 用户走 SWAT 但落 SK 区间 → 未启用；走 StreamK 但不满足 §1 → 门禁漏校验 |
| **`skSingleCoreK`** | 与 §3.1 一致 | 按 `K/mnCnt` 切 → 未对 aicNum 对齐；按 `K/aicNum` 切 → 未考虑 MN 维 |
| **`tailInfo.kCnt`** | 与 §3.1 一致 | 固定 kCnt → 未对齐 aicNum |
| **`kL1`** | `= baseK × min(stepKa, stepKb, 4)` | `> 4·baseK` → 忽略 STEPKA_THRESHOLD；`< baseK` → 丢失 L1 覆盖 |
| **`l1BufferNum`** | `= 2` | 取 1 → 丢 pingpong；取 4 → StreamK 不支持 |
| **`l0cDB`** | `= 1` | 取 2 → 与每段 `cmatrixInitVal` 初始化语义冲突 |
| **Workspace 大小** | `aicNum × 256² × 4 + RPC` | `mCnt·nCnt × 256² × 4` → 不够装；`aicNum × K × 4` → 过度分配 |
| **`baseM` / `baseN`** | SK 下 16 对齐，DP+SK 下严格 256 | DP+SK 下取非 256 → `CheckStreamKDPSKTiling` 拒绝 |

---

## 8. 自检清单

- [ ] §1 门禁（SK / DP+SK）已按用户 Shape 校验，不通过时返回"不适用 StreamK"
- [ ] §3 函数链每步输入（`aicNum`、`l1Size`、`l0aSize`、`baseM/N` 是否扩展）已从 Platform/Shape 中确认
- [ ] `skSingleCoreK`、`tailInfo.kCnt`、`kL1`（含 STEPKA_THRESHOLD=4 截断）、`l1BufferNum=2`、`l0cDB=1` 已逐项写入并附推导
- [ ] Workspace 大小包含 `RPC_WORKSIZE × MB_SIZE`（勿漏）
- [ ] 与用户 TilingData 的差异说明覆盖 **子模式 / `skSingleCoreK` / `tailInfo.kCnt` / `kL1` 上限 / Workspace 布局** 五项
- [ ] 实现细节问题（同步事件、Kernel 调度、Workspace 偏移）一律转引 [streamk_design.md](../../../ascendc-performance-best-practices/reference/matmul/streamk_design.md)
