# 归并排序算法（MrgSort 外部归并）

**适用场景**: 数据量超过单核 UB 容量，需要多核并行排序 + 跨核归并。

---

## 0. 方案适用约束

**本方案的四阶段架构基于大规模 MrgSort 外部归并排序**，适用条件如下：

| 条件 | 要求 | 说明 |
|------|------|------|
| **数据规模** | totalElements > 1M | 小规模数据可直接用 Sort 高阶 API，无需四阶段 |
| **排序方式** | MrgSort 外部归并 | 依赖 MrgSort API 的多路归并能力 |
| **平台约束** | ascend910b (A2) | 需使用高阶 MrgSort API |

### 0.1 不同规模下的方案选择

| 数据规模 | 推荐方案 | 核心API | 特点 |
|---------|---------|---------|------|
| **< 8K 元素** | Sort 高阶 API 单次调用 | `Sort<T, true>` | 简单直接，无需分批 |
| **8K ~ UB 容量上限** | Sort 高阶 API 分批调用 | `Sort<T, true>` | API 处理分批排序 |
| **> UB 容量上限** | **四阶段外部归并方案** | `Sort<T, true>` + `MrgSort<T, true>` | 多核并行 + 跨核归并 |

### 0.2 四阶段方案的本质

**本质**：基于 MrgSort 4-way 外部归并的多核并行排序框架。

**核心假设**：
1. 数据量足够大，单个核无法一次性排序完成
2. MrgSort API 可处理 4 路归并（MRG_SORT_ELEMENT_LEN = 4）
3. 多核并行可显著减少 tile 内排序时间
4. 核间同步（SyncAll）开销较大，应最小化

**不适用场景**：
- 数据规模 < 100K 元素：四阶段 overhead 可能超过收益
- 需要 ArgMax/ArgMin（K=1）：有专门的 ArgMax API，更高效

---

## 1. 方案设计

### 1.1 四阶段架构

当输入数据量超过单核 UB 容量时，采用四阶段架构：

| Phase | 职责 | 核数参与 | 数据流 |
|-------|------|---------|--------|
| **Phase 1** | 各核并行 tile 排序 | 全核 | GM → UB → Sort → workspace |
| **Phase 2** | 各核独立归并自己的 tiles | 全核 | workspace → UB → MrgSort → workspace |
| **Phase 3** | 跨核归并（逐步减少路数至 ≤ M） | 递减 | workspace → UB → MrgSort → workspace |
| **Phase 4** | Core 0 最终归并（≤ M 路）+ Extract 输出 | 1 核 | workspace → UB → Extract → GM |

> **Phase 3/4 边界**：Phase 3 循环条件为 `while listNum > M`（M=4），当路数降至 ≤ 4 时退出，剩余 ≤ 4 路交由 Phase 4 完成最终归并。因此 Phase 4 的输入路数始终 ≤ M。

### 1.2 tiling 切分设计

#### 1.2.1 tileSize 选择

实际代码中 tileSize 是**固定常量**而非计算结果：
```cpp
static constexpr uint32_t TILE_SIZE = 4096;
```

| tileSize | Phase 1 UB | 空余 UB | 评价 |
|----------|-----------|--------|------|
| **4096** | 136 KB | 56 KB | **常量最优值** |
| 4800 | 160 KB | 32 KB | 实测性能不如 4096 |
| 5120 | 170 KB | 21 KB | UB 更紧张，性能下降 |

#### 1.2.2 Tile 切分计算

```
输入: N(总元素数), coreNum(总核数), TILE_SIZE=4096
常量: TOPK_LIST_MAX=4, TOPK_PROPOSAL_SIZE=8, TOPK_SORT_NUM=32

// 1. 获取 UB 大小
ubSize = GetPlatformInfo().GetUbSize()    // 910b: 192KB

// 2. 计算各阶段每元素 UB 占用
phase1BytesPerElem = sizeof(DTYPE_X) + sizeof(float) + sizeof(uint32_t)
                     + 3 × TOPK_PROPOSAL_SIZE                    // = 34B
mergeBytesPerElem   = 2 × TOPK_LIST_MAX × TOPK_PROPOSAL_SIZE    // = 64B
outputBytesPerElem  = 2 × TOPK_LIST_MAX × TOPK_PROPOSAL_SIZE
                     + TOPK_LIST_MAX × (sizeof(float) + sizeof(uint32_t) + sizeof(DTYPE_X))
                                                                 // = 104B

// 3. 验证 tileSize: TILE_SIZE × 34B ≤ ubSize → 4096×34=136KB ≤ 192KB ✓

// 4. 各阶段单次处理元素数（对齐 TOPK_SORT_NUM）
//    onceMaxElementsMerge: (192KB / 64B) / 32 × 32 = 3040 / 32 × 32 = 3008
//    onceMaxElementsOutput: (192KB / 104B) / 32 × 32 = 1846 / 32 × 32 = 1824
onceMaxElementsMerge  = (ubSize / mergeBytesPerElem)  / TOPK_SORT_NUM × TOPK_SORT_NUM
onceMaxElementsOutput = (ubSize / outputBytesPerElem) / TOPK_SORT_NUM × TOPK_SORT_NUM

// 5. Tile 切分
totalTiles      = ceil(N / TILE_SIZE)
frontCoreTiles  = ceil(totalTiles / coreNum)
usedCore        = ceil(totalTiles / frontCoreTiles)
lastCoreTiles   = totalTiles - (usedCore - 1) × frontCoreTiles
lastTileSize    = N - TILE_SIZE × (totalTiles - 1)
elementsPerCore = frontCoreTiles × TILE_SIZE
```

#### 1.2.3 TilingData 结构

```cpp
struct SortTilingData910b {
    int64_t coreNum;              // 实际使用核数
    int64_t frontCoreTiles;       // 前 coreNum-1 核的 tile 数
    int64_t lastCoreTiles;        // 尾核 tile 数
    int64_t totalTiles;           // 总 tile 数
    int64_t elementsPerCore;      // 前 coreNum-1 核处理的元素数
    int64_t tileSize;             // tileSize（常量 4096）
    int64_t lastTileSize;         // 最后一个 tile 的元素数
    int64_t totalElements;        // 总元素数 N
    int64_t onceMaxElementsMerge; // Phase 2/3 单次归并元素数
    int64_t onceMaxElementsOutput;// Phase 4 单次输出元素数
};
```

