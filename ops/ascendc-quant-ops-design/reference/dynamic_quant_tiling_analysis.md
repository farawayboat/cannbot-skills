# 动态量化三类模板：Tiling 切分逻辑分析

> 适用范围：动态量化算子（DynamicQuant / DynamicQuantV2）。scale 由 kernel 内部从输入 x 计算得出，**不是外部传入**。可选外部输入 `smooth_scales` 在量化前对 x 做平滑乘法。
>
> 参考实现：`ops-nn/quant/dynamic_quant/op_host/dynamic_quant_tiling_arch35.cpp`

---

## 1. 三类量化场景定义

| 场景 | attr `quant_mode` | 输出 scale 形状 | 切分视图 | 对应 `smooth_scales` 形状 |
|---|---|---|---|---|
| **per-token** | `"pertoken"` | `x.shape[:-1]`（每行一个 scale） | `(rowNum, rowLen)`，`rowNum = prod(x.shape[:-1])` | `[x.shape[-1]]`（逐列缩放） |
| **per-tensor** | `"pertensor"` | `[1]`（全局一个 scale） | 同 per-token，但 scale 全局归约 | `[x.shape[-1]]` |
| **per-channel** | `"perchannel"` | `x.shape[:-2] + [x.shape[-1]]`（每列一个 scale） | `(B, M, N)`，M=`x.shape[-2]`，N=`x.shape[-1]` | `[x.shape[-2]]`（逐行缩放） |

**与静态量化的本质差异：**
- 静态量化：scale 外部传入，kernel 直接用 scale 做除法/乘法
- 动态量化：scale 在 kernel 内通过 reduce（找 absMax 或 max/min）**计算出来**，再做量化；smooth_scales 是 x 的预处理系数

**smooth_scales 语义：**
- per-token / per-tensor：`x_smoothed = x × smooth_scales[col]`（列方向逐元素乘，形状 `[N]`）
- per-channel：`x_smoothed = x × smooth_scales[row]`（行方向逐元素乘，形状 `[M]`）
- MoE 场景：`smooth_scales` 形状为 `[expert_num, N]`，由 `group_index` 决定每行选哪个 expert 的 smooth

---

## 2. per-token / per-tensor 的 Tiling 流

这两类场景共用相同的核分配和 UB 判断框架，仅 scale 计算范围不同。

### 2.1 核分配（CalculateCoreNum）

```
rowLen  = x.shape[-1]                            // 每行元素数
rowNum  = prod(x.shape[:-1])                     // 总行数（= token 数）

coreNum        = max(min(vectorCoreNum, rowNum), 1)
rowPerHeadCore = ceil(rowNum / coreNum)          // 大核处理行数
rowPerTailCore = floor(rowNum / coreNum)         // 小核处理行数
headCoreNum    = rowNum % vectorCoreNum          // 使用大核的核数（尾核数 = coreNum - headCoreNum）
```

每核负责 `rowPerHeadCore` 或 `rowPerTailCore` 行，每行独立计算自己的 scale（per-token）或参与全局归约（per-tensor）。

### 2.2 UB 容量判断（CalculateTilingData）

以对齐后行长 `alignedRowLen = AlignUp<16>(rowLen)` 估算单行所需 UB：

```
单行 UB 估算（无 DB）:
    calcSize = alignedRowLen × (
        smoothBuf × 2 +   // smooth_scales: fp16/bf16 = 2B
        7 +               // x(2B) + y(1B) + scale(4B)
        offsetBuf × 4     // offset(fp32=4B)，对称量化时 offsetBuf=0
    )

单行 UB 估算（有 DB）:
    calcDbSize = alignedRowLen × (
        smoothBuf × 4 +   // smooth DB
        14 +              // x+y+scale DB: (2+1+4)×2
        offsetBuf × 8     // offset DB: 4×2
    )

maxUseUbSize = ubSize - RESERVED_LENGTH   // 预留 1024B
```

三路分支决策：

