# MXFP4 量化矩阵乘 Tiling 计算流程

## 1. 概述

本文档描述了 MXFP4 量化矩阵乘算子的 **Host 端 Tiling 计算流程**。Tiling 的目标是根据输入矩阵的形状 (M, N, K) 和硬件资源（AIC 核数、L1/L0A/L0B/L0C 容量），确定最优的分块策略，使得 Kernel 在昇腾 AI 处理器上高效执行。

该 Tiling 引擎支持两种策略：
- **SWAT（Streaming，非全量加载）**：A 和 B 均以流式方式从 GM 搬运到 L1，适用于通用场景。
- **A-Full-Load（A 全量驻留）**：将整个 A 分块常驻 L1，仅流式搬运 B，适用于 M 较小、K 可完整放入 L1 的场景。

## 2. 整体架构

```
┌─────────────────────────────────────────────┐
│           QuantMatmulTilingBase              │  基类：公共入口 + 平台查询
│  ┌──────────────────────────────────────┐    │
│  │  GetTilingData(m, n, k, tilingData)  │    │
│  │    1. InitCompileInfo()  ← 查询硬件  │    │
│  │    2. InitShapeArgs()    ← 记录 MNK  │    │
│  │    3. DoOpTiling()       ← 虚函数    │    │
│  │    4. PrintTilingData()  ← 打印结果  │    │
│  └──────────────────────────────────────┘    │
└──────────────┬──────────────┬────────────────┘
               │              │
    ┌──────────▼──────┐  ┌───▼──────────────────┐
    │ TilingSwat      │  │ TilingAFullLoad       │
    │ (streaming)     │  │ (A 常驻 L1)           │
    └─────────────────┘  └───────────────────────┘
```

## 3. 关键数据结构

### 3.1 QuantMatmulPlatformInfo — 硬件平台信息

| 字段     | 含义                 | Ascend950PR_9589 值  |
|----------|---------------------|---------------------|
| aicNum   | AIC (Cube) 核数      | 32                  |
| aivNum   | AIV (Vector) 核数    | 64                  |
| l1Size   | 每核 L1 容量 (Bytes) | 524,288 (512KB)     |
| l0aSize  | L0A 容量             | 65,536 (64KB)       |
| l0bSize  | L0B 容量             | 65,536 (64KB)       |
| l0cSize  | L0C 容量             | 262,144 (256KB)     |
| ubSize   | UB 容量              | 253,952 (~248KB)    |
| l2Size   | L2 容量              | 134,217,728 (128MB) |
| btSize   | BT 容量              | 4,096               |

### 3.2 QuantMatmulRunInfo — 中间计算状态

| 字段              | 含义                                           |
|-------------------|-----------------------------------------------|
| baseM / baseN / baseK | 基础分块大小                                |
| mBlockCnt / nBlockCnt | M/N 方向的分块数                            |
| totalBlockCnt     | 总分块数 = mBlockCnt × nBlockCnt               |
| tailBlockCnt      | 尾块数 = totalBlockCnt % aicNum                |
| mTailSize / nTailSize | M/N 方向最后一块的实际大小                  |
| stepKa / stepKb   | A/B 在 L1 中每次搬运覆盖的 baseK 块数          |
| depthA1 / depthB1 | A/B 在 L1 中的缓冲深度                         |
| scaleFactorA / B  | Scale 在 L1 中的复用因子                        |
| dbL0c             | L0C 双缓冲模式 (1=单缓冲, 2=双缓冲)            |
| mTailTile / nTailTile | 尾块的进一步拆分数                          |
| mBaseTailSplitCnt | M 方向边缘合并后的块数                          |
| mTailMain         | 合并后的尾块 M 大小                             |

### 3.3 QuantMatmulTilingData — 最终输出

传递给 Kernel 的 POD 结构体，包含 baseM/N/K、尾块信息、核数、stepK、nBufferNum、dbL0c 等。

## 4. SWAT 策略详细流程

### 4.1 CalcBasicBlock — 初始分块搜索

```
输入: M, N, K, aicNum
输出: baseM, baseN, baseK, mBlockCnt, nBlockCnt, tailBlockCnt
```

**步骤：**

1. **初始候选值**：
   - `baseM = Align(min(M, 256), 16)` — 以 256 为上限，16 对齐
   - `baseN = Align(min(N, 256), 16)`
   - `baseK = Align(min(K, 256), 64)` — FP4 时上限 256，64 对齐