#### 1.2.4 Workspace 大小计算

**用户 Workspace 计算**：
```cpp
static constexpr uint32_t PROPOSAL_BYTES = 8;   // 1 个 proposal = 8 字节
static constexpr uint32_t ALIGN_32 = 32;        // 对齐粒度
size_t wsPerCore = (static_cast<size_t>(elementsPerCore) * PROPOSAL_BYTES * 2 + ALIGN_32 - 1)
                   / ALIGN_32 * ALIGN_32;       // 每核预留的 proposal 格式空间（双缓存）
size_t usrWorkspaceSize = static_cast<size_t>(usedCore) * wsPerCore;
```

**关键点**：用户 workspace 需按**核数分配**（`usedCore * wsPerCore`），而非按总元素数分配，防止末核数据越界。

**系统 Workspace 计算**：
```cpp
auto ascendcPlatform = platform_ascendc::PlatformAscendC(context->GetPlatformInfo());
size_t sysWorkspaceSize = ascendcPlatform.GetLibApiWorkSpaceSize();
```

---

### 1.3 kernel 实现设计

#### 1.3.1 通用变量和关键常量定义

**关键常量**：

```cpp
static constexpr uint32_t TILE_SIZE = 4096;              // tileSize
static constexpr uint32_t TOPK_LIST_MAX = 4;             // M-way 归并路数
static constexpr uint32_t TOPK_SORT_NUM = 32;            // Sort/MrgSort API 对齐粒度
static constexpr uint32_t TOPK_PROPOSAL_SIZE = 8;        // 1 个 proposal = 8 字节（float×2）
static constexpr uint32_t TOPK_BLOCK_UB = 32;            // UB 对齐粒度（32 字节）
```

**通用变量**：

| 变量符号 | 含义 | 来源 |
|---------|------|------|
| N | 总元素数 | 输入参数 |
| K | top K 值 | 输入参数 |
| C | 使用核数 | tiling 计算 |
| T | tileSize | tiling 计算（推荐 4096） |
| M | MRG_SORT_ELEMENT_LEN（通常=4） | 硬件常量 |
| U | UB 大小（192KB） | 硬件规格 |
| S_c | 单核 tile 数 | ceil(ceil(N/T)/C) |
| E_c | 单核元素数 | S_c × T |

**Phase 2 归并状态变量**（关键）：

| 变量符号 | 含义 | 初始值 | 更新方式 |
|---------|------|--------|---------|
| `listNum_` | 当前轮次待归并数列数 | S_c | `ceil(listNum_ / 4)` |
| `currentElements_` | 每路地址间隔（元素数） | T | `currentElements_ × 4` |
| `currentTailElements_` | 尾块实际长度 | `(blockIdx_ == coreNum_-1) ? lastTileSize_ : tileSize_` | **公式：`currentElements_ × (remainListNum-1) + currentTailElements_`** |

**变量关系说明**：
- `currentElements_`：决定地址间隔，用于寻址（寻址时乘 ×2 转为 float 索引）
- `currentTailElements_`：决定尾块有效长度，用于读取（可能 < 地址间隔）
- **尾块初始值区分**：尾核（blockIdx_ == coreNum_-1）的最后一个 tile 是残缺的

#### 1.3.2 计算逻辑（伪代码）

**Phase 1：各核并行 tile 排序**

```
输入：N 个元素（GM）
输出：ceil(N/T) 个有序 tile → workspace[0]
核间分配：
  前 (C-1) 核：各处理 S_c 个 tile
  尾核：处理 ceil(N/T) - (C-1) × S_c 个 tile

计算逻辑（每核循环）：
  for tileIdx in [0, myTiles):
    globalOffset = blockIdx × S_c × T + tileIdx × T
    curTileSize = (tileIdx == lastTile) ? lastTileSize : T
    Pad(-inf)
    DataCopyPad(GM → UB)
    Cast(DTYPE_X → float)
    Concat(value + index → proposal)
    Sort(proposal)
    DataCopyPad(UB → workspace[globalOffset])
```

**截断逻辑概述（跨 Phase 2/3 统一）**：

```
核心规则：
  truncationFlag ← false                        // 跨阶段持久化，标记「上一轮输出」是否被截断
  每轮归并时：
    if currentElements × M ≥ K:                 // 本轮理论输出 ≥ K → 需截断本轮输出
      执行截断归并（输出限制为 K）
      truncationFlag ← true                     // 归并后标记：本轮输出被截断，影响下一轮的读取长度
    else:
      执行正常归并（输出全部数据）
      truncationFlag ← false

  // 关键：truncationFlag 描述的是上一轮输出状态，决定本轮 InitGroup 的读取长度
  // 首次触发截断时，truncationFlag 仍为 false → 读完整数据 → 正确
  // 下一轮时 truncationFlag 为 true → 读 min(currentElements, K) → 正确

标志语义（由 Phase2InitGroup / Phase3Init 读取）：
  truncationFlag == false → effectiveLength = currentElements_（上一轮输出完整，读全量）
  truncationFlag == true  → effectiveLength = min(currentElements_, K)（上一轮已截断，读截断量）

触发时机取决于 shape 与 K：
  K 较小 → Phase 2 某轮即触发截断 → 剩余 Phase 2 轮次 + Phase 3 全部截断
  K 较大 → Phase 2 全程正常归并 → Phase 3 才首次触发（或全程不触发）
```

**Phase 2：各核独立归并**

