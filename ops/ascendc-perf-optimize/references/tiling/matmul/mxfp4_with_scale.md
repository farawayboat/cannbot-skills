# 变体覆盖：matmul_mxfp4 / matmul_mxfp8（MX 量化 + Scale）

> **使用方式**：本文件是 [Step 0 变体路由](analysis.md#step-0变体路由决定字段集与覆盖文档)的 mxfp4 / mxfp8 分支落地文档。读取顺序：本文件 → [analysis.md](analysis.md) Step 1–4 → [tiling-fields.md](tiling-fields.md)。

---

## 1. 适用场景

| 子变体 | A dtype | B dtype | Scale | per-group |
|--------|---------|---------|-------|-----------|
| **mxfp4** | FP4 (E2M1, 0.5B) | FP4 (E2M1, 0.5B) | UE8 (1B) | 32 (`MX_GROUP_SIZE=32`) |
| **mxfp8** | FP8 (E4M3, 1B) | FP8 (E4M3, 1B) | UE8 (1B) | 32 |

> 二者的 Tiling 流程**几乎完全一致**，仅以下三处差异：
> 1. `dtype_AB`：FP4 = 0.5B；FP8 = 1B
> 2. `baseK` 上限：FP4 = 256；FP8 = 128（受 `l0a_size / dtype` 反向限制）
> 3. `Bytes_side` 计算（见 [fullload_tiling.md §1](fullload_tiling.md)）按各自 dtype 代入

本文件以下章节统一以"mxfp4/mxfp8"为主线，差异处单独标注。

---

## 2. 字段集（基于 `quant_matmul_tiling_data.h` / `tiling_gen.py`）

| 字段 | 含义 | 出现条件 | 推导出处 |
|------|------|---------|---------|
| `m`, `n`, `k`, `usedCoreNum`, `dbL0c` | 通用基础 | 全程 | [tiling-fields.md §1](tiling-fields.md#1-通用基础字段所有变体必备) |
| `baseM`, `baseN`, `baseK` | Cube 基本块；`baseK` ∈ {128, 256}，按 dtype 选 | 全程 | `_calc_basic_block`（§4.1） |
| `mBlockCnt`, `nBlockCnt`, `tailBlockCnt`, `mTailSize`, `nTailSize` | 多核切分中间量 | RunInfo（不下发） | `_calc_basic_block`（§4.1） |
| `mBaseTailSplitCnt`, `nBaseTailSplitCnt`, `mTailMain`, `nTailMain` | 边缘合并后块数与大小 | M/N 尾块存在 | `_optimize_edge_basic_block`（§4.2） |
| `mTailTile`, `nTailTile` | 尾块在 M/N 方向的进一步拆分（默认 1） | `tailBlockCnt > 0` | `_calc_tail_basic_block`（§4.3） |
| `stepKa`, `stepKb`, `depthA1`, `depthB1` | A/B 在 L1 的 K 步进与缓冲深度 | SWAT/Full-Load | `_get_depth_a1b1` + `_cal_step_ks`（§4.5） |
| `nBufferNum` | L1 缓冲数（4 / 2） | SWAT | `_calculate_default_n_buffer_num`（§4.7） |
| `scaleFactorA`, `scaleFactorB`, `scaleKL1` | Scale 在 L1 的复用因子与 K 覆盖 | **本变体强制存在** | `_cal_scale_factors`（§4.5 / §3.2） |
| `isAFullLoad`, `isBFullLoad` | A/B-Full-Load 分支开关 | Step 2 通过时 | [fullload_tiling.md §3](fullload_tiling.md#3-字段差量δ-tiling-strict) |
| `scaleL1BufferNum`, `scaleBufferNum` | Scale 合并载入（增强层 1）新增 | Step 3 通过时 | [scale_coalescing_tiling.md §2.2](scale_coalescing_tiling.md#22-字段差量) |

---

## 3. Scale 维度建模专项

### 3.1 Scale 几何（per-group=32）

```text
A: (M, K)         元素 dtype = FP4(0.5B) 或 FP8(1B)
B: (K, N)
ScaleA: (M, K/32) 元素 dtype = UE8(1B)
ScaleB: (K/32, N) 元素 dtype = UE8(1B)
```

> per-group=32 含义：每 32 个连续 K 元素共享 1 个 scale。若 `baseK=256` ⇒ `baseK / 32 = 8` 个 scale per (baseM 行)。

### 3.2 基线 Scale 复用因子推导（SWAT）

```python
# 对应 tiling_gen.py 中 _cal_scale_factors / 与 quant_grouped_matmul_mx_tiling_split_m.h CalScaleFactors 一致
baseScaleASize = ceildiv(baseK, MX_GROUP_SIZE) * baseM        # bytes
baseScaleBSize = ceildiv(baseK, MX_GROUP_SIZE) * baseN
leftL1Size = L1_SIZE - (depthA1 * baseASize + depthB1 * baseBSize)
scaleInit = leftL1Size / (max(depthA1, depthB1) * (baseScaleASize + baseScaleBSize))

scaleFactorAMax = min(MTE2_MIN_LOAD_SIZE_V120 / baseScaleASize, SCALE_FACTOR_MAX)
scaleFactorBMax = min(MTE2_MIN_LOAD_SIZE_V120 / baseScaleBSize, SCALE_FACTOR_MAX)
scaleFactorA   = clamp(ceildiv(K, stepKa·baseK), SCALE_FACTOR_MIN, scaleFactorAMax)
scaleFactorB   = clamp(ceildiv(K, stepKb·baseK), SCALE_FACTOR_MIN, scaleFactorBMax)

# 若两者均超 scaleInit，按较深 depth 截短
```

### 3.3 Full-Load 路径 Scale 退化

| 路径 | scaleFactorA | scaleFactorB |
|------|:------------:|:------------:|
| **A-Full-Load** | **1** | 由剩余 L1 反推 |
| **B-Full-Load** | 由剩余 L1 反推 | **1** |
| **SWAT** | 由 §3.2 反推 | 由 §3.2 反推 |

### 3.4 Scale 合并载入（[Step 3](analysis.md#step-3增强层-1scale-合并载入)）

```text
启用条件（5/5 全过）：
  1) 当前分支为 SWAT / A-Full / B-Full（非 StreamK）
  2) 单份 scale 覆盖 1 kL1 时 Bytes < 20 KB
  3) kL1Iter = K / kL1 ≥ 4
  4) L1 预算允许：A/B pingpong + 2·(scaleAL1OneBuf + scaleBL1OneBuf) ≤ L1_SIZE
  5) scaleKL1 % kL1 == 0

字段变化：
  scaleL1BufferNum ← {16, 8, 4, 2} 从大到小回退
  scaleBufferNum  ← 2 (固定)
  scaleKL1        ← scaleL1BufferNum × kL1 (重赋值，覆盖 §3.2/3.3)
  nBufferNum      可能从 4 回退到 2（占 L1 增加）
```

完整公式与回退轨迹见 [scale_coalescing_tiling.md](scale_coalescing_tiling.md)。

---

## 4. Host 端 Tiling 推导全流程

> 本节是 mxfp4/mxfp8 的 Host 主线推导（已合并自原 `matmul_tiling_flow.md`，为该变体唯一 Host 推导出处）。完整源码见 [`scripts/tiling/matmul/tiling_gen.py`](../../../scripts/tiling/matmul/tiling_gen.py)（Python 单文件，无需编译，可直接 `python3 tiling_gen.py M N K`）。

### 4.0 整体架构

```
┌─────────────────────────────────────────────┐
│              TilingBase                      │  公共入口 + 平台配置
│   get_tiling_data(m, n, k):                  │
│     1. set_platform_info(plat)               │
│     2. _do_op_tiling()   ← 子类实现          │
│     3. _print_tiling_data()                  │
└──────────────┬──────────────┬────────────────┘
               │              │
    ┌──────────▼──────┐  ┌───▼──────────────────┐
    │ TilingSwat      │  │ TilingAFullLoad      │
    │ (streaming)     │  │ (A 常驻 L1)          │
    └─────────────────┘  └──────────────────────┘
```

| 中间数据结构 | 含义 |
|--------------|------|
| `PlatformInfo` | 硬件平台容量（`aic_num`、`l1_size`、`l0a_size`、`l0b_size`、`l0c_size`、`ub_size`、`l2_size`、`bt_size` 等），见 [tiling-fields.md §0](tiling-fields.md#0-硬件平台容量platforminfo)。 |
| `RunInfo` | Host 内部计算状态（`baseM/N/K`、`mBlockCnt/nBlockCnt`、`tailBlockCnt`、`stepKa/stepKb`、`depthA1/depthB1`、`scaleFactorA/B`、`dbL0c`、`mTailMain` 等），不下发到 Kernel。 |
| `TilingData` | 最终输出（见上文 §2 表）。 |

### 4.1 `_calc_basic_block()`：初始分块搜索

`tiling_gen.py` 第 198–217 行。

1. **初始候选值**：
   - `baseM = align(min(M, 256), 16)`
   - `baseN = align(min(N, 256), 16)`
   - `baseK = align(min(K, BASEK_LIMIT_BY_DTYPE), 64)` ← FP4 上限 256，FP8 上限 128
2. **核利用率检查**：若 `mBlockCnt × nBlockCnt < aic_num`，调用 `_adjust_basic_block()` 重平衡。
3. **`_adjust_basic_block()`**（第 219–268 行）：
   - 优先调整 tile 数较少的方向，迭代至 `baseN ≤ baseM × 2 ∧ baseM ≤ baseN × 2`
   - 重新计算 `baseK = min(align(K, 256), L0A 可容纳的最大 K)`
4. **统计**：`mBlockCnt / nBlockCnt / totalBlockCnt / tailBlockCnt / mTailSize / nTailSize`。

### 4.2 `_optimize_edge_basic_block()`：M 方向边缘合并

`tiling_gen.py` 第 270–296 行。当 `M % baseM > 0` 且 K 内轴满足 cacheline 对齐时：

- 滑动窗口（窗口大小 = `min(WINDOW_LEN=4, mBlockCnt)`）搜索最优合并方案
- 若干 baseM 块与尾块合并为统一大小 `mTailMain`，目标最小化窗口总计算量 `perf_res`
- 输出：`mBaseTailSplitCnt`（合并后块数）与 `mTailMain`

### 4.3 `_calc_tail_basic_block()`：尾块拆分

`TilingSwat._calc_tail_basic_block()`（第 453–505 行）。当 `tailBlockCnt > 0`：

- 优先拆分 M/N 中尾块更大的方向
- 交替增长 `mTailTile`、`nTailTile`，直到 `mTailTile × nTailTile × tailBlockCnt > aic_num`
- 约束：拆分数 ≤ `ceil_div(baseM, 16)` 或 `ceil_div(baseN, 16)`

### 4.4 `_init_l0c_buffer_mode()`：L0C 缓冲

`tiling_gen.py` 第 309–311 行。

```python
dbL0c = 2 if baseM * baseN * DATA_SIZE_L0C * DB_SIZE <= l0c_size else 1
```

### 4.5 `_calc_path_specific_l1()`：L1 深度 + 步进 K + Scale 因子

`TilingSwat._calc_path_specific_l1()`（第 507–527 行）。SWAT 路径对 A、B 对称分配 L1：

1. **每块占用**（FP4/FP8 dtype 决定 `base_a_size`、`base_b_size`）：
   ```
   base_a_size       = get_size_with_datatype(dtype_AB, baseM × baseK)
   base_b_size       = get_size_with_datatype(dtype_AB, baseN × baseK)
   base_scale_a_size = align(ceil_div(baseK, MX_GROUP_SIZE), 2) × baseM
   base_scale_b_size = align(ceil_div(baseK, MX_GROUP_SIZE), 2) × baseN
   ```
2. **第一轮：对称深度搜索**：`depth_init = _get_depth_a1b1(l1_size, base_l1_size, 1)`（倍增搜索）
3. **第二轮：独立深度细化**：用剩余空间分别给 A、B 加深度，最终取较大者作为公共深度
4. **`_cal_step_ks()`**（第 371–390 行）：
   - `stepKa = depthA1 // 2`，`stepKb = depthB1 // 2`
   - 不超过 K 总块数；对齐使其互为倍数；上限 4
5. **`_cal_scale_factors()`**（第 392–424 行，公式同 §3.2）：
   - 用剩余 L1 平衡分配 Scale，`scale_init` 双侧公共因子；若一侧已满足，另一侧吃掉剩余空间

### 4.6 `_calc_scale_kl1()`：Scale 覆盖的 K 范围

`tiling_gen.py` 第 313–318 行。

```python
scaleKL1 = min(scaleFactorA * stepKa * baseK, scaleFactorB * stepKb * baseK)
```

> Step 3 Scale Coalescing 启用时此处会被 §3.4 重赋值。

### 4.7 `_calculate_default_n_buffer_num()`：L1 缓冲数

`TilingSwat._calculate_default_n_buffer_num()`（第 529–537 行）。先尝试 4 缓冲，溢出 L1 回退到 2：

```python
step_k = min(stepKa, stepKb)
kl1    = step_k * baseK
used   = get_size_with_datatype(dtype_AB, baseN * kl1) * 4
used  += baseN * ceil_div(scaleKL1, MX_GROUP_SIZE) * 2
used  += get_size_with_datatype(dtype_AB, baseM * kl1) * 4
used  += baseM * ceil_div(scaleKL1, MX_GROUP_SIZE) * 2
nBufferNum = 4 if used < l1_size else 2
```

### 4.8 `_build_tiling_data()`：组装输出

`tiling_gen.py` 第 324–348 行。

- `usedCoreNum = aic_num`（当 `totalBlockCnt > 1` 或无尾块），否则 = `tailBlockCnt × mTailTile × nTailTile`

### 4.9 A-Full-Load 策略差异

`TilingAFullLoad` 类。与 SWAT 共享 §4.1 + §4.2，差异：

| 子步骤 | 差异 |
|-------|------|
| **`_can_use_a_full_load()`**（第 298–307 行） | 五条门禁见 [fullload_tiling.md §1](fullload_tiling.md)；本变体专属约束：`mBlockCnt ≤ WINDOW_LEN=4`、`aic_num % mBlockCnt == 0`、`get_size_with_datatype(dtype_AB, maxBaseM × align(K, 64)) ≤ l1_size // 2`、`totalBlockCnt > aic_num` |
| **`_prepare_run_info()`**（第 568–572 行） | 若边缘合并存在（`mBaseTailSplitCnt > 1`），用 `mTailMain` 替换 `baseM`，确保 A 分块统一 |
| **`_calc_tail_basic_block()`**（第 574–582 行） | M 方向不拆分（`mTailTile = 1`），仅 N 方向拆分 |
| **`_calc_path_specific_l1()`**（第 584–597 行） | A 的 stepK 覆盖整个 K：`stepKa = ceil_div(K, baseK)`；先为 A + ScaleA 预留 L1，剩余给 B 流式 |
| **`_get_depth_b1_a_full_load()`**（第 599–620 行） | B 流式深度由剩余 L1 反推 |
| **`_get_scale_factor_b_a_full_load()`**（第 622–644 行） | scaleFactorB 由剩余 L1 反推（scaleFactorA 退化为 1，见 §3.3） |

B-Full-Load 与 A-Full-Load 完全对称，互换 A↔B 与 baseM↔baseN，详见 [fullload_tiling.md §3.4](fullload_tiling.md)。

### 4.10 关键常量（`tiling_gen.py` 第 22–43 行）

| 常量 | 值 | 含义 |
|------|----|----|
| `CUBE_BLOCK` | 16 | Cube 单元最小粒度 |
| `FP4_C0_SIZE` | 64 | FP4 的 C0 维度 |
| `MX_GROUP_SIZE` | 32 | MXFP per-group 大小 |
| `TILING_MXFP_DIVISOR_SIZE` | 64 | Scale 计算除数 |
| `TILING_MXFP_MULTI_BASE_SIZE` | 2 | Scale 对齐基数 |
| `MTE2_MIN_LOAD_SIZE` | 32768 | MTE2 单次最小高效 Bytes (32 KB) |
| `MTE2_CACHELINE_SIZE` | 128 | MTE2 缓存行 |
| `BASEK_LIMIT` | 4095 | baseK 上限 |
| `WINDOW_LEN` | 4 | 边缘合并 / Full-Load 行窗口 |
| `BASEM_BASEN_RATIO` | 2 | baseM/baseN 最大比例 |
| `SCALER_FACTOR_MAX` | 127 | Scale 复用因子上限 |

### 4.11 流程总览

```
get_tiling_data(M, N, K)
    │
    ├── set_platform_info(plat)
    └── _do_op_tiling()
         ├── _calc_basic_block()                  ① §4.1
         │    └── _adjust_basic_block()
         ├── _optimize_edge_basic_block()         ② §4.2
         ├── _can_use_a_full_load()               ③ §4.9 + fullload_tiling
         ├── _prepare_run_info()                  ④
         ├── _calc_tail_basic_block()             ⑤ §4.3
         ├── _init_l0c_buffer_mode()              ⑥ §4.4
         ├── _calc_path_specific_l1()             ⑦ §4.5
         │    ├── _get_depth_a1b1()
         │    ├── _cal_step_ks()
         │    └── _cal_scale_factors()            （§3.2）
         ├── _calc_scale_kl1()                    ⑧ §4.6
         ├── _calculate_default_n_buffer_num()    ⑨ §4.7
         └── _build_tiling_data()                 ⑩ §4.8
```

### 4.12 端到端示例：M=1024, N=2048, K=256（mxfp4 / SWAT）

可直接 `python3 tiling_gen.py 1024 2048 256` 验证：

1. 初始分块：`baseM=baseN=baseK=256`
2. `mBlockCnt=4, nBlockCnt=8, totalBlockCnt=32`
3. 核利用率：32 = `aic_num=32` → 无需调整；`tailBlockCnt=0`
4. 边缘优化：M 整除 baseM → 跳过；尾块拆分跳过
5. L0C：`256×256×4×2 = 524288 > 262144` → `dbL0c=1`
6. L1 深度：对称搜索后 `depthA1=depthB1=2, stepKa=stepKb=1`
7. Scale：`scaleFactorA=scaleFactorB=1`，`scaleKL1 = min(1×1×256, 1×1×256) = 256`
8. `nBufferNum=4`（占用未超 L1）
9. `usedCoreNum=32`

最终 TilingData：

```
baseM=256, baseN=256, baseK=256
stepK=1, nBufferNum=4, dbL0c=1
usedCoreNum=32
scaleKL1=256
mTailTile=1, nTailTile=1
mBaseTailSplitCnt=1, nBaseTailSplitCnt=1
```

---

## 5. 决策树落地（覆盖 analysis.md 五步）

| 步骤 | mxfp4/mxfp8 落地建议 |
|------|---------------------|
| **Step 0 变体识别** | A/B 为 FP4/FP8 ∧ 存在 per-group Scale ⇒ 命中本变体 |
| **Step 1 StreamK** | 按 [streamk_tiling.md §1](streamk_tiling.md) 门禁；通过则走 StreamK，注意 `dtype_AB` 影响 K 阈值（FP4 用 0.5B、FP8 用 1B 反推 K 比较） |
| **Step 2 Full-Load** | 按 [fullload_tiling.md §1](fullload_tiling.md) 五条门禁；通过则按 §3.3 Scale 退化处理 |
| **Step 3 Scale Coalescing** | 默认进入，按 §3.4 与 [scale_coalescing_tiling.md](scale_coalescing_tiling.md) 五条门禁逐条校验 |
| **Step 4 MTE2 Preload** | 按 [mte2_preload_tiling.md §1](mte2_preload_tiling.md) 四条门禁；通过则置 `enableMte2Preload=true`，零字段改动 |

---

## 6. 自检清单（mxfp4/mxfp8 专项）

- [ ] dtype 已确认（FP4 vs FP8），`baseK` 上限按 256/128 取值
- [ ] Scale 维度公式 §3.2 / §4.5 已逐字段写入：`baseScaleASize`、`baseScaleBSize`、`scaleFactorAMax/BMax`、`scaleInit`
- [ ] Scale 退化规则（A-Full → `scaleFactorA=1`，B-Full → `scaleFactorB=1`）已遵守
- [ ] Step 3 Scale Coalescing 五条门禁已逐条记录通过/不过原因；启用时回退轨迹已写明
- [ ] `scaleKL1` 是否被 §3.4 重赋值已显式标注
- [ ] StreamK 分支下 Step 3 跳过的声明已写入

---

## 7. 与 BatchMatMul / GroupMatmul 的关系

- **batch_matmul (MX)**：在 batch 维度串行多次 mxfp4/8 调用，外层多核切分 batch，内层 §3 Scale 流程不变 → [batch_matmul.md](batch_matmul.md)
- **group_matmul (MX)**：使用 `kAL1`/`kBL1` 替代 `kL1`，`scaleKAL1`/`scaleKBL1` 替代 `scaleKL1`；Scale Coalescing 字段映射尚待扩展 → [group_matmul.md](group_matmul.md)
