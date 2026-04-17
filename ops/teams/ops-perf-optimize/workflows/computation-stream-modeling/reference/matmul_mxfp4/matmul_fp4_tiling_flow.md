# MXFP4 量化矩阵乘 Tiling 计算流程

## 1. 概述

本文档描述了 MXFP4 量化矩阵乘算子的 **Host 端 Tiling 计算流程**。Tiling 的目标是根据输入矩阵的形状 (M, N, K) 和硬件资源（AIC 核数、L1/L0A/L0B/L0C 容量），确定最优的分块策略，使得 Kernel 在昇腾 AI 处理器上高效执行。

该 Tiling 引擎支持两种策略：
- **SWAT（Streaming，非全量加载）**：A 和 B 均以流式方式从 GM 搬运到 L1，适用于通用场景。
- **A-Full-Load（A 全量驻留）**：将整个 A 分块常驻 L1，仅流式搬运 B，适用于 M 较小、K 可完整放入 L1 的场景。

完整实现见 [tiling_gen.py](../../scripts/matmul_mxfp4/tiling_gen.py)（Python 单文件，无需编译）。

## 2. 整体架构

```
┌─────────────────────────────────────────────┐
│              TilingBase                      │  基类：公共入口 + 平台配置
│  ┌──────────────────────────────────────┐    │
│  │  get_tiling_data(m, n, k)            │    │
│  │    1. set_platform_info(plat)        │    │
│  │    2. _do_op_tiling()   ← 子类实现  │    │
│  │    3. _print_tiling_data()           │    │
│  └──────────────────────────────────────┘    │
└──────────────┬──────────────┬────────────────┘
               │              │
    ┌──────────▼──────┐  ┌───▼──────────────────┐
    │ TilingSwat      │  │ TilingAFullLoad       │
    │ (streaming)     │  │ (A 常驻 L1)           │
    └─────────────────┘  └───────────────────────┘
```

## 3. 关键数据结构

### 3.1 PlatformInfo — 硬件平台信息

对应 `tiling_gen.py` 中 `PlatformInfo` dataclass。

| 字段       | 含义                 | Ascend950 默认值      |
|------------|---------------------|----------------------|
| aic_num    | AIC (Cube) 核数      | 32                   |
| aiv_num    | AIV (Vector) 核数    | 64                   |
| l1_size    | 每核 L1 容量 (Bytes) | 524,288 (512KB)      |
| l0a_size   | L0A 容量             | 65,536 (64KB)        |
| l0b_size   | L0B 容量             | 65,536 (64KB)        |
| l0c_size   | L0C 容量             | 262,144 (256KB)      |
| ub_size    | UB 容量              | 253,952 (~248KB)     |
| l2_size    | L2 容量              | 134,217,728 (128MB)  |
| bt_size    | BT 容量              | 4,096                |

### 3.2 RunInfo — 中间计算状态

对应 `tiling_gen.py` 中 `RunInfo` dataclass。

| 字段                  | 含义                                           |
|-----------------------|-----------------------------------------------|
| baseM / baseN / baseK | 基础分块大小                                    |
| mBlockCnt / nBlockCnt | M/N 方向的分块数                                |
| totalBlockCnt         | 总分块数 = mBlockCnt × nBlockCnt               |
| tailBlockCnt          | 尾块数 = totalBlockCnt % aic_num               |
| mTailSize / nTailSize | M/N 方向最后一块的实际大小                      |
| stepKa / stepKb       | A/B 在 L1 中每次搬运覆盖的 baseK 块数          |
| depthA1 / depthB1     | A/B 在 L1 中的缓冲深度                         |
| scaleFactorA / B      | Scale 在 L1 中的复用因子                        |
| dbL0c                 | L0C 双缓冲模式 (1=单缓冲, 2=双缓冲)            |
| mTailTile / nTailTile | 尾块的进一步拆分数                              |
| mBaseTailSplitCnt     | M 方向边缘合并后的块数                          |
| mTailMain             | 合并后的尾块 M 大小                             |

### 3.3 TilingData — 最终输出

对应 `tiling_gen.py` 中 `TilingData` dataclass。传递给 Kernel 的结构体，包含 baseM/N/K、尾块信息、核数、stepK、nBufferNum、dbL0c 等。