```
输入：每核 S_c 个有序 tile（workspace 核内区域）
归并轮次：ceil(log_M(S_c)) 轮 M-way 归并
输出：C 个有序数列（分散在各核 workspace 区域）

计算逻辑（每核独立）：
  listNum = S_c
  currentElements = T
  currentTailElements = (blockIdx == C-1) ? lastTileSize : T
  truncationFlag = false
  workspaceInput = workspaceGm[0]
  workspaceOutput = workspaceGm[1]

  while listNum != 1:
    nextElements = currentElements × M

    // 关键顺序：先执行归并（此时 truncationFlag 为上一轮状态），再置标志
    if nextElements >= K:
      Phase2TruncatedMergeRound()   // truncationFlag 仍为旧值，InitGroup 读入完整数据
      truncationFlag = true         // 归并后标记：本轮输出已截断
    else:
      Phase2NormalMergeRound()
      truncationFlag = false

    // 轮次结束统一更新参数（截断和非截断分支共用）
    currentGroupNum = (listNum + M - 1) / M
    remainListNum = listNum - (currentGroupNum - 1) × M
    currentTailElements = currentElements × (remainListNum - 1) + currentTailElements
    listNum = currentGroupNum
    currentElements = currentElements × M

    workSpaceFlag = (workSpaceFlag + 1) % 2
    workspaceInput = workspaceGm[workSpaceFlag]
    workspaceOutput = workspaceGm[1 - workSpaceFlag]
```

**Phase 3：跨核归并**

```
输入：C 个有序数列（workspace 各核区域）
      若 truncationFlag == true  → 每路长度 = K
      若 truncationFlag == false → 每路长度 = currentElements（Phase 2 末轮输出）
归并轮次：ceil(log_M(C))-1 轮
退出条件：listNum ≤ M 时循环终止，剩余 ≤ M 路交给 Phase 4 处理

计算逻辑：
  workspaceInput = workspaceGm[workSpaceFlag]
  workspaceOutput = workspaceGm[1 - workSpaceFlag]

  // Round 0：每路有效长度取决于 Phase 2 截断状态
  listLen = truncationFlag ? K : min(currentElements, K)
  groups = ceil(C / M)

  for each group in Round 0:
    for i in [0, M):
      coreIdx = groupIdx × M + i
      if coreIdx < C:
        offsets[i] = GetCoreWsOffset(coreIdx)
        listRemainElements[i] = listLen

    // Round 0 输出固定为 K（不足 K 则输出全部）
    stopThreshold = allRemainElements - K
    while allRemainElements > stopThreshold:
      CopyIn → MrgSort → CopyOut
      UpdateSortInfo()

  SyncAll()
  workSpaceFlag = (workSpaceFlag + 1) % 2
  workspaceInput = workspaceGm[workSpaceFlag]
  workspaceOutput = workspaceGm[1 - workSpaceFlag]

  // Round 1+：若此前未截断，在此阶段仍可能首次触发
  listNum = groups
  currentElements = listLen × M          // 非固定 K×M，取决于 listLen

  while listNum > M:
    // 关键：effectiveLen 基于上一轮留下的 truncationFlag 计算（读入阶段使用）
    effectiveLen = truncationFlag ? K : (currentElements / M)

    groups = ceil(listNum / M)
    for each group:
      for i in [0, M):
        blockNum = groupIdx × M + i
        if blockNum < listNum:
          offsets[i] = blockNum × currentElements × 2
          listRemainElements[i] = effectiveLen

      stopThreshold = allRemainElements - K
      while allRemainElements > stopThreshold:
        CopyIn → MrgSort → CopyOut
        UpdateSortInfo()

    // 归并完成后，检查本轮输出是否触发截断（影响下一轮读取）
    if currentElements × M ≥ K:
      truncationFlag = true

    SyncAll()
    workSpaceFlag = (workSpaceFlag + 1) % 2
    workspaceInput = workspaceGm[workSpaceFlag]
    workspaceOutput = workspaceGm[1 - workSpaceFlag]
    listNum = groups
    currentElements = currentElements × M
```

**Phase 4：最终归并 + 输出**

```
输入：≤ 4 个有序数列（每路长度由截断状态决定：已截断→K，未截断→currentElements）
输出：K 个元素 → GM（仅 Core 0）

计算逻辑：
  workspaceInput = workspaceGm[workSpaceFlag]  // 继承 Phase 3 输出位置

  // 继承 Phase 3 结束状态
  for i in [0, listNum):
    if i < listNum - 1:
      listRemainElements[i] = currentElements
    else:
      listRemainElements[i] = currentTailElements

  allRemainElements = K × listNum  // 总输入 = K × listNum
  stopThreshold = allRemainElements - K

  while allRemainElements > stopThreshold:
    CopyIn → MrgSort → Extract → CopyOut(GM)
    UpdateSortInfo()

  SyncAll()  // 等待 Core 0 完成输出
```

#### 1.3.3 UB 管理

**阶段切换与分阶段分配**：

Phase 2/3 归并不需要 Extract 相关 buffer，通过 `pipe_.Reset()` 分阶段分配 UB，使 Phase 2/3 可用更大批次：

```
Phase 1 结束：
  pipe_.Reset()  // 释放 Phase 1 UB（各核独立执行）
  pipe_.InitBuffer(......)  // 重新分配 Phase 2、3 UB（mergeBytesPerElem/元素）
Phase 3 结束：
  pipe_.Reset()
  pipe_.InitBuffer(......)  // 重新分配 Phase 4 UB（outputBytesPerElem/元素）
```

**关键易错点：kernel Init 必须对 tilingData 传入值对齐**

```cpp
// ✅ 正确：kernel Init 对齐到 TOPK_SORT_NUM (32)
onceMaxElementsMerge_ = tilingData->onceMaxElementsMerge / TOPK_SORT_NUM * TOPK_SORT_NUM;
onceMaxElementsOutput_ = tilingData->onceMaxElementsOutput / TOPK_SORT_NUM * TOPK_SORT_NUM;
```

**Phase 1 UB 分配（34B/元素）**：

| Buffer | 大小 | 用途 |
|--------|------|------|
| inputQueue | T × 2B | DTYPE_X 输入 |
| inputValueTempBuf | T × 4B | DTYPE_X→float 转换 |
| sortedValueIndexUb | T × 4B | 索引 |
| concatTempBuf | T × 8B | Concat tmp |
| sortTempBuf | T × 8B | Sort tmp |
| sortedValueUb | T × 8B | Sort 输出 |