```
if calcSize > maxUseUbSize:
    // 大 shape：一行放不下 UB → 列方向再切
    useDb = true
    innerLoopEle   = floor((maxUseUbSize - 1024) / bytesPerEle / 128) × 128
                     // 以 128 元素为粒度（一个 RPT 处理 128 fp32）
    innerLoopTimes = rowLen / innerLoopEle
    innerLoopTail  = rowLen % innerLoopEle
    multiRowNum    = 1                              // 每次只处理 1 行
    quantMode      → LARGE_SHAPE / MOE_LARGE_SHAPE / PER_TENSOR_LARGE_SHAPE

elif calcDbSize > maxUseUbSize:
    // 全载无 DB：一行能装下但不够 DB
    useDb = false
    multiRowNum = floor(maxUseUbSize / calcSize)   // 一次能处理几行
    multiRowNum = min(multiRowNum, 255, rowPerCore)
    quantMode   → FULL_LOAD / MOE_FULL_LOAD / PER_TENSOR_FULL_LOAD

else:
    // 全载开 DB：最优路径
    useDb = true
    multiRowNum = floor(maxUseUbSize / calcDbSize)
    multiRowNum = min(multiRowNum, 255, rowPerCore)
    quantMode   → FULL_LOAD / MOE_FULL_LOAD / PER_TENSOR_FULL_LOAD
```

### 2.3 quantMode 与 MoE 的交叉

| 基础 mode | 无 smooth / 有 smooth | groupNum == 0 | groupNum > 0（MoE） |
|---|---|---|---|
| per-token 全载 | 均支持 | COMMON_FULL_LOAD | MOE_FULL_LOAD |
| per-token 大 shape | 均支持 | COMMON_LARGE_SHAPE | MOE_LARGE_SHAPE |
| per-tensor 全载 | 均支持 | PER_TENSOR_FULL_LOAD | MOE_PER_TENSOR_FULL_LOAD |
| per-tensor 大 shape | 均支持 | PER_TENSOR_LARGE_SHAPE | MOE_PER_TENSOR_LARGE_SHAPE |

### 2.4 TilingData 字段（per-token / per-tensor）

| 字段 | 含义 |
|---|---|
| `coreNum` | 实际活跃核数 |
| `rowLen` | 每行元素数（= x.shape[-1]） |
| `headCoreNum` | 使用 `rowPerHeadCore` 的核数 |
| `rowPerHeadCore` | 大核处理的行数 |
| `rowPerTailCore` | 小核处理的行数 |
| `multiRowNumHeadCore` | 大核每次 UB 处理的行数（由 calcSize 决定） |
| `multiRowNumTailCore` | 小核每次 UB 处理的行数 |
| `innerLoopEle` | 大 shape 时列方向切分单元（元素数） |
| `innerLoopTimes` | 大 shape 时列方向完整循环次数 |
| `innerLoopTail` | 大 shape 时列方向尾块大小 |
| `groupNum` | MoE expert 数（非 MoE 时=0） |
| `hasSmooth` | 是否有 smooth_scales 输入 |
| `dstTypeMax` | 量化目标类型最大值（如 hifloat8=32768） |

---

## 3. per-channel 的 Tiling 流

per-channel 与 per-token/per-tensor 使用**完全不同的分支**（`CalculateTilingDataForPerChannel`），核分配和 UB 切分逻辑均不同。

### 3.1 维度提取与合轴

```
nLen         = x.shape[-1]                       // 列数（= scale 的输出个数）
mLen         = x.shape[-2]                       // 行数（归约轴，每列的 absMax 跨 mLen 行计算）
totalBatchLen = prod(x.shape[:-2])               // 高维 batch 合轴
```

per-channel 的 scale 语义：每列（N 轴）对应一个 scale，通过对该列所有 M 行求 absMax（或 max/min）得到。

smooth_scales 形状为 `[mLen]`，在归约前对每行乘以对应的平滑系数。

### 3.2 三种切分模板（优先级递进）

#### 默认：SPLIT_M（总是可用）