## 4. SWAT 策略详细流程

对应 `tiling_gen.py` 中 `TilingSwat` 类。

### 4.1 _calc_basic_block() — 初始分块搜索

```
输入: self.m, self.n, self.k, self.plat.aic_num
输出: run.baseM, run.baseN, run.baseK, run.mBlockCnt, run.nBlockCnt, run.tailBlockCnt
```

**步骤：**

1. **初始候选值**（`tiling_gen.py` 第 198–203 行）：
   - `baseM = align(min(M, 256), 16)` — 以 256 为上限，16 对齐
   - `baseN = align(min(N, 256), 16)`
   - `baseK = align(min(K, 256), 64)` — FP4 时上限 256，64 对齐

2. **核利用率检查**（第 205–207 行）：
   - 计算 `block_num = ceil_div(M, baseM) × ceil_div(N, baseN)`
   - 若 `block_num < aic_num`，调用 `_adjust_basic_block()` 重新平衡

3. **_adjust_basic_block() — 重新平衡 M/N 分块**（第 219–268 行）：
   - 根据 M/N 谁的 tile 数更多，优先调整另一方向
   - 迭代调整直到 `baseN ≤ baseM × 2` 且 `baseM ≤ baseN × 2`（避免过度倾斜）
   - 重新计算 `baseK = min(align(K, 256), L0A 可容纳的最大 K)`

4. **统计分块信息**（第 212–217 行）：
   - `mBlockCnt = ceil_div(M, baseM)`
   - `nBlockCnt = ceil_div(N, baseN)`
   - `totalBlockCnt = mBlockCnt × nBlockCnt`
   - `tailBlockCnt = totalBlockCnt % aic_num`
   - `mTailSize = M - (mBlockCnt - 1) × baseM`
   - `nTailSize = N - (nBlockCnt - 1) × baseN`

### 4.2 _optimize_edge_basic_block() — 边缘块合并优化

对应 `tiling_gen.py` 第 270–296 行。

当 M 方向存在尾块（`M % baseM > 0`）且 K 的内轴满足 cacheline 对齐时：

- 使用滑动窗口（窗口大小 = `min(4, mBlockCnt)`）搜索最优合并方案
- 将若干个 baseM 块与尾块合并为统一大小的 `mTailMain` 块
- 目标：最小化所有窗口的总计算量 `perf_res`
- 输出：`mBaseTailSplitCnt`（合并后的块数）和 `mTailMain`（合并后的块大小）

### 4.3 _calc_tail_basic_block() — 尾块拆分

对应 `tiling_gen.py` 中 `TilingSwat._calc_tail_basic_block()`（第 453–505 行）。

当存在尾块（`tailBlockCnt > 0`）时，将尾块进一步拆分以提高核利用率：

- 优先拆分 M/N 中尾块更大的方向
- 交替增长 `m_tile` 和 `n_tile`，直到 `m_tile × n_tile × tailBlockCnt > aic_num`
- 约束：拆分数不超过 `ceil_div(baseM, 16)` 或 `ceil_div(baseN, 16)`

### 4.4 _init_l0c_buffer_mode() — L0C 缓冲模式

对应 `tiling_gen.py` 第 309–311 行。

```python
if baseM * baseN * DATA_SIZE_L0C * DB_SIZE <= l0c_size:
    dbL0c = 2  # 双缓冲
else:
    dbL0c = 1  # 单缓冲
```

### 4.5 _calc_path_specific_l1() — L1 缓冲深度计算

对应 `tiling_gen.py` 中 `TilingSwat._calc_path_specific_l1()`（第 507–527 行）。

SWAT 路径对 A 和 B 对称分配 L1 空间：

1. **计算每块占用**：
   - `base_a_size = get_size_with_datatype(FP4, baseM × baseK)` — FP4 时除以 2
   - `base_b_size = get_size_with_datatype(FP4, baseN × baseK)`
   - `base_scale_a_size = align(ceil_div(baseK, 32), 2) × baseM`
   - `base_scale_b_size = align(ceil_div(baseK, 32), 2) × baseN`