**Phase 2/3 UB 分配（64B/元素）**：

| Buffer | 大小 | 用途 |
|--------|------|------|
| sortedQueue | 4 × onceMaxElemsMerge × 8B | 归并输出 |
| copyInQueue | 4 × onceMaxElemsMerge × 8B | 归并输入 |

UB 占用：`TOPK_LIST_MAX × onceMaxElementsMerge × mergeBytesPerElem = ubSize` ✓

**Phase 4 UB 分配（104B/元素）**：

| Buffer | 大小 | 用途 |
|--------|------|------|
| sortedQueue | 4 × onceMaxElemsOutput × 8B | 归并输出 |
| copyInQueue | 4 × onceMaxElemsOutput × 8B | 归并输入 |
| castValueQueue | 4 × onceMaxElemsOutput × 4B | value 提取 |
| castIndexQueue | 4 × onceMaxElemsOutput × 4B | index 提取 |
| outValueQueue | 4 × onceMaxElemsOutput × 2B | DTYPE_X 输出 |

UB 占用：`TOPK_LIST_MAX × onceMaxElementsOutput × outputBytesPerElem ≤ ubSize` ✓

#### 1.3.4 workspace 管理

**物理布局**（双缓存，各占一半物理空间）：

```
物理 workspace 空间布局：
┌─────────────────── wsHalfFloats ───────────────────┐┌───── wsHalfFloats ─────┐
│ workspaceGm_[0]                                     ││ workspaceGm_[1]        │
│ 基址：workSpace                                     ││ 基址：workSpace +      │
│ 大小：wsHalfFloats                                  ││       wsHalfFloats     │
│ 核数据：core0, core1, ..., core(C-1)                ││ 核数据：core0, core1, ││
│       （一轮归并的数据）                             ││ ..., core(C-1)（下一轮）││
└─────────────────────────────────────────────────────┘└────────────────────────┘
```

**计算公式**：

```cpp
wsPerCoreBytes = (E_c × TOPK_PROPOSAL_SIZE × 2 + TOPK_BLOCK_UB - 1) / TOPK_BLOCK_UB × TOPK_BLOCK_UB;
wsTotalFloats = C × wsPerCoreBytes / sizeof(float);
wsHalfFloats = wsTotalFloats / 2;  // 双缓存各占一半

workspaceGm_[0].SetGlobalBuffer(workSpace, wsHalfFloats);
workspaceGm_[1].SetGlobalBuffer(workSpace + wsHalfFloats, wsHalfFloats);
```

**核偏移**：`GetCoreWsOffset(i) = i × E_c × 2`（核 i 的 proposal 数据起始偏移）

---

**workspace 地址排布核心符号**：

| 符号 | 含义 | Phase 2 | Phase 3 Round 0 | Phase 3 Round 1+ |
|------|------|---------|-----------------|-------------------|
| `coreStride` | 相邻核的基址间隔 | `E_c × 2` | `E_c × 2` | - |
| `listStrideInGroup` | 同一 group 内相邻两路地址间隔 | `currentElements × 2` | `E_c × 2`（跨核读取） | `currentElements × 2` |
| `groupStride` | 相邻 group 输出起始地址间隔 | `M × currentElements × 2` | `K × M × 2` | `M × currentElements × 2` |
| `groupSize` | 单个 group 输出数据量 | `M × currentElements × 2` | `K × M × 2` | `K × M × 2` |

---

**Phase 1 workspace 排布**

Phase 1 各核并行 tile 排序，数据写入 **workspace[0]** 的各自核区域。

```
workspace[0] 排布（Phase 1 输出）：
┌──────────────────────────────────────────────────────────────────────────────────┐
│                                      workspace[0]                                  │
│ ┌──────────coreStride──────────┐ ┌──────────coreStride──────────┐                 │
│ │ core0                        │ │ core1                        │ ...  core(C-1)  │
│ │ tile0  tile1  ...  tile(S-1) │ │ tile0  tile1  ...  tile(S-1) │     (尾核可能   │
│ │ [T×2]  [T×2]       [T×2]    │ │ [T×2]  [T×2]       [T×2]    │      更少 tile) │
│ └──────────────────────────────┘ └──────────────────────────────┘                 │
│ 核偏移：GetCoreWsOffset(0)=0      GetCoreWsOffset(1)=E_c×2                        │
│ tile偏移：GetCoreWsOffset(core) + tileIdx × T × 2                                 │
└──────────────────────────────────────────────────────────────────────────────────┘
```

**Phase 1 地址计算**：
```
核基址 = GetCoreWsOffset(blockIdx)
tile 偏移 = 核基址 + tileIdx × T × 2
```

---

**Phase 2 workspace 排布**

Phase 2 各核独立归并，数列始终位于**核专属 workspace 区域**内，每轮归并 source→destination workspace 交替。

**Phase 2 Round 1 排布**（输入：workspace[0] 核区域的 S_c 个 tiles）：

```
核 blockIdx_ 的 workspace 区域（基址 = coreBase = GetCoreWsOffset(blockIdx_)）：

 输入（workspace[0] 核区域）：
 ┌──────────────────────────────────────────────────────────────────────┐
 │ list0       list1       list2       list3       ...    list(S_c-1)   │
 │ [T×2]       [T×2]       [T×2]       [T×2]             [T×2/残缺]    │
 └──────────────────────────────────────────────────────────────────────┘
    ↓ M-way 归并 (group 0)      ↓ M-way 归并 (group 1)    ...

 输出（workspace[1] 核区域）：
 ┌──────────────────groupStride──────────────────┐┌────────groupStride────┐
 │ group0 归并输出                                ││ group1 归并输出        │...
 │ [currentElements×M×2]                          ││ [currentElements×M×2]  │
 └───────────────────────────────────────────────┘└───────────────────────┘
   wsOutOffset = coreBase                        wsOutOffset = coreBase + groupStride
```