```
quantMode = TPL_PER_CHANNEL_SPLIT_M
// 使用 workspace 存储所有 N 轴的中间结果（absMax 或 min/max），尺寸 = B × N × sizeof(float)
// 分两趟：
//   第一趟：各核归约自己的 M 块，写入 workspace[partial_max]
//   第二趟：对 workspace 做全局归约（需要核间同步）
// 切分：
nBlockSize = PER_CHANNEL_N_BASE_SIZE (=64)        // N 轴每块大小
nBlockNum  = ceil(nLen / nBlockSize)
mBlockSize = (ubSize - 8 × 4 × nBlockSize) / (nBlockSize × 3 + 1) × 2
             // 解方程：DB × (mBlock×nBlock×(2+1) + 4×nBlock×4 + mBlock×2) < ubSize
mBlockNum  = ceil(mLen / mBlockSize)
totalBlockNum = B × mBlockNum × nBlockNum         // 核间任务分配的总块数
context->SetScheduleMode(SPLIT_M_SCHEDULE_MODE=1) // 开启分 batch 调度
```

#### 第二优先：RECOMPUTE（条件：nBlockNum × totalBatchLen ≥ vectorCoreNum）

```
quantMode = TPL_PER_CHANNEL_RECOMPUTE
// 不使用额外 workspace，每核负责若干 N 块，对 M 轴做完整归约后直接写 scale
// 切 N 轴：找尾块填充比（ratio）最优的 nBlockSize
for i in [1, nMaxLoopNum=16]:
    tempNBlockSize = PER_CHANNEL_N_BASE_SIZE × i
    若 nBlockNum × totalBatchLen < vectorCoreNum: break
    更新 nBlockSize 若尾块比例更优
// 切 M 轴（UB 决定）：
mBlockSize = (ubSize - 8 × 4 × 4 × nBlockSize) / (nBlockSize × 3 + 1) × 2
mBlockNum  = ceil(mLen / mBlockSize)
totalBlockNum = totalBatchLen × nBlockNum         // 不含 mBlockNum（M 轴在核内循环）
```

#### 第三优先：FULL_LOAD（条件：完整 M 轴能装进 UB）

```
quantMode = TPL_PER_CHANNEL_FULL_LOAD
// smooth_scales（mLen 个 fp16）常驻 UB，不 DB；scale/offset（nBlock 个 fp32）DB
// 逐步增大 nBlockSize，找能装下整个 mLen 的最大 nBlockSize：
for i in [1, nMaxLoopNum=16]:
    tempNBlockSize = PER_CHANNEL_N_BASE_SIZE × i
    mBlockSizeMax = (ubSize - 2×2×4×tempNBlockSize - 2×2×tempNBlockSize) / (2×3×tempNBlockSize)
    // DB × (mBlock × nBlock × 3B + 2 × nBlock × 4B + mLen × 2B) < ubSize
    if mBlockSizeMax >= mLen: iscapable = true; nBaseLoopNum = i
    if tempNBlockSize >= nLen: break
// 多 batch 同时处理
batchBlockSize = floor(ubSize - mLen × 2) / (nBlockSize × (mLen × 3 + 2) × 2)
batchBlockNum  = ceil(totalBatchLen / batchBlockSize)
nBlockNum      = ceil(nLen / nBlockSize)
totalBlockNum  = batchBlockNum × nBlockNum
```

### 3.3 三种模板选择决策树

```
CalculateTilingDataForPerChannel():
    quantMode = SPLIT_M                          // 默认

    IsCapableForFullLoad():                      // 优先检查
        if 最大 nBlockSize 时 mLen 装得进 UB:
            quantMode = FULL_LOAD

    IsCapableForRecompute():                     // 次优检查
        if quantMode != FULL_LOAD && nBlockNum×totalBatchLen >= vectorCoreNum:
            quantMode = RECOMPUTE

    IsCapableForSplitM():                        // 收尾处理
        if quantMode == SPLIT_M:
            计算 mBlockSize + SetScheduleMode
```

优先级：FULL_LOAD > RECOMPUTE > SPLIT_M（性能从优到差，适用范围从窄到宽）

### 3.4 核间任务分配

```
coreNum       = vectorCoreNum                    // per-channel 始终全核启动
headCoreNum   = totalBlockNum % vectorCoreNum    // 大核数（处理多一个 block）
headCoreNum   = headCoreNum > 0 ? headCoreNum : vectorCoreNum
blockPerHead  = ceil(totalBlockNum / vectorCoreNum)
blockPerTail  = blockPerHead - 1
useDb         = true                             // per-channel 始终开 DB
```

### 3.5 TilingData 字段（per-channel 专用）