2. **核利用率检查**：
   - 计算 `blockNum = ⌈M/baseM⌉ × ⌈N/baseN⌉`
   - 若 `blockNum < aicNum`，调用 `AdjustBasicBlock()` 重新平衡

3. **AdjustBasicBlock — 重新平衡 M/N 分块**：
   - 根据 M/N 谁的 tile 数更多，优先调整另一方向
   - 迭代调整直到 `baseN ≤ baseM × 2` 且 `baseM ≤ baseN × 2`（避免过度倾斜）
   - 重新计算 `baseK = min(Align(K, 256), L0A可容纳的最大K)`

4. **统计分块信息**：
   - `mBlockCnt = ⌈M/baseM⌉`
   - `nBlockCnt = ⌈N/baseN⌉`
   - `totalBlockCnt = mBlockCnt × nBlockCnt`
   - `tailBlockCnt = totalBlockCnt % aicNum`
   - `mTailSize = M - (mBlockCnt-1) × baseM`
   - `nTailSize = N - (nBlockCnt-1) × baseN`

### 4.2 OptimizeEdgeBasicBlock — 边缘块合并优化

当 M 方向存在尾块（`M % baseM > 0`）且 K 的内轴满足 cacheline 对齐时：

- 使用滑动窗口（窗口大小 = min(4, mBlockCnt)）搜索最优合并方案
- 将若干个 baseM 块与尾块合并为统一大小的 `mTailMain` 块
- 目标：最小化所有窗口的总计算量 `perfRes`
- 输出：`mBaseTailSplitCnt`（合并后的块数）和 `mTailMain`（合并后的块大小）

### 4.3 CalcTailBasicBlock — 尾块拆分

当存在尾块（`tailBlockCnt > 0`）时，将尾块进一步拆分以提高核利用率：

- 优先拆分 M/N 中尾块更大的方向
- 交替增长 `mTile` 和 `nTile`，直到 `mTile × nTile × tailBlockCnt > aicNum`
- 约束：拆分数不超过 `⌈baseM/16⌉` 或 `⌈baseN/16⌉`

### 4.4 InitL0cBufferMode — L0C 缓冲模式

```
if baseM × baseN × 4(FP32累加) × 2(双缓冲) ≤ l0cSize:
    dbL0c = 2  (双缓冲)
else:
    dbL0c = 1  (单缓冲)
```

### 4.5 CalcPathSpecificL1 — L1 缓冲深度计算

SWAT 路径对 A 和 B 对称分配 L1 空间：

1. **计算每块占用**：
   - `baseASize = GetSizeWithDataType(baseM × baseK)` — FP4 时除以 2
   - `baseBSize = GetSizeWithDataType(baseN × baseK)`
   - `baseScaleASize = Align(⌈baseK/32⌉, 2) × baseM`
   - `baseScaleBSize = Align(⌈baseK/32⌉, 2) × baseN`

2. **第一轮：对称深度搜索**：
   - `baseL1Size = baseASize + baseBSize + baseScaleASize + baseScaleBSize`
   - `depthInit = GetDepthA1B1(l1Size, baseL1Size, 1)` — 二分搜索最大深度

3. **第二轮：独立深度细化**：
   - 用剩余空间分别计算 A 和 B 可以额外增加的深度
   - 最终取较大者作为公共深度，若超出 L1 则回退到非对称分配

4. **CalStepKs — 计算步进 K**：
   - `stepKa = depthA1 / 2`, `stepKb = depthB1 / 2`
   - 确保不超过 K 的总块数
   - 对齐 stepKa 和 stepKb 使其互为倍数
   - 上限为 4

5. **CalScaleFactors — Scale 复用因子**：
   - 在 A/B 数据占用确定后，用剩余 L1 空间分配 Scale 缓冲
   - 平衡分配：先计算两侧都能承受的公共因子 `scaleInit`
   - 若一侧已满足，将剩余空间全部给另一侧

### 4.6 CalcScaleKL1 — Scale 覆盖的 K 范围

```
scaleKL1 = min(scaleFactorA × stepKa × baseK,
               scaleFactorB × stepKb × baseK)
```

### 4.7 CalculateDefaultNBufferNum — L1 缓冲数

尝试 4 缓冲（quad buffer），若总占用超过 L1 则回退到 2 缓冲（double buffer）：

```
usedL1 = (B数据 × 4) + (ScaleB × 2) + (A数据 × 4) + (ScaleA × 2)
nBufferNum = usedL1 < l1Size ? 4 : 2
```

### 4.8 BuildTilingData — 组装输出