**Phase 2 Round 1 地址计算**：
```
输入（4路）：offsets[i] = coreBase + (groupIdx × M + i) × listStrideInGroup
                             = coreBase + (groupIdx × M + i) × currentElements × 2
输出：      wsOutOffset   = coreBase + groupIdx × groupStride
                             = coreBase + groupIdx × M × currentElements × 2
```

**Phase 2 Round N（listNum > M）排布**：

```
输入（workspace[flag]，上一轮 group 输出）：
 ┌──────────────────groupStride──────────────────┐┌────────groupStride────┐
 │ list0 (group0上轮输出)                         ││ list1 (group1上轮输出) │...
 │ [currentElements×2]                            ││ [currentElements×2]    │
 └───────────────────────────────────────────────┘└───────────────────────┘
    ↓ M-way 归并

 输出（workspace[1-flag]）：
 ┌─────────────────────newGroupStride───────────────────┐
 │ newGroup0 归并输出                                    │...
 │ [currentElements×M×2]                                 │
 └──────────────────────────────────────────────────────┘
```

**Phase 2 地址计算（通用）**：
```
// 输入偏移
offsets[i] = coreBase + (groupIdx × M + i) × listStrideInGroup
           = GetCoreWsOffset(blockIdx_) + (groupIdx × M + i) × currentElements × 2

// 输出偏移
wsOutOffset = coreBase + groupIdx × groupStride
            = GetCoreWsOffset(blockIdx_) + groupIdx × M × currentElements × 2
```

---

**Phase 3 workspace 排布**

Phase 3 跨核归并，数列来源按轮次区分：

**Phase 3 Round 0 排布**（从各核 workspace 区域读取）：

```
输入 workspace[flag]（继承 Phase 2 输出位置）：
 ┌─coreStride─┐ ┌─coreStride─┐ ┌─coreStride─┐ ┌─coreStride─┐
 │ core0      │ │ core1      │ │ core2      │ │ core3      │ ... core(C-1)
 │ [E_c×2]    │ │ [E_c×2]    │ │ [E_c×2]    │ │ [E_c×2]    │
 └────────────┘ └────────────┘ └────────────┘ └────────────┘
   listStrideInGroup = coreStride = E_c × 2

 输出 workspace[1-flag]：
 ┌──────groupSize──────┐ ┌──────groupSize──────┐
 │ group0 归并输出      │ │ group1 归并输出      │ ...
 │ [K×M×2]              │ │ [K×M×2]              │
 └─────────────────────┘ └─────────────────────┘
   groupStride = K × M × 2
```

**Phase 3 Round 0 地址计算**：
```
// 输入偏移（跨核读取，使用 coreStride）
offsets[i] = GetCoreWsOffset(groupIdx × M + i)  // listStrideInGroup = coreStride

// 输出偏移
wsOutOffset = groupIdx × groupStride = groupIdx × K × M × 2
```

**Phase 3 Round 1+ 排布**（从上一轮 group 输出读取）：

```
输入 workspace[flag]（Round 0 输出）：
 ┌───groupSize───┐ ┌───groupSize───┐ ┌───groupSize───┐ ┌───groupSize───┐
 │ group0        │ │ group1        │ │ group2        │ │ group3        │ ...
 │ [K×M×2]       │ │ [K×M×2]       │ │ [K×M×2]       │ │ [K×M×2]       │
 └───────────────┘ └───────────────┘ └───────────────┘ └───────────────┘
   listStrideInGroup = currentElements × 2  (= K×M × 2)

 输出 workspace[1-flag]：
 ┌───────newGroupSize───────┐
 │ newGroup0 归并输出       │ ...
 │ [K×M×2]                  │
 └──────────────────────────┘
   groupStride = M × currentElements × 2  (= K×M×M × 2)
```

**Phase 3 Round 1+ 地址计算**：
```
// 输入偏移（使用 proposal 偏移）
offsets[i] = (groupIdx × M + i) × listStrideInGroup
           = (groupIdx × M + i) × currentElements × 2

// 输出偏移
wsOutOffset = groupIdx × groupStride = groupIdx × M × currentElements × 2
```

**Phase 3 地址计算对比**：

| 轮次 | `listStrideInGroup` | `groupStride` | 数列来源 |
|------|---------------------|---------------|---------|
| **Round 0** | `E_c × 2`（coreStride） | `K × M × 2` | 从各核 workspace 区域读取 |
| **Round 1+** | `currentElements × 2` | `M × currentElements × 2` | 从上一轮 group 输出读取 |

---

**Phase 4 workspace 排布**

Phase 4 由 Core 0 从 workspace 读取最终 ≤4 路有序数列，归并后输出到 GM。

```
输入 workspace[flag]（继承 Phase 3 输出位置）：
 ┌──────────────────────────────────────────────────────────┐
 │ list0          list1          list2          list3       │
 │ [currentElements×2] 或 [currentTailElements×2]（尾块）   │
 └──────────────────────────────────────────────────────────┘
   listStrideInGroup = currentElements × 2

 输出：GM（仅 Core 0）
 ┌──────────────┐
 │ K 个元素      │
 │ value + index │
 └──────────────┘
```

---

## 2. 关键设计要点

### 2.1 workspace 双缓存设计要点

#### 2.1.1 双缓存设计机制

**本质**：`workSpaceFlag_` 标记数据实际存在的位置，实现读写分离。

**设计预期**：
- Phase 1：各核并行 tile 排序，数据写入 **workspace[0]**
- Phase 2 初始：`workSpaceFlag_ = 0`，表示数据位于 **workspace[0]**
- Phase 2 循环：读取 `workspaceInput` → 归并排序 → 写入 `workspaceOutput` → 交换 flag
- Phase 3 循环：同样每轮归并后交换 flag
- **每一轮归并后都必须交换 flag**，无论是 Phase 2 还是 Phase 3

#### 2.1.2 workspaceFlag 交换说明