| 字段 | 含义 |
|---|---|
| `totalBatchLen` | 高维 batch 合轴后大小 = prod(x.shape[:-2]) |
| `mLen` | M 轴大小 = x.shape[-2]（归约轴） |
| `mBlockSize` | 每次 UB 处理的 M 行数（RECOMPUTE/SPLIT_M 专用） |
| `mTailBlockSize` | M 轴尾块大小 |
| `mBlockNum` | M 轴切分块数 |
| `nLen` | N 轴大小 = x.shape[-1]（= scale 输出维度） |
| `nBlockSize` | N 轴每块大小（= nBaseSize × nBaseLoopNum） |
| `nTailBlockSize` | N 轴尾块大小 |
| `nBlockNum` | N 轴切分块数 |
| `nBaseSize` | VF 内 N 轴最小并行单元（固定=64） |
| `nBaseLoopNum` | VF 内 N 轴循环次数（= nBlockSize / nBaseSize） |
| `blockPerHead` | 大核处理的块数 |
| `blockPerTail` | 小核处理的块数 |
| `totalBlockNum` | 总块数（核间任务调度单位） |
| `batchBlockSize` | FULL_LOAD 时每次 UB 处理的 batch 数 |
| `batchTailBlockSize` | FULL_LOAD batch 尾块大小 |
| `batchBlockNum` | FULL_LOAD batch 切分块数 |

---

## 4. TilingKey 组合

TilingKey = f(useDb, quantMode, hasSmooth, isSymmetrical)

```
useDb        : {FALSE=0, TRUE=1}
quantMode    : {COMMON_FULL_LOAD=0, COMMON_LARGE_SHAPE=1,
                MOE_FULL_LOAD=2, MOE_LARGE_SHAPE=3,
                PER_TENSOR_FULL_LOAD=4, PER_TENSOR_LARGE_SHAPE=5,
                EMPTY_TENSOR=6,
                PER_CHANNEL_FULL_LOAD=7, PER_CHANNEL_RECOMPUTE=8, PER_CHANNEL_SPLIT_M=9,
                MOE_PER_TENSOR_FULL_LOAD=10, MOE_PER_TENSOR_LARGE_SHAPE=11}
hasSmooth    : {FALSE=0, TRUE=1}
isSymmetrical: {FALSE=0, TRUE=1}
```

特殊规则：
- LARGE_SHAPE 和 EMPTY_TENSOR：`useDb` 固定为 `TRUE`（进入这些分支时已强制设置）
- per-channel 三模板：`useDb` 固定为 `TRUE`
- MOE 场景：`hasSmooth` 固定为 `TRUE`（无 smooth 的 MoE 不支持）
- DynamicQuant（V1）：`isSymmetrical` 固定 `TRUE`（只有对称量化）

---

## 5. Workspace 使用

```
// per-token / per-tensor（全局归约用）
normalWorkSpace  = coreNum × sizeof(float)               // 对称
normalWorkSpace  = coreNum × sizeof(float) × 2           // 非对称（存 min 和 max）

// per-channel SPLIT_M（存完整 N 轴的中间结果）
perChannelWorkSpace = totalBatchLen × nLen × sizeof(float)  // 对称
perChannelWorkSpace × 2                                     // 非对称

// 共同基础
SYS_WORKSPACE_SIZE = 16MB                                // 固定基础
workSpace = SYS_WORKSPACE_SIZE + 业务 workspace
```

---

## 6. 完整 Tiling 计算流（伪代码）