2. **第一轮：对称深度搜索**：
   - `base_l1_size = base_a_size + base_b_size + base_scale_a_size + base_scale_b_size`
   - `depth_init = _get_depth_a1b1(l1_size, base_l1_size, 1)` — 倍增搜索最大深度

3. **第二轮：独立深度细化**：
   - 用剩余空间分别计算 A 和 B 可以额外增加的深度
   - 最终取较大者作为公共深度，若超出 L1 则回退到非对称分配

4. **_cal_step_ks() — 计算步进 K**（第 371–390 行）：
   - `stepKa = depthA1 // 2`, `stepKb = depthB1 // 2`
   - 确保不超过 K 的总块数
   - 对齐 stepKa 和 stepKb 使其互为倍数
   - 上限为 4

5. **_cal_scale_factors() — Scale 复用因子**（第 392–424 行）：
   - 在 A/B 数据占用确定后，用剩余 L1 空间分配 Scale 缓冲
   - 平衡分配：先计算两侧都能承受的公共因子 `scale_init`
   - 若一侧已满足，将剩余空间全部给另一侧

### 4.6 _calc_scale_kl1() — Scale 覆盖的 K 范围

对应 `tiling_gen.py` 第 313–318 行。

```python
scaleKL1 = min(scaleFactorA * stepKa * baseK,
               scaleFactorB * stepKb * baseK)
```

### 4.7 _calculate_default_n_buffer_num() — L1 缓冲数

对应 `tiling_gen.py` 中 `TilingSwat._calculate_default_n_buffer_num()`（第 529–537 行）。

尝试 4 缓冲（quad buffer），若总占用超过 L1 则回退到 2 缓冲（double buffer）：

```python
step_k = min(stepKa, stepKb)
kl1 = step_k * baseK
used  = get_size_with_datatype(FP4, baseN * kl1) * 4   # B 数据 × 4
used += baseN * ceil_div(scaleKL1, 32) * 2              # ScaleB × 2
used += get_size_with_datatype(FP4, baseM * kl1) * 4   # A 数据 × 4
used += baseM * ceil_div(scaleKL1, 32) * 2              # ScaleA × 2
nBufferNum = 4 if used < l1_size else 2
```

### 4.8 _build_tiling_data() — 组装输出

对应 `tiling_gen.py` 第 324–348 行。

将所有中间结果打包为 `TilingData`：
- `usedCoreNum`：若 `totalBlockCnt > 1` 或无尾块，使用全部 AIC 核；否则 = `tailBlockCnt × mTailTile × nTailTile`

## 5. A-Full-Load 策略差异

对应 `tiling_gen.py` 中 `TilingAFullLoad` 类。

A-Full-Load 策略与 SWAT 共享前半部分（`_calc_basic_block` + `_optimize_edge_basic_block`），但在以下方面有关键差异：

### 5.1 适用性检查 (_can_use_a_full_load)

对应 `tiling_gen.py` 第 298–307 行。必须同时满足：

1. `mBlockCnt ≤ 4`（M 方向分块数不超过窗口长度）
2. `aic_num % mBlockCnt == 0`（核数能被 M 分块数整除）
3. A 分块可放入 L1 的一半：`get_size_with_datatype(FP4, maxBaseM × align(K, 64)) ≤ l1_size // 2`
4. `totalBlockCnt > aic_num`（总块数大于核数，否则无需复用 A）

### 5.2 _prepare_run_info()

对应 `tiling_gen.py` 第 568–572 行。

- 若存在边缘合并（`mBaseTailSplitCnt > 1`），将 `baseM` 替换为 `mTailMain`
- 这确保 A 分块大小统一，可以常驻 L1

### 5.3 _calc_tail_basic_block()

对应 `tiling_gen.py` 第 574–582 行。

- M 方向不拆分（`mTailTile = 1`）
- 仅在 N 方向拆分尾块

### 5.4 _calc_path_specific_l1()

对应 `tiling_gen.py` 第 584–597 行。

- A 的 stepK 覆盖整个 K：`stepKa = ceil_div(K, baseK)`
- 先为 A 数据 + ScaleA 预留 L1 空间
- 剩余空间分配给 B 的流式缓冲（`_get_depth_b1_a_full_load`，第 599–620 行）
- B 的 Scale 复用因子由剩余空间决定（`_get_scale_factor_b_a_full_load`，第 622–644 行）