| 阶段 | 归并前 flag 值 | 归并后 flag 值 | 输入位置 | 输出位置 | flag 交换时机 | 说明 |
|------|---------------|---------------|---------|---------|--------------|------|
| **Phase 1** | - | - | GM | workspace[0] | 无（初始写入） | 各核 tile 排序结果写入 workspace[0] |
| **Phase 2 Round 1** | 0（初始化） | 1 | workspace[0] | workspace[1] | **Round 1 结束后** | Phase 1，数据在 workspace[0] → 第一轮归并结束，交换后数据在 workspace[1] |
| **Phase 2 Round 2** | 1 | 0 | workspace[1] | workspace[0] | **Round 2 结束后** | 第一轮 → 第二轮归并结果，交换后数据在 workspace[0] |
| **Phase 2 Round N** | N-1 轮结果 | N 轮结果 | workspace[flag] | workspace[1-flag] | **每轮结束后** | 奇数轮数据在 [1]，偶数轮数据在 [0] |
| **Phase 3 Round 1** | N 轮结果 | 交换后的值 | workspace[flag] | workspace[1-flag] | **每轮结束后** | 继承 Phase 2 输出位置，跨核归并第一轮 |
| **Phase 3 Round 2** | Round 0 结果 | 交换后的值 | workspace[flag] | workspace[1-flag] | **每轮结束后** | Round 0 → Round 1 归并结果 |
| **Phase 3 Round M** | M-1 轮结果 | M 轮结果 | workspace[flag] | workspace[1-flag] | **每轮结束后** | 直到 listNum ≤ 4 |
| **Phase 4** | M 轮结果 | 全排序的最后一轮归并输出无交换 | workspace[flag] | GM | 无（最终输出） | Core 0 从 Phase 3 输出位置读取，输出到 GM |

**交换公式**：
```cpp
workSpaceFlag_ = (workSpaceFlag_ + 1) % 2;           // 0→1 或 1→0
workspaceInput_ = workspaceGm_[workSpaceFlag_];      // 新一轮的输入位置
workspaceOutput_ = workspaceGm_[1 - workSpaceFlag_]; // 新一轮的输出位置
```

#### 2.1.3 workspace 按核分配的设计要点
1. workspace 按**核数分配**，而非按总元素数 N 分配，防止末核数据越界
2. **workspaceGm_[0] 和 workspaceGm_[1] 各占一半物理空间**，大小都是 wsHalfFloats
3. **每个 workspace 都包含所有核的完整数据**（core0 到 coreN-1）
4. 核数据在**每个 workspace 内独立分布**，从偏移 0 开始，偏移 = 核ID × E_c × 2
5. 核 C-1 的偏移 `(C-1) × E_c × 2` < `wsHalfFloats`，在任何 workspace 中都不越界
6. 归并轮数决定使用 workspace[0] 还是 workspace[1]，奇偶交替

**workspace 地址分配（关键易错点）**：

```cpp
// ✅ 正确：先按字节计算并对齐，再转换
int64_t wsPerCoreBytes = (elementsPerCore_ * TOPK_PROPOSAL_SIZE * 2 + TOPK_BLOCK_UB - 1)
                          / TOPK_BLOCK_UB * TOPK_BLOCK_UB;  // 字节对齐
int64_t wsTotalFloats = coreNum_ * wsPerCoreBytes / sizeof(float);  // 转 float 数
int64_t wsHalfFloats = wsTotalFloats / 2;  // 双缓存各占一半

workspaceGm_[0].SetGlobalBuffer((__gm__ float*)(workSpace), wsHalfFloats);
workspaceGm_[1].SetGlobalBuffer((__gm__ float*)(workSpace) + wsHalfFloats, wsHalfFloats);
```

**教训**：workspace 计算必须先按字节对齐，再转换为 float 数。直接用元素数计算会导致地址错误。

### 2.2 SyncAll 时机

**原理**：Phase 2 各核独立归并自己的 tiles，多轮归并之间无需核间同步；Phase 3 仅在每轮归并结束时同步。

| 阶段 | SyncAll 时机 | SyncAll 次数 | 说明 |
|------|-------------|-------------|------|
| Phase 1 | 无 | 0 次 | 各核并行 tile 排序，无核间依赖 |
| Phase 2 结束时 | 等待所有核完成 | 1 次 | Phase 2 结束后进入 Phase 3 |
| Phase 3 每轮归并结束时 | 等待所有核完成本轮 | 每轮 1 次 | 跨核归并需要核间数据同步 |
| Phase 4 结束时 | 等待 Core 0 完成输出 | 1 次 | 最终输出完成 |

**典型场景 SyncAll 总次数**：假设 C=40 核，Phase 3 需要 2 轮归并（40→10→≤4），则总 SyncAll = 1 + 2 + 1 = **4 次**。

### 2.3 Phase 2/3 UB 分离设计

**原理**：Phase 2、3 归并不需要 Extract 相关 buffer，通过 `pipe_.Reset()` 分阶段分配 UB，使 Phase 2、3 可用更大批次。

| 阶段 | 原方案 | 分离后 | 收益 |
|------|--------|--------|------|
| Phase 2 | outputBytesPerElem/元素（5 buffer） | **mergeBytesPerElem/元素**（2 buffer） | onceMaxElems 显著提升 |
| Phase 4 | outputBytesPerElem/元素 | outputBytesPerElem/元素 | 不变 |

---

## 3. 常见易错点及定位手段

**常见错误分类与定位策略**：

| 报错现象 | 错误根因 | 定位手段 | 典型场景 |
|---------|---------|---------|---------|
| AIC_ERROR, ERROR code:(0, 0x1000, 0) | **VEC 指令参数错误** | 对比 API 约束、检查 API 入参是否合法 | API 选择错误、入参未对齐、事件同步缺失 |
| AIC_ERROR (mte out of bound, 0x800000) | **地址越界错误** | 走读代码，梳理每一轮循环的地址是否满足方案预期 | workspace 溢出、偏移计算错误、数据错位 |
| 死循环、结果异常、AIC_ERROR等 | **逻辑错误** | 检查循环流程完整性、状态更新是否正确 | 循环退出条件错误、参数更新错误、workspaceFlag管理错误等 |

---

### 3.1 VEC 指令参数错误