```
RunFusionKernelTiling():
    ResetLargeTilingParams()
    isSymmetrical = (outputNum != 3)              // V1 对称，V2 非对称

    1. GetCompileInfo()       → vectorCoreNum, ubSize
    2. CheckOpParams()        → 校验 dtype/shape/attr
                                → hasSmooth, isPerChannel_, quantMode_(初值), groupNum
    3. if isEmptyTensor:      → DoEmptyTensorTiling(); return

    4. if not isPerChannel_:
        CalculateCoreNum()    → rowLen, rowNum, coreNum, rowPerHeadCore, rowPerTailCore
        CalculateTilingData() → 三路 UB 判断 → useDb, quantMode_, multiRowNum[Head/Tail]
                                            → innerLoopEle/Times/Tail（大 shape）
        SetTilingData()       → 写 TilingData 结构体（per-token/per-tensor 字段）

    5. else:
        CalculateTilingDataForPerChannel()
            → nLen, mLen, totalBatchLen
            → IsCapableForFullLoad()    → quantMode=FULL_LOAD?
            → IsCapableForRecompute()   → quantMode=RECOMPUTE?
            → IsCapableForSplitM()      → 固化 mBlockSize
            → 核间分配: headCoreNum, blockPerHead, blockPerTail
            SetTilingDataForPerChannel() → 写 TilingData 结构体（per-channel 字段）

    6. SetTilingKey()         → key = f(useDb, quantMode_, hasSmooth, isSymmetrical_)
    7. context->SetBlockDim(coreNum)
    8. workSpaces[0] = SYS_WORKSPACE_SIZE + 业务 workspace
    9. if PER_TENSOR: SetScheduleMode(1)   // batch mode
```

---

## 7. 三类场景切分差异速查

| 维度 | per-token | per-tensor | per-channel |
|---|---|---|---|
| **scale 计算** | 每行独立 absMax | 所有行归约到全局 absMax | 每列跨所有 M 行归约 |
| **核分配轴** | 按行（rowNum）分核 | 按行（rowNum）分核 | 按任务块（totalBlockNum）分核 |
| **全核启动** | 否（min(coreNum, rowNum)） | 否 | 是（vectorCoreNum） |
| **UB 主判断** | 行能否放进 UB | 同左 | M 能否全部装进 UB |
| **DB 使用** | 视 UB 大小决定 | 视 UB 大小决定 | 固定开启 |
| **切 N 轴** | 仅大 shape 时（innerLoop） | 仅大 shape 时 | 始终（nBlockSize，最小粒度=64） |
| **smooth 维度** | `[N]`（逐列） | `[N]`（逐列） | `[M]`（逐行） |
| **Workspace** | coreNum × 4B | coreNum × 4B | 最大 B×N×4B（SPLIT_M） |
| **isSymmetrical 影响** | 是否输出 offset，workspace × 2 | 同左 | 同左 |

---

## 8. 与静态量化（quantize）的设计对比

| 维度 | static quant（quantize） | dynamic quant |
|---|---|---|
| **scale 来源** | 外部输入，kernel 直接读 | kernel 内计算（reduce） |
| **合轴策略** | MergeInputShape：统一合到 2D/3D | 不合轴，直接用原始 rowLen/rowNum |
| **核分配轴** | 视 mode 选 blockAxis（行/列竞争） | per-token/tensor 固定按行；per-channel 按 block |
| **UB 字节模型** | bytesPerElem = Σ(xBytes+yBytes+scaleBytes+zpBytes)×DB | bytesPerRow = 行宽 × (smoothBuf×2+7+offsetBuf×4)×DB |
| **per-channel** | native-perchannel：baseN×baseLen 二维 tile | 三档模板（fullload/recompute/splitm），nBaseSize=64 固定粒度 |
| **额外输出** | 无（y 一个输出） | scale（必须）+ offset（V2 非对称，可选） |
| **多核同步** | per-head 有 blockUnion | per-tensor 需 workspace 跨核归约；per-channel SPLIT_M 需两趟 |

---

## 9. 参考来源

| 函数 | 文件位置 |
|---|---|
| `CalculateCoreNum` | `dynamic_quant_tiling_arch35.cpp:488` |
| `CalculateTilingData`（三路 UB） | `dynamic_quant_tiling_arch35.cpp:510` |
| `IsCapableForFullLoad` | `dynamic_quant_tiling_arch35.cpp:569` |
| `IsCapableForRecompute` | `dynamic_quant_tiling_arch35.cpp:606` |
| `IsCapableForSplitM` | `dynamic_quant_tiling_arch35.cpp:649` |
| `CalculateTilingDataForPerChannel` | `dynamic_quant_tiling_arch35.cpp:667` |
| `SetTilingData` / `SetTilingDataForPerChannel` | `dynamic_quant_tiling_arch35.cpp:451,707` |
| TilingKey 定义 | `dynamic_quant_struct.h` |
| TilingData 结构体 | `dynamic_quant_arch35_tilingdata.h` |