将所有中间结果打包为 `QuantMatmulTilingData`：
- `usedCoreNum`：若 `totalBlockCnt > 1` 或无尾块，使用全部 AIC 核；否则 = `tailBlockCnt × mTailTile × nTailTile`

## 5. A-Full-Load 策略差异

A-Full-Load 策略与 SWAT 共享前半部分（CalcBasicBlock + OptimizeEdgeBasicBlock），但在以下方面有关键差异：

### 5.1 适用性检查 (CanUseAFullLoad)

必须同时满足：
1. `mBlockCnt ≤ 4`（M 方向分块数不超过窗口长度）
2. `aicNum % mBlockCnt == 0`（核数能被 M 分块数整除）
3. A 分块可放入 L1 的一半：`GetSizeWithDataType(maxBaseM × Align(K, 64)) ≤ l1Size / 2`
4. `totalBlockCnt > aicNum`（总块数大于核数，否则无需复用 A）

### 5.2 PrepareRunInfo

- 若存在边缘合并（`mBaseTailSplitCnt > 1`），将 `baseM` 替换为 `mTailMain`
- 这确保 A 分块大小统一，可以常驻 L1

### 5.3 CalcTailBasicBlock

- M 方向不拆分（`mTailTile = 1`）
- 仅在 N 方向拆分尾块

### 5.4 CalcPathSpecificL1

- A 的 stepK 覆盖整个 K：`stepKa = ⌈K/baseK⌉`
- 先为 A 数据 + ScaleA 预留 L1 空间
- 剩余空间分配给 B 的流式缓冲（`GetDepthB1AFullLoad`）
- B 的 Scale 复用因子由剩余空间决定（`GetScaleFactorBAFullLoad`）

## 6. 关键常量说明

| 常量                    | 值    | 含义                                    |
|------------------------|-------|----------------------------------------|
| CUBE_BLOCK             | 16    | Cube 单元的最小粒度                      |
| FP4_C0_SIZE            | 64    | FP4 数据的 C0 维度大小                    |
| MX_GROUP_SIZE          | 32    | MXFP 量化的 Group Size                   |
| TILING_MXFP_DIVISOR_SIZE | 64  | Scale 计算的除数                         |
| TILING_MXFP_MULTI_BASE_SIZE | 2 | Scale 对齐的基数                        |
| MTE2_MIN_LOAD_SIZE     | 32768 | MTE2 搬运的最小高效大小 (32KB)            |
| MTE2_CACHELINE_SIZE    | 128   | MTE2 缓存行大小                          |
| BASEK_LIMIT            | 4095  | baseK 的上限                             |
| WINDOW_LEN             | 4     | 边缘合并的滑动窗口长度                    |
| BASEM_BASEN_RATIO      | 2     | baseM/baseN 的最大允许比例                |
| SCALER_FACTOR_MAX      | 127   | Scale 复用因子上限                        |

## 7. 示例：M=1024, N=2048, K=256

### SWAT 策略计算过程

1. **初始分块**：baseM=256, baseN=256, baseK=256
2. **分块数**：mBlockCnt=4, nBlockCnt=8, totalBlockCnt=32
3. **核利用率**：32 = 32 (aicNum)，刚好整除，无需调整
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
GetTilingData(M, N, K)
    │
    ├── InitCompileInfo()          查询硬件参数
    ├── InitShapeArgs(M, N, K)     记录问题规模
    │
    └── DoOpTiling()               策略特化入口
         │
         ├── CalcBasicBlock()       ① 初始分块搜索
         │    └── AdjustBasicBlock()   核利用率不足时重平衡
         │
         ├── OptimizeEdgeBasicBlock() ② M 方向边缘合并
         │
         ├── CanUseAFullLoad()      ③ 判断是否可用 A-Full-Load
         │
         ├── PrepareRunInfo()       ④ 策略特化准备
         │
         ├── CalcTailBasicBlock()   ⑤ 尾块拆分
         │
         ├── InitL0cBufferMode()    ⑥ L0C 双缓冲决策
         │
         ├── CalcPathSpecificL1()   ⑦ L1 深度 + Scale 因子
         │    ├── GetDepthA1B1()       L1 深度搜索
         │    ├── CalStepKs()          步进 K 计算
         │    └── CalScaleFactors()    Scale 复用因子
         │
         ├── CalcScaleKL1()         ⑧ Scale 覆盖 K 范围
         │
         ├── CalculateNBufferNum()  ⑨ L1 缓冲数决策
         │
         └── BuildTilingData()      ⑩ 组装最终输出
```