#### 3.1.1 UB 地址对齐（32B）—— API 入参约束

**约束**：所有向量 API 要求操作的 LocalTensor 起始地址 32B 对齐。

| dtype | sizeof(T) | offset 需为几的倍数 |
|-------|-----------|-------------------|
| fp16/DTYPE_X | 2B | 16 |
| fp32 | 4B | 8 |
| int8 | 1B | 32 |

**定位手段**：检查 API 调用前 LocalTensor 的偏移是否满足对齐要求。

**正确做法**：
- 使用 `DataCopyPad` 在 GM→UB 时自动填充
- 或先 `Duplicate(buf, 0, alignedCount)` 填充整块，再覆盖有效部分

**API 使用层面错误**（详见 [api-mrgsort.md](../ascendc-api-best-practices/references/api-mrgsort.md) 常见错误）：
- MrgSort4 禁用（910b 平台）
- MrgSort 输入必须有序
- 使用自定义函数替代 GetSortLen/GetSortOffset
- 索引初始化缺少 MTE2→V 事件同步
- onceMaxElements 必须对齐到 TOPK_SORT_NUM
- Phase 1 UB 对齐计算使用统一 alignTile

---

### 3.2 地址越界错误

#### 3.2.1 LocalTensor::operator[] 是元素偏移

**关键**：`LocalTensor[]` 是元素偏移，不是字节偏移。

**定位手段**：检查 LocalTensor 索引计算是否误用字节偏移。

```cpp
LocalTensor<float> buf;
buf[10]  // 偏移 10 个 float 元素 = 40 字节，不是 10 字节
```

#### 3.2.2 workspace 溢出

**约束**：归并尾部处理偏移不能超出分配区域。

**定位手段**：走读代码，计算每个核的最大偏移 `GetCoreWsOffset(coreNum_-1) + elementsPerCore_ * 2`，验证是否小于 `wsHalfFloats`。

#### 3.2.3 GetCoreWsOffset 计算错误

**约束**：核偏移计算直接用乘法，不能用 GetSortLen 包装。

**定位手段**：检查 GetCoreWsOffset 实现是否正确。

```cpp
// ❌ 错误：用 GetSortLen 包装
int64_t GetCoreWsOffset(int coreId) {
    return GetSortLen<float>(coreId * elementsPerCore_);
}
// ✅ 正确：直接乘法计算（不能用 GetSortLen 包装）
int64_t GetCoreWsOffset(int coreId) {
    return coreId * elementsPerCore_ * 2;  // 核偏移 = 核ID × E_c × 2
}
```

#### 3.2.4 Phase 2 截断分支流程控制错误

**约束**：使用 `if-else` 两分支结构，在循环前进行参数初始化，在循环末尾统一执行参数更新和 workspace 双缓存交换。

**定位手段**：走读代码，检查分支结构是否为 `if-else` 两分支，workspace 交换是否在循环末尾统一执行，每一轮循环的地址偏移和截断处理是否符合设计预期。

```cpp
// ✅ 正确示例
__aicore__ inline void Phase2IntraCoreMerge()
{
    int64_t myWsOffset = GetCoreWsOffset(blockIdx_);
    listNum_ = (blockIdx_ < coreNum_ - 1) ? frontCoreTiles_ : lastCoreTiles_;
    currentElements_ = tileSize_;
    currentTailElements_ = (blockIdx_ == coreNum_ - 1) ? lastTileSize_ : tileSize_;
    truncationFlag_ = false;
    workSpaceFlag_ = 0;
    workspaceInput_ = workspaceGm_[0];
    workspaceOutput_ = workspaceGm_[1];

    while (listNum_ != 1) {
        int64_t nextElements = currentElements_ * TOPK_LIST_MAX;
        if (nextElements >= kVal_) {
            Phase2TruncatedMergeRound(myWsOffset);
            truncationFlag_ = true;  // 归并完成后设置
        } else {
            Phase2NormalMergeRound(myWsOffset);
            truncationFlag_ = false;
        }

        // 关键：参数更新在循环末尾统一执行
        uint32_t currentGroupNum = (listNum_ + TOPK_LIST_MAX - 1) / TOPK_LIST_MAX;
        uint32_t remainListNum = listNum_ - (currentGroupNum - 1) * TOPK_LIST_MAX;
        // 关键：用旧的 currentElements_ 计算尾块长度
        currentTailElements_ = currentElements_ * (remainListNum - 1) + currentTailElements_;
        listNum_ = currentGroupNum;
        currentElements_ = currentElements_ * TOPK_LIST_MAX;

        // workspace 双缓存交换（循环末尾统一执行）
        workSpaceFlag_ = (workSpaceFlag_ + 1) % 2;
        workspaceInput_ = workspaceGm_[workSpaceFlag_];
        workspaceOutput_ = workspaceGm_[1 - workSpaceFlag_];
    }
}
```

---

### 3.3 逻辑错误

#### 3.3.1 归并循环必须按照顺序调用 UpdateSortInfo()

**约束**：每个归并循环都必须调用 UpdateSortInfo()，否则会导致代码死循环。

**定位手段**：检查归并循环是否按照搬入、设置MrgSort有效路、执行MrgSort、更新MrgSort状态、搬出的顺序调用，并检查执行过程中的地址偏移和状态更新是否符合方案预期。


#### 3.3.2 Phase 2 尾块长度更新

**约束**：Phase 2 每轮归并结束后，尾块长度必须用公式 `currentElements_ × (remainListNum - 1) + currentTailElements_` 计算，且**先用旧的 currentElements_ 再更新**。

**定位手段**：走读代码，检查参数更新顺序是否符合方案预期。

**核心公式**：
```
currentTailElements_ = currentElements_ * (remainListNum - 1) + currentTailElements_;  // 先用旧的 currentElements_
listNum_ = currentGroupNum;
currentElements_ = currentElements_ * TOPK_LIST_MAX;    // 后更新 currentElements_
```