## 6. 关键常量说明

对应 `tiling_gen.py` 顶部常量定义（第 22–43 行）。

| 常量                        | 值    | 含义                                    |
|----------------------------|-------|----------------------------------------|
| CUBE_BLOCK                 | 16    | Cube 单元的最小粒度                      |
| FP4_C0_SIZE                | 64    | FP4 数据的 C0 维度大小                    |
| MX_GROUP_SIZE              | 32    | MXFP 量化的 Group Size                   |
| TILING_MXFP_DIVISOR_SIZE   | 64    | Scale 计算的除数                         |
| TILING_MXFP_MULTI_BASE_SIZE | 2    | Scale 对齐的基数                         |
| MTE2_MIN_LOAD_SIZE         | 32768 | MTE2 搬运的最小高效大小 (32KB)            |
| MTE2_CACHELINE_SIZE        | 128   | MTE2 缓存行大小                          |
| BASEK_LIMIT                | 4095  | baseK 的上限                             |
| WINDOW_LEN                 | 4     | 边缘合并的滑动窗口长度                    |
| BASEM_BASEN_RATIO          | 2     | baseM/baseN 的最大允许比例                |
| SCALER_FACTOR_MAX          | 127   | Scale 复用因子上限                        |

## 7. 示例：M=1024, N=2048, K=256

可直接运行验证：

```bash
python3 tiling_gen.py 1024 2048 256
```

### SWAT 策略计算过程

1. **初始分块**：baseM=256, baseN=256, baseK=256
2. **分块数**：mBlockCnt=4, nBlockCnt=8, totalBlockCnt=32
3. **核利用率**：32 = 32 (aic_num)，刚好整除，无需调整
4. **尾块**：tailBlockCnt = 32 % 32 = 0（无尾块）
5. **边缘优化**：M=1024 能被 baseM=256 整除，无尾块，跳过
6. **尾块拆分**：tailBlockCnt=0，跳过
7. **L0C 模式**：256×256×4×2 = 524,288 > 262,144 → dbL0c=1（单缓冲）
8. **L1 深度**：对称搜索后 depthA1=depthB1=2, stepKa=stepKb=1
9. **Scale 因子**：scaleFactorA=1, scaleFactorB=1
10. **scaleKL1** = min(1×1×256, 1×1×256) = 256
11. **nBufferNum**：计算总占用后选择 4 缓冲
12. **usedCoreNum** = 32（totalBlockCnt > 1）

### 最终 Tiling 输出

```
baseM=256, baseN=256, baseK=256
stepK=1, nBufferNum=4, dbL0c=1
usedCoreNum=32
scaleKL1=256
mTailTile=1, nTailTile=1
mBaseTailSplitCnt=1, nBaseTailSplitCnt=1
```

## 8. 流程图

```
get_tiling_data(M, N, K)                       # TilingBase 入口
    │
    ├── set_platform_info(plat)                 配置硬件参数
    │
    └── _do_op_tiling()                         策略特化入口
         │
         ├── _calc_basic_block()                ① 初始分块搜索
         │    └── _adjust_basic_block()            核利用率不足时重平衡
         │
         ├── _optimize_edge_basic_block()       ② M 方向边缘合并
         │
         ├── _can_use_a_full_load()             ③ 判断是否可用 A-Full-Load
         │
         ├── _prepare_run_info()                ④ 策略特化准备
         │
         ├── _calc_tail_basic_block()           ⑤ 尾块拆分
         │
         ├── _init_l0c_buffer_mode()            ⑥ L0C 双缓冲决策
         │
         ├── _calc_path_specific_l1()           ⑦ L1 深度 + Scale 因子
         │    ├── _get_depth_a1b1()                L1 深度搜索
         │    ├── _cal_step_ks()                   步进 K 计算
         │    └── _cal_scale_factors()             Scale 复用因子
         │
         ├── _calc_scale_kl1()                  ⑧ Scale 覆盖 K 范围
         │
         ├── _calculate_default_n_buffer_num()  ⑨ L1 缓冲数决策
         │
         └── _build_tiling_data()               ⑩ 组装最终输出
```