**公式含义**：
- `remainListNum`：最后一个 group 的实际路数（可能 < 4）
- `currentElements_`：当前轮次每路的地址间隔
- 新尾块长度 = (前 remainListNum-1 路的完整长度) + (上一轮尾块的残缺长度)

**推导示例**（核39，lastTileSize=1040）：

| Round | listNum | remainListNum | currentElements | currentTailElements | 说明 |
|-------|---------|---------------|-----------------|--------------------|------|
| 0 | 923 | 3 | 4096 | 1040 | 初始：923 个 tile，尾 tile 1040 元素 |
| 1 | 231 | 3 | 16384 | 1040 | 923→231，尾 group 3 路，尾块仍 1040 |
| 2 | 58 | 2 | 65536 | **17424** | 231→58，尾 group 2 路：16384×(2-1)+1040=17424 |

**关键检查点**：

| 检查项 | 说明 |
|--------|------|
| 尾块更新公式 | 是否使用 `currentElements_ × (remainListNum-1) + currentTailElements_` |
| 尾块有效长度 | 是否单独计算 `effectiveTailLength`（而非复用 `effectiveLength`） |
| 尾块地址计算 | 是否使用地址间隔 `currentElements_` 而非有效长度 |
| remainListNum 计算 | `remainListNum = listNum_ - (totalGroups-1) × TOPK_LIST_MAX` |

#### 3.3.3 归并循环终止条件

**约束**：终止条件是 `allRemainElements_ > stopThreshold`，其中 `stopThreshold = allRemainElements_ - kVal_`。

**定位手段**：检查归并循环终止条件是否正确。

---

## 4. 关键检查清单

### 4.1 方案适用性检查

- [ ] 数据规模是否 > 1M 元素？
- [ ] 是否 ascend910b 平台？（MrgSort4 禁用）

### 4.2 方案设计阶段

- [ ] tileSize 是否设为 4096？
- [ ] workspace 是否按核数分配？

### 4.3 动态参数检查（禁止写死）

- [ ] **Phase 2 循环条件**是否为 `while (listNum_ != 1)`？（最后一轮归并融入循环）
- [ ] **listNum 更新**是否为 `CeilDiv(listNum_, TOPK_LIST_MAX)`？
- [ ] **addressStride 更新**是否为 `addressStride_ * TOPK_LIST_MAX`？
- [ ] 所有参数是否使用统一公式？

### 4.4 地址计算阶段

- [ ] **Phase 2 尾块长度更新是否使用公式？**（`currentElements_ × (remainListNum-1) + currentTailElements_`）
- [ ] **参数更新顺序是否正确？**（先用旧的 currentElements_ 计算尾块长度，再更新 currentElements_）
- [ ] **尾块有效长度是否单独计算？**
- [ ] **尾块地址计算是否使用地址间隔而非有效长度？**
- [ ] **remainListNum 是否正确计算？**

### 4.5 归并循环检查（新增）

- [ ] **每个归并循环是否都调用 UpdateSortInfo()？**（否则死循环）
- [ ] **Phase 3 是否移除了 `if (coreNum <= 1) return;` 检查？**（单核也需要执行）
- [ ] **workspace 大小是否先按字节计算再转 float 数？**
- [ ] **GetCoreWsOffset 是否用直接乘法而非 GetSortLen？**
- [ ] **Phase 1 UB 是否用统一的 alignTile 对齐？**
- [ ] **归并循环终止条件是否正确？**（`allRemainElements_ > allRemainElements_ - kVal_`）
- [ ] **min() 函数参数类型是否一致？**（添加 `static_cast<int64_t>(kVal_)`）

---

## 5. Kernel 实现模板

### 5.1 Process() 流程框架

```cpp
__aicore__ inline void Process()
{
    // Phase 1: 各核并行 tile 排序
    uint32_t myTiles = (blockIdx_ < coreNum_ - 1) ? frontCoreTiles_ : lastCoreTiles_;
    for (uint32_t t = 0; t < myTiles; t++) {
        int64_t globalOffset = blockIdx_ * frontCoreTiles_ * tileSize_ + t * tileSize_;
        uint32_t curTileSize = (blockIdx_ == coreNum_ - 1 && t == myTiles - 1) ? lastTileSize_ : tileSize_;
        SortInSingleCore(curTileSize, globalOffset);
    }
    // Phase 2, 3 UB 分配    
    pipe_.Reset();
    onceMaxElements_ = onceMaxElementsMerge_;
    pipe_.InitBuffer(sortedQueue_, TOPK_DOUBLE_BUFFER, TOPK_LIST_MAX * onceMaxElements_ * TOPK_PROPOSAL_SIZE);
    pipe_.InitBuffer(copyInQueue_, TOPK_DOUBLE_BUFFER, TOPK_LIST_MAX * onceMaxElements_ * TOPK_PROPOSAL_SIZE);
    Phase2IntraCoreMerge();
    // Phase 2 完全结束后全核同步
    SyncAll();
    // Phase 3内部每轮归并后全核同步
    Phase3InterCoreMerge();
    // Phase 4 UB 分配    
    pipe_.Reset();
    onceMaxElements_ = onceMaxElementsOutput_;
    pipe_.InitBuffer(sortedQueue_, TOPK_DOUBLE_BUFFER, TOPK_LIST_MAX * onceMaxElements_ * TOPK_PROPOSAL_SIZE);
    pipe_.InitBuffer(copyInQueue_, TOPK_DOUBLE_BUFFER, TOPK_LIST_MAX * onceMaxElements_ * TOPK_PROPOSAL_SIZE);
    pipe_.InitBuffer(castValueQueue_, TOPK_DOUBLE_BUFFER, TOPK_LIST_MAX * onceMaxElements_ * sizeof(float));
    pipe_.InitBuffer(castIndexQueue_, TOPK_DOUBLE_BUFFER, TOPK_LIST_MAX * onceMaxElements_ * sizeof(uint32_t));
    pipe_.InitBuffer(outValueQueue_, TOPK_DOUBLE_BUFFER, TOPK_LIST_MAX * onceMaxElements_ * sizeof(DTYPE_X));
    Phase4FinalMergeAndOutput();
}
```

---
