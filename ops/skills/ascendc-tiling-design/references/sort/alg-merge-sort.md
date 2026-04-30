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

## 1. 方案设计模板

### 1.1 四阶段架构

当输入数据量超过单核 UB 容量时，采用四阶段架构：

| Phase | 职责 | 核数参与 | SyncAll 次数 | 数据流 |
|-------|------|---------|-------------|--------|
| **Phase 1** | 各核并行 tile 排序 | 全核 | 0 次 | GM → UB → Sort → workspace |
| **Phase 2** | 各核独立归并自己的 tiles | 全核 | 1 次（结束时） | workspace → UB → MrgSort → workspace |
| **Phase 3** | 跨核归并（逐步减少核数） | 递减 | 每轮归并 1 次 | workspace → UB → MrgSort → workspace |
| **Phase 4** | Core 0 最终归并 + Extract 输出 | 1 核 | 1 次（结束） | workspace → UB → Extract → GM |

**关键优势**：
- Phase 2 无 SyncAll，各核独立运行
- 总 SyncAll 从原方案的 7+ 次降到 4 次

### 1.2 方案详设

#### 1.2.1 通用变量定义

| 变量符号 | 含义 | 来源 |
|---------|------|------|
| N | 总元素数 | 输入参数 |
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

#### 1.2.2 Phase 1-4 计算逻辑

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
    DataCopyPad(GM → UB)
    Cast(bf16 → float)
    Concat(value + index → proposal)
    Sort(proposal)
    DataCopyPad(UB → workspace[globalOffset])
```

**Phase 2：各核独立归并**

```
输入：每核 S_c 个有序 tile（workspace 核内区域）
归并轮次：ceil(log_M(S_c)) 轮 M-way 归并
输出：C 个有序数列（分散在各核 workspace 区域）

计算逻辑（每核独立）：
  listNum = S_c
  currentElements = T
  while listNum > M:
    // M-way 归并
    totalGroups = ceil(listNum / M)
    for each group:
      while allRemainElements > 0:
        CopyIn → MrgSort → CopyOut
        UpdateSortInfo()
    // 轮次结束更新参数
    remainListNum = listNum - (totalGroups - 1) × M
    listNum = totalGroups
    currentElements = currentElements × M
    currentTailElements = currentElements × (remainListNum - 1) + currentTailElements
```

**Phase 3：跨核归并**

```
输入：C 个有序数列（workspace 各核区域）
归并轮次：ceil(log_M(C)) 轮

计算逻辑：
  listNum = C
  while listNum > 4:
    groups = ceil(listNum / M)
    for each group:
      // 输入偏移：coreIdx × E_c × 2
      offsets[i] = (groupIdx × M + i) × E_c × 2
      CopyIn → MrgSort → CopyOut
    SyncAll()
    listNum = groups
    currentElements = currentElements × M
```

**Phase 4：最终归并 + 输出**

```
输入：≤ 4 个有序数列
输出：N 个元素 → GM（仅 Core 0）

计算逻辑：
  while allRemainElements > 0:
    CopyIn → MrgSort → Extract → CopyOut(GM)
```

**阶段切换流程（pipe_.Reset()）**：

```
Phase 1 结束：
  pipe_.Reset()  // 释放 Phase 1 UB（各核独立执行）
  pipe_.InitBuffer(......)  // 重新分配 Phase 2、3 UB (64B/elem)

Phase 2 结束：
  SyncAll()      // 等待所有核完成 Phase 2

Phase 3 结束：
  pipe_.Reset()
  pipe_.InitBuffer(......)  // 重新分配 Phase 4 UB (104B/elem)
```

#### 1.2.3 Workspace 内存排布

workspace 物理空间分为前后两半，每个 workspace 都包含所有核的完整数据：

```
物理 workspace 空间布局：
┌─────────────────── wsHalfFloats ───────────────────┐┌───── wsHalfFloats ─────┐
│ workspaceGm_[0]                                     ││ workspaceGm_[1]        │
│ 基址：workSpace                                     ││ 基址：workSpace +      │
│ 大小：wsHalfFloats                                  ││       wsHalfFloats     │
│ 核数据：core0, core1, ..., coreN-1                  ││ 核数据：core0, core1, ││
│       （一轮归并的数据）                             ││ ..., coreN-1（下一轮）││
└─────────────────────────────────────────────────────┘└────────────────────────┘
```

**计算公式**：

```cpp
wsPerCoreBytes = (E_c × PROPOSAL_SIZE × 2 + ALIGN_32 - 1) / ALIGN_32 × ALIGN_32
wsTotalFloats = C × wsPerCoreBytes / sizeof(float)
wsHalfFloats = wsTotalFloats / 2  // 双缓冲各占一半

workspaceGm_[0].SetGlobalBuffer(workSpace, wsHalfFloats);
workspaceGm_[1].SetGlobalBuffer(workSpace + wsHalfFloats, wsHalfFloats);
```

**核数据分布**：核 i 在每个 workspace 内的偏移：`GetCoreWsOffset(i)` = `i × E_c × 2`

**Phase 3 地址计算**：

```cpp
int coreIdx = groupIdx × M + i;
offsets[i] = GetCoreWsOffset(coreIdx);  // 核 coreIdx 在当前 workspace 内的偏移
```

---

### 1.3 tiling方案详设

#### 1.3.1 TilingData 设计

```cpp
BEGIN_TILING_DATA_DEF(SortTilingData910b)
    // 核间分配
    TILING_DATA_FIELD_DEF(int64_t, coreNum);              // 实际使用核数
    TILING_DATA_FIELD_DEF(int64_t, frontCoreTiles);       // 前 coreNum-1 核的 tile 数
    TILING_DATA_FIELD_DEF(int64_t, lastCoreTiles);        // 尾核 tile 数
    TILING_DATA_FIELD_DEF(int64_t, totalTiles);           // 总 tile 数
    TILING_DATA_FIELD_DEF(int64_t, elementsPerCore);      // 前 coreNum-1 核处理的元素数

    // Tile 参数
    TILING_DATA_FIELD_DEF(int64_t, tileSize);             // tileSize（常量 4096）
    TILING_DATA_FIELD_DEF(int64_t, lastTileSize);         // 最后一个 tile 的元素数

    // 输入参数
    TILING_DATA_FIELD_DEF(int64_t, totalElements);        // 总元素数 N

    // UB 容量
    TILING_DATA_FIELD_DEF(int64_t, onceMaxElementsMerge); // Phase 2/3 单次归并元素数
    TILING_DATA_FIELD_DEF(int64_t, onceMaxElementsOutput);// Phase 4 单次输出元素数
END_TILING_DATA_DEF;
```

#### 1.3.2 UB 内存排布与容量计算

**常量定义**：
```cpp
static constexpr uint32_t PHASE1_BYTES_PER_ELEM = 34;   // Phase 1 UB
static constexpr uint32_t MERGE_BYTES_PER_ELEM = 64;    // Phase 2/3 UB
static constexpr uint32_t OUTPUT_BYTES_PER_ELEM = 104;  // Phase 4 UB
```

**Phase 1 UB 分配**（34B/元素）：

| Buffer | 大小 | 用途 |
|--------|------|------|
| inputQueue | T × 2B | bf16 输入 |
| inputValueTempBuf | T × 4B | bf16→float 转换 |
| sortedValueIndexUb | T × 4B | 索引 |
| concatTempBuf | T × 8B | Concat tmp |
| sortTempBuf | T × 8B | Sort tmp |
| sortedValueUb | T × 8B | Sort 输出 |

UB 占用验证：T × 34B ≤ U（192KB），当 T = 4096 时：136KB < 192KB ✓

**Phase 2/3 UB 分配**（64B/元素）：

| Buffer | 大小 | 用途 |
|--------|------|------|
| sortedQueue | 4 × onceMaxElems × 8B | 归并输出 |
| copyInQueue | 4 × onceMaxElems × 8B | 归并输入 |

onceMaxElems 计算：
```
onceMaxElems = U / 64  // 192KB / 64B = 3040
onceMaxElems = floor(onceMaxElems / 32) × 32  // 对齐到 32
```

**关键易错点：kernel Init 必须对 tilingData 传入值对齐**

tiling 侧计算的 onceMaxElements 可能因边界情况未严格对齐，kernel Init 必再次对齐：

```cpp
// ❌ 错误：直接使用 tilingData 传入值（可能未对齐）
onceMaxElementsMerge_ = tilingData->onceMaxElementsMerge;
onceMaxElementsOutput_ = tilingData->onceMaxElementsOutput;

// ✅ 正确：kernel Init 对齐到 TOPK_SORT_NUM (32)
onceMaxElementsMerge_ = tilingData->onceMaxElementsMerge / TOPK_SORT_NUM * TOPK_SORT_NUM;
onceMaxElementsOutput_ = tilingData->onceMaxElementsOutput / TOPK_SORT_NUM * TOPK_SORT_NUM;
```

**原因**：Sort/MrgSort API 内部要求输入长度必须是 TOPK_SORT_NUM (32) 的倍数，未对齐会导致 API 内部处理错误。

**Phase 4 UB 分配**（104B/元素）：

| Buffer | 大小 | 用途 |
|--------|------|------|
| sortedQueue | 4 × onceMaxElems × 8B | 归并输出 |
| copyInQueue | 4 × onceMaxElems × 8B | 归并输入 |
| castValueQueue | 4 × onceMaxElems × 4B | value 提取 |
| castIndexQueue | 4 × onceMaxElems × 4B | index 提取 |
| outValueQueue | 4 × onceMaxElems × 2B | bf16 输出 |

#### 1.3.3 Workspace 大小计算

**用户 Workspace 计算**：
```cpp
// 常量定义
static constexpr uint32_t PROPOSAL_BYTES = 8;   // 1 个 proposal = 8 字节
static constexpr uint32_t ALIGN_32 = 32;        // 对齐粒度

// 每核预留的 proposal 格式空间（每个核 2 份空间）
size_t wsPerCore = (static_cast<size_t>(elementsPerCore) * PROPOSAL_BYTES * 2 + ALIGN_32 - 1)
                   / ALIGN_32 * ALIGN_32;

size_t usrWorkspaceSize = static_cast<size_t>(usedCore) * wsPerCore;
```

**关键说明**：
- `PROPOSAL_BYTES` 是 **proposal 格式（每个元素 8 字节）**
- `PROPOSAL_BYTES * 2` 是 **双缓冲**
- `usrWorkspaceSize = usedCore * wsPerCore`，**两份 workspace 空间在 tiling 侧统一申请**
- Kernel Init 把整个空间分成两半作为双缓冲

**系统 Workspace 计算**：
```cpp
auto ascendcPlatform = platform_ascendc::PlatformAscendC(context->GetPlatformInfo());
size_t sysWorkspaceSize = ascendcPlatform.GetLibApiWorkSpaceSize();
```

**关键点**：
- 用户 workspace 需按**核数分配**（`usedCore * wsPerCore`），而非按总元素数分配
- 这是防止末核数据越界的关键设计

#### 1.3.4 TilingData 计算

**tileSize 常量**：

实际代码中 tileSize 是**固定常量**而非计算结果：
```cpp
static constexpr uint32_t TILE_SIZE = 4096;
```

**原因**：
- 4096 是实测最优值
- Phase 1 UB 消耗 136KB（4096 × 34B），空余 56KB
- 数值满足 32 整除，对齐要求天然满足

| tileSize | Phase 1 UB | 空余 UB | 评价 |
|----------|-----------|--------|------|
| **4096** | 136 KB | 56 KB | **常量最优值** |
| 4800 | 160 KB | 32 KB | 实测性能不如 4096 |
| 5120 | 170 KB | 21 KB | UB 更紧张，性能下降 |

**Tile 切分计算**：
```cpp
uint32_t CeilDiv(uint32_t a, uint32_t b) {
    return (a + b - 1) / b;
}

totalTiles = CeilDiv(totalElements, TILE_SIZE);
frontCoreTiles = CeilDiv(totalTiles, coreNum);
usedCore = CeilDiv(totalTiles, frontCoreTiles);
lastCoreTiles = totalTiles - (usedCore - 1) * frontCoreTiles;
lastTileSize = totalElements - TILE_SIZE * (totalTiles - 1);
elementsPerCore = frontCoreTiles * TILE_SIZE;
```

---

## 2. 关键设计要点

### 2.1 SyncAll 最小化策略

**原理**：Phase 2 各核独立归并自己的 tiles，多轮归并之间无需核间同步；Phase 3 仅在每轮归并结束时同步。

| 方案 | Phase 2 SyncAll | 总 SyncAll | 收益 |
|------|----------------|-----------|------|
| 原三阶段 | 7 次（每轮跨核） | 10 次 | - |
| 四阶段 | 0 次（核内独立） | 4 次 | **减少 60%** |

### 2.2 Phase 2/3 UB 分离设计

**原理**：Phase 2、3 归并不需要 Extract 相关 buffer，通过 `pipe_.Reset()` 分阶段分配 UB，使 Phase 2、3 可用更大批次。

| 阶段 | 原方案 | 分离后 | 收益 |
|------|--------|--------|------|
| Phase 2 | 104B/元素（5 buffer） | **64B/元素**（2 buffer） | onceMaxElems +50% |
| Phase 4 | 104B/元素 | 104B/元素 | 不变 |

### 2.3 Phase 2 尾块长度更新（极易出错）

**核心公式**（每轮归并结束后更新尾块长度）：

```
currentTailElements_ = currentElements_ * (remainListNum - 1) + currentTailElements_;  // 先用旧的 currentElements_
listNum_ = currentGroupNum;
currentElements_ = currentElements_ * TOPK_LIST_MAX;  // 后更新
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

**常见错误**：
```cpp
// ❌ 错误：通过输出长度计算尾块长度
lastBlockActualLen_ = (wsOutOffset_ - wsOutOffsetStart) / 2;

// ❌ 错误：参数更新顺序错误——先更新 currentElements_ 再计算尾块长度
// 导致 currentTailElements_ 相差 TOPK_LIST_MAX 倍！
listNum_ = currentGroupNum;
currentElements_ = currentElements_ * TOPK_LIST_MAX;  // 先更新了
currentTailElements_ = currentElements_ * (remainListNum - 1) + currentTailElements_;  // 用了新的 currentElements_！

// ✅ 正确：先用旧的 currentElements_ 计算尾块长度，再更新 currentElements_
currentTailElements_ = currentElements_ * (remainListNum - 1) + currentTailElements_;  // 先用旧的
listNum_ = currentGroupNum;
currentElements_ = currentElements_ * TOPK_LIST_MAX;  // 后更新

// ✅ 正确：使用公式直接计算，并保持正确顺序
currentTailElements_ = currentElements_ * (remainListNum - 1) + currentTailElements_;
```

**关键检查点**：

| 检查项 | 说明 |
|--------|------|
| 尾块更新公式 | 是否使用 `currentElements_ × (remainListNum-1) + currentTailElements_` |
| 尾块有效长度 | 是否单独计算 `effectiveTailLength`（而非复用 `effectiveLength`） |
| 尾块地址计算 | 是否使用地址间隔 `currentElements_` 而非有效长度 |
| remainListNum 计算 | `remainListNum = listNum_ - (totalGroups-1) × TOPK_LIST_MAX` |

### 2.4 workspace 双缓冲设计要点

**关键设计点**：
1. workspace 按**核数分配**，而非按总元素数 N 分配，防止末核数据越界
2. **workspaceGm_[0] 和 workspaceGm_[1] 各占一半物理空间**，大小都是 wsHalfFloats
3. **每个 workspace 都包含所有核的完整数据**（core0 到 coreN-1）
4. 核数据在**每个 workspace 内独立分布**，从偏移 0 开始，偏移 = 核ID × E_c × 2
5. 核 C-1 的偏移 `(C-1) × E_c × 2` < `wsHalfFloats`，在任何 workspace 中都不越界
6. 归并轮数决定使用 workspace[0] 还是 workspace[1]，奇偶交替

**workspace 大小计算（关键易错点）**：

```cpp
// ❌ 错误：直接用元素数 × 2 计算 float 数
int64_t wsPerCoreFloats = elementsPerCore_ * 2;
int64_t wsTotalFloats = coreNum_ * wsPerCoreFloats;

// ✅ 正确：先按字节计算并对齐，再转换
int64_t wsPerCoreBytes = (elementsPerCore_ * TOPK_PROPOSAL_SIZE * 2 + TOPK_BLOCK_UB - 1)
                          / TOPK_BLOCK_UB * TOPK_BLOCK_UB;  // 字节对齐
int64_t wsTotalFloats = coreNum_ * wsPerCoreBytes / sizeof(float);  // 转 float 数
int64_t wsHalfFloats = wsTotalFloats / 2;  // 双缓冲各占一半

workspaceGm_[0].SetGlobalBuffer((__gm__ float*)(workSpace), wsHalfFloats);
workspaceGm_[1].SetGlobalBuffer((__gm__ float*)(workSpace) + wsHalfFloats, wsHalfFloats);
```

**教训**：workspace 计算必须先按字节对齐，再转换为 float 数。直接用元素数计算会导致地址错误。

**GetCoreWsOffset 计算（关键易错点）**：

```cpp
// ❌ 错误：用 GetSortLen 包装
int64_t GetCoreWsOffset(int coreId) {
    return GetSortLen<float>(coreId * elementsPerCore_);
}

// ✅ 正确：直接乘法计算
int64_t GetCoreWsOffset(int coreId) {
    return coreId * elementsPerCore_ * 2;  // 核偏移 = 核ID × E_c × 2
}
```

### 2.5 tileSize 经验最优值

**实测结论**：tileSize = 4096 是性能最优的经验值。

| tileSize | UB 剩余空间 | 实测性能 | 评价 |
|----------|-----------|---------|------|
| **4096** | **56 KB** | **最优** | 经验推荐值 |
| 4800 | 32 KB | 不如 4096 | 实测验证 |
| 5120 | 21.3 KB | ↓ 4.2% | UB 紧张，性能下降 |

**实测验证（失败案例）**：
- tileSize 从 4096 提升到 5120
- tile 数减少 20%（正向）
- 但实测性能反而下降 4.2%
- 观察：UB 剩余空间从 56 KB 降到 21.3 KB

**结论**：4096 是实测最优值，不建议追求更大的 tileSize。

---

## 3. 常见易错点及定位手段

**AIC ERROR 分类与定位策略**：

| 错误类型 | 定位手段 | 典型场景 |
|---------|---------|---------|
| **VEC 指令参数错误** | 对比 API 约束、检查 API 入参是否合法 | API 选择错误、入参未对齐、事件同步缺失 |
| **地址越界错误** | 走读代码，梳理每一轮循环的地址是否满足方案预期 | workspace 溢出、偏移计算错误、数据错位 |
| **逻辑错误** | 检查循环流程完整性、状态更新是否正确 | 死循环、队列类型错误 |

---

### 3.1 VEC 指令参数错误

#### 3.1.1 UB 地址对齐（32B）—— API 入参约束

**约束**：所有向量 API 要求操作的 LocalTensor 起始地址 32B 对齐。

| dtype | sizeof(T) | offset 需为几的倍数 |
|-------|-----------|-------------------|
| fp16/bf16 | 2B | 16 |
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

> ✅ 正确示例见 [5.4.13 workspace 双缓冲交换机制](#5413-workspace-双缓冲交换机制)

#### 3.2.3 GetCoreWsOffset 计算错误

**约束**：核偏移计算必须用直接乘法，不能用 GetSortLen 包装。

**定位手段**：检查 GetCoreWsOffset 实现是否正确。

```cpp
// ❌ 错误：用 GetSortLen 包装
int64_t GetCoreWsOffset(int coreId) {
    return GetSortLen<float>(coreId * elementsPerCore_);
}
```

> ✅ 正确示例见 [5.4.13 workspace 双缓冲交换机制](#5413-workspace-双缓冲交换机制)

#### 3.2.4 Phase 2 尾块长度更新顺序错误

**约束**：公式必须先用旧的 currentElements_ 计算，再更新 currentElements_。

**定位手段**：走读代码，检查参数更新顺序是否符合方案预期。

```cpp
// ❌ 错误：先更新 currentElements_ 再计算尾块长度（相差 TOPK_LIST_MAX 倍）
listNum_ = currentGroupNum;
currentElements_ = currentElements_ * TOPK_LIST_MAX;  // 先更新了
currentTailElements_ = currentElements_ * (remainListNum - 1) + currentTailElements_;  // 用了新的！
```

> ✅ 正确示例见 [5.4.10 Phase 2 截断分支流程控制](#5410-phase-2截断分支流程控制关键易错点)

#### 3.2.5 Phase 3 单核处理缺失

**约束**：Phase 3 即使单核也要执行，用于 workspace 数据搬移。

**定位手段**：检查 Phase 3 是否有 `if (coreNum <= 1) return;` 跳过逻辑。

```cpp
// ❌ 错误：添加单核跳过检查导致数据错位
__aicore__ inline void Phase3InterCoreMerge()
{
    if (coreNum_ <= 1) {
        return;  // 跳过 Phase 3 → Phase 4 读错 workspace
    }
    ...
}
```

> ✅ 正确示例见 [5.4.14 Phase 3 Round 0 与后续轮次](#5414-phase-3round-0-与后续轮次)

#### 3.2.6 Phase 2 截断分支 workspace 交换错误

**约束**：截断分支内部执行 workspace 交换后，必须用 continue 跳过循环末尾交换。

**定位手段**：走读代码，检查截断分支是否有 continue 跳过末尾交换。

```cpp
// ❌ 错误：所有分支都执行末尾交换 → 截断分支执行两次交换
while (listNum_ > TOPK_LIST_MAX) {
    if (nextElements >= kVal_) {
        Phase2TruncatedMergeRound(myWsOffset);
        // ... 更新参数，但没有 workspace 交换
    } else {
        Phase2NormalMergeRound(myWsOffset);
        // ... 更新参数
    }
    // 所有分支都执行 → 截断分支执行两次交换！
    workSpaceFlag_ = (workSpaceFlag_ + 1) % 2;
    workspaceInput_ = workspaceGm_[workSpaceFlag_];
    workspaceOutput_ = workspaceGm_[1 - workSpaceFlag_];
}
```

> ✅ 正确示例见 [5.4.10 Phase 2 截断分支流程控制](#5410-phase-2截断分支流程控制关键易错点)

---

### 3.3 逻辑错误

#### 3.3.1 归并循环必须调用 UpdateSortInfo() —— 死循环

**约束**：每个归并循环都必须调用 UpdateSortInfo()。

**定位手段**：检查归并循环是否缺少 UpdateSortInfo() 调用。

```cpp
// ❌ 错误：缺少 UpdateSortInfo() → allRemainElements_ 不更新 → 死循环
for (; allRemainElements_ > stopThreshold;) {
    CopyInMultiCore();
    UpdateMrgParam();
    DealingMergeSort();
    // 缺少 UpdateSortInfo() → 死循环
    ExtractAndCopyOut();
}
```

> ✅ 正确示例见 [5.4.7 UpdateSortInfo 状态更新](#547-updatesortinfo状态更新紧凑索引)

#### 3.3.2 队列类型选择错误

**约束**：归并输入队列必须是 `VECIN` 类型。

**定位手段**：检查 copyInQueue_ 定义是否为 VECIN。

```cpp
// ❌ 错误：copyInQueue_ 定义为 VECOUT
TQue<QuePosition::VECOUT, TOPK_DOUBLE_BUFFER> copyInQueue_;
```

> ✅ 正确示例见 [5.4.3 队列类型选择](#543-队列类型选择关键易错点)

#### 3.3.3 归并循环终止条件

**约束**：终止条件是 `allRemainElements_ > stopThreshold`，其中 `stopThreshold = allRemainElements_ - kVal_`。

**定位手段**：检查归并循环终止条件是否正确。

> ✅ 正确示例见 [5.4.14 Phase 3 Round 0 与后续轮次](#5414-phase-3round-0-与后续轮次)

---

## 4. 关键检查清单

### 4.1 方案适用性检查

- [ ] 数据规模是否 > 1M 元素？
- [ ] 是否 ascend910b 平台？（MrgSort4 禁用）

### 4.2 方案设计阶段

- [ ] tileSize 是否设为 4096？
- [ ] workspace 是否按核数分配？

### 4.3 动态参数检查（禁止写死）

- [ ] **Phase 2 循环条件**是否为 `while (listNum_ > TOPK_LIST_MAX)`？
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

### 5.1 常量定义

```cpp
static constexpr uint32_t TOPK_LIST_MAX = 4;        // 每次归并最多 4 路
static constexpr uint32_t TOPK_BLOCK_UB = 32;       // UB 对齐粒度 (32 字节)
static constexpr uint32_t TOPK_PROPOSAL_SIZE = 8;   // 1 个 proposal = 8 字节
static constexpr uint32_t TOPK_DOUBLE_BUFFER = 1;   // TQue/TBuf 缓冲区个数

// API repeatTimes 计算常量
static constexpr uint32_t TOPK_CONCAT_NUM = 16;
static constexpr uint32_t TOPK_SORT_NUM = 32;
static constexpr uint32_t TOPK_EXTRACT_NUM = 32;

// 对齐辅助函数
__aicore__ inline int64_t TopkAlign(int64_t elementNum, int64_t bytes)
{
    if (bytes == 0) return 0;
    return (elementNum * bytes + TOPK_BLOCK_UB - 1) / TOPK_BLOCK_UB * TOPK_BLOCK_UB / bytes;
}
```

### 5.2 Kernel 类框架

```cpp
class TopKV2Kernel {
public:
    __aicore__ inline void Init(GM_ADDR inputValue, GM_ADDR k, GM_ADDR value,
                                GM_ADDR indices, GM_ADDR workSpace, GM_ADDR tiling);
    __aicore__ inline void Process();

private:
    // Phase 1: tile sort
    __aicore__ inline void SortInSingleCore(uint32_t tileNum, int64_t offsetPerCore);
    __aicore__ inline void CopyInData(uint32_t tileNum, int64_t offsetPerCore);
    __aicore__ inline void InitIndexLocal(uint32_t tileNum, LocalTensor<uint32_t> indexLocal, int64_t offset);
    __aicore__ inline void DoSortBf16(uint32_t tileNum, LocalTensor<bfloat16_t> inputLocal,
                                       LocalTensor<float> sortedValueLocal, LocalTensor<uint32_t> indexLocal);
    __aicore__ inline void CopyOutWorkSpace(uint32_t tileNum, int64_t offsetPerCore, LocalTensor<float> sortedValueLocal);

    // Phase 2: intra-core merge
    __aicore__ inline void Phase2IntraCoreMerge();
    __aicore__ inline void Phase2NormalMergeRound(int64_t baseOffset);
    __aicore__ inline void Phase2TruncatedMergeRound(int64_t baseOffset);
    __aicore__ inline void Phase2FinalMergeWithTruncation(int64_t baseOffset);
    __aicore__ inline void Phase2CopyIn(int64_t baseOffset);
    __aicore__ inline void Phase2CopyOut(int64_t baseOffset);
    __aicore__ inline void Phase2InitGroup(uint32_t groupIdx, int64_t baseOffset);
    __aicore__ inline void Phase2InitFinal(int64_t baseOffset);

    // Phase 3: inter-core merge
    __aicore__ inline void Phase3InterCoreMerge();
    __aicore__ inline void Phase3Round0Init(uint32_t groupIdx, int64_t listLen);

    // Phase 4: final merge + output
    __aicore__ inline void Phase4FinalMergeAndOutput();
    __aicore__ inline void FinalSortInit();
    __aicore__ inline void ExtractAndCopyOut();

    // Merge common functions
    __aicore__ inline void CopyInMultiCore();
    __aicore__ inline void UpdateMrgParam();
    __aicore__ inline void DealingMergeSort();
    __aicore__ inline void UpdateSortInfo();
    __aicore__ inline void CopyOutMultiCore();
    __aicore__ inline void ClearCache();
    __aicore__ inline int64_t GetCoreWsOffset(int coreId);

    // UB Buffers
    TPipe pipe_;
    TQue<QuePosition::VECIN, TOPK_DOUBLE_BUFFER> inputQueue_;          // Phase 1 输入
    TBuf<QuePosition::VECCALC> sortedValueUb_, sortedValueIndexUb_;    // Phase 1 排序
    TBuf<QuePosition::VECCALC> concatTempBuf_, sortTempBuf_, inputValueTempBuf_;  // Phase 1
    TQue<QuePosition::VECIN, TOPK_DOUBLE_BUFFER> copyInQueue_;        // Phase 2/3/4 归并输入（关键：必须是 VECIN）
    TQue<QuePosition::VECOUT, TOPK_DOUBLE_BUFFER> sortedQueue_;       // Phase 2/3/4 归并输出
    TQue<QuePosition::VECOUT, TOPK_DOUBLE_BUFFER> castValueQueue_, castIndexQueue_, outValueQueue_;  // Phase 4

    // GM Tensor
    GlobalTensor<bfloat16_t> inputValueGm_, outValueGm_;
    GlobalTensor<int32_t> outIndexGm_;
    GlobalTensor<float> workspaceGm_[2], workspaceInput_, workspaceOutput_;

    // Merge state (cross-round)
    int64_t listNum_ = 0;
    int64_t currentElements_ = 0;
    int64_t currentTailElements_ = 0;
    bool truncationFlag_ = false;
    uint32_t workSpaceFlag_ = 0;

    // Merge state (per-group)
    int64_t remainListNum_ = 0;
    int64_t wsOutOffset_ = 0;
    int64_t gmOutOffset_ = 0;
    int64_t offsets_[4] = {0};
    int64_t listRemainElements_[4] = {0};
    int64_t dealLengths_[4] = {0};
    int64_t allRemainElements_ = 0;
    int64_t curLoopSortedNum_ = 0;
    uint16_t elementCountList_[4] = {0};
    uint16_t validBitTail_ = 0;
    uint32_t listSortedNums_[4] = {0};
};
```

### 5.3 Process() 流程框架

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
    pipe_.Reset();

    // Phase 2 UB 分配
    onceMaxElements_ = onceMaxElementsMerge_;
    pipe_.InitBuffer(sortedQueue_, TOPK_DOUBLE_BUFFER, TOPK_LIST_MAX * onceMaxElements_ * TOPK_PROPOSAL_SIZE);
    pipe_.InitBuffer(copyInQueue_, TOPK_DOUBLE_BUFFER, TOPK_LIST_MAX * onceMaxElements_ * TOPK_PROPOSAL_SIZE);
    Phase2IntraCoreMerge();
    SyncAll();

    // Phase 3（复用 Phase 2 UB）
    Phase3InterCoreMerge();
    pipe_.Reset();

    // Phase 4 UB 分配
    onceMaxElements_ = onceMaxElementsOutput_;
    pipe_.InitBuffer(sortedQueue_, TOPK_DOUBLE_BUFFER, TOPK_LIST_MAX * onceMaxElements_ * TOPK_PROPOSAL_SIZE);
    pipe_.InitBuffer(copyInQueue_, TOPK_DOUBLE_BUFFER, TOPK_LIST_MAX * onceMaxElements_ * TOPK_PROPOSAL_SIZE);
    pipe_.InitBuffer(castValueQueue_, TOPK_DOUBLE_BUFFER, TOPK_LIST_MAX * onceMaxElements_ * sizeof(float));
    pipe_.InitBuffer(castIndexQueue_, TOPK_DOUBLE_BUFFER, TOPK_LIST_MAX * onceMaxElements_ * sizeof(uint32_t));
    pipe_.InitBuffer(outValueQueue_, TOPK_DOUBLE_BUFFER, TOPK_LIST_MAX * onceMaxElements_ * sizeof(bfloat16_t));
    Phase4FinalMergeAndOutput();
}
```

---

### 5.4 关键代码细节

#### 5.4.1 Phase 1：bf16 降序排序的 padding 值

**关键**：降序排序时，padding 值应选 **-inf**，使填充元素排在末尾。

```cpp
// 构造 bf16 -inf (0xFF80)
union { uint16_t u; bfloat16_t b; } negInfU;
negInfU.u = 0xFF80;  // bf16 的 -inf 表示
bfloat16_t defaultValue = negInfU.b;

DataCopyPadExtParams<bfloat16_t> padParams;
padParams.isPad = true;
padParams.rightPadding = TopkAlign(tileNum, sizeof(bfloat16_t)) - tileNum;
padParams.paddingValue = defaultValue;  // -inf 作为填充值
DataCopyPad(inputLocal, inputValueGm_[offset], copyParams, padParams);
```

#### 5.4.2 Phase 1：索引初始化事件同步（关键）

**关键**：索引初始化前必须等待 MTE2→V 事件，确保数据已到达 UB。CopyOut 前需要等待 V→MTE3 事件。

```cpp
// 索引初始化：必须等待 MTE2→V 事件（关键步骤）
__aicore__ inline void InitIndexLocal(
    uint32_t tileNum, LocalTensor<uint32_t> sortedValueIndexLocal, int64_t offsetPerCore)
{
    // 关键：等待数据到达 UB（MTE2→V）
    event_t eventId = static_cast<event_t>(GetTPipePtr()->FetchEventID(HardEvent::MTE2_V));
    SetFlag<HardEvent::MTE2_V>(eventId);
    WaitFlag<HardEvent::MTE2_V>(eventId);
    // 之后可执行 ArithProgression 等 V 操作
    LocalTensor<int32_t> tempIndexLocal = sortedValueIndexLocal.ReinterpretCast<int32_t>();
    ArithProgression<int32_t>(tempIndexLocal, static_cast<int32_t>(offsetPerCore), 1, tileNum);
}

// CopyOut 前等待 V 操作完成（V→MTE3）
__aicore__ inline void CopyOutWorkSpace(
    uint32_t tileNum, int64_t offsetPerCore, LocalTensor<float> sortedValueLocal)
{
    event_t eventIdVToMTE3 = static_cast<event_t>(GetTPipePtr()->FetchEventID(HardEvent::V_MTE3));
    SetFlag<HardEvent::V_MTE3>(eventIdVToMTE3);
    WaitFlag<HardEvent::V_MTE3>(eventIdVToMTE3);

    DataCopyExtParams copyParams;
    copyParams.blockCount = 1;
    copyParams.blockLen = GetSortLen<float>(tileNum) * sizeof(float);  // 关键：使用内置 GetSortLen
    copyParams.srcStride = 0;
    copyParams.dstStride = 0;
    DataCopyPad(workspaceGm_[0][GetSortLen<float>(offsetPerCore)], sortedValueLocal, copyParams);  // 关键：使用内置 GetSortLen
}
```

**错误示例**：

```cpp
// ❌ 错误：索引初始化缺少事件同步
LocalTensor<int32_t> tempIndexLocal = sortedValueIndexLocal.ReinterpretCast<int32_t>();
ArithProgression<int32_t>(tempIndexLocal, static_cast<int32_t>(offsetPerCore), 1, tileNum);
// 可能导致数据竞争，索引初始化时数据可能未到达 UB

// ❌ 错误：使用自定义函数而非内置 GetSortLen/GetSortOffset
__aicore__ inline int64_t GetSortLenFloat(int64_t proposalNum) { return proposalNum * 2; }
DataCopyPad(workspaceGm_[0][GetSortLenFloat(offsetPerCore)], sortedValueLocal, copyParams);
// 应使用 AscendC 内置 API：GetSortLen<float>(offsetPerCore)

// ✅ 正确：使用内置 GetSortLen/GetSortOffset
DataCopyPad(workspaceGm_[0][GetSortLen<float>(offsetPerCore)], sortedValueLocal, copyParams);
offsets_[i] += GetSortOffset<float>(listSortedNums_[j]);  // 状态更新使用内置 API
```

#### 5.4.3 队列类型选择（关键易错点）

**关键**：归并阶段的输入队列 `copyInQueue_` 必须定义为 `VECIN` 类型，而非 `VECOUT`。

<!-- 正确示例（对应 3.3.2 队列类型选择错误）-->
```cpp
// ❌ 错误：copyInQueue_ 定义为 VECOUT（导致运行时问题）
TQue<QuePosition::VECOUT, TOPK_DOUBLE_BUFFER> sortedQueue_, copyInQueue_;

// ✅ 正确：copyInQueue_ 定义为 VECIN（归并输入队列）
TQue<QuePosition::VECIN, TOPK_DOUBLE_BUFFER> copyInQueue_;      // 归并输入（必须是 VECIN）
TQue<QuePosition::VECOUT, TOPK_DOUBLE_BUFFER> sortedQueue_;     // 归并输出
```

**原因**：
- `VECIN` 表示数据从 GM 搬入 UB，用于 CopyIn 操作
- `VECOUT` 表示数据从 UB 搬出 GM，用于 CopyOut 操作
- 归并输入是 CopyIn 操作，队列类型必须为 `VECIN`

#### 5.4.4 CopyIn：dealLengths_ 计算

**关键**：每路实际搬入量 = min(单次最大容量, 该路剩余量)。

```cpp
__aicore__ inline void CopyInMultiCore()
{
    LocalTensor<float> ubInput = copyInQueue_.AllocTensor<float>();
    remainListNum_ = 0;  // 重置实际路数计数

    for (int64_t i = 0, j = 0; i < TOPK_LIST_MAX; i++) {
        // 计算本路本次可搬入的 proposal 数
        dealLengths_[i] = (onceMaxElements_ > listRemainElements_[i])
                          ? listRemainElements_[i] : onceMaxElements_;

        if (dealLengths_[i] > 0) {
            DataCopyExtParams copyParams;
            copyParams.blockCount = 1;
            copyParams.blockLen = GetSortLen<float>(dealLengths_[i]) * sizeof(float);
            copyParams.srcStride = 0;
            copyParams.dstStride = 0;
            // 关键：从 workspace 读取不需要 padding，使用聚合初始化
            DataCopyPadExtParams<float> padParams{false, 0, 0, 0};
            DataCopyPad(ubInput[GetSortLen<float>(onceMaxElements_) * i],
                        workspaceInput_[offsets_[i]], copyParams, padParams);

            // 关键：elementCountList_ 按 j（紧凑索引）填充，而非 i（4路索引）
            elementCountList_[j] = static_cast<uint16_t>(dealLengths_[i]);
            remainListNum_++;  // 累计实际路数
            j++;  // 紧凑索引递增
        }
    }
    copyInQueue_.EnQue(ubInput);
}
```

#### 5.4.5 UpdateMrgParam：validBitTail_ 设置

**关键**：根据 remainListNum_ 设置 validBitTail_，并清零无效路的 elementCountList_。

```cpp
__aicore__ inline void UpdateMrgParam()
{
    // 根据 remainListNum_ 设置 validBitTail_ 和清零无效路
    if (remainListNum_ == 4) {
        validBitTail_ = 0b1111;  // 4 路全有效
    } else if (remainListNum_ == 3) {
        elementCountList_[3] = 0;  // 第 4 路无效，清零
        validBitTail_ = 0b0111;    // 前 3 路有效
    } else if (remainListNum_ == 2) {
        elementCountList_[2] = 0;  // 第 3、4 路无效
        elementCountList_[3] = 0;
        validBitTail_ = 0b0011;    // 前 2 路有效
    } else {
        // remainListNum_ == 1：单路情况
        elementCountList_[1] = 0;
        elementCountList_[2] = 0;
        elementCountList_[3] = 0;
        validBitTail_ = 0b0001;    // 仅第 1 路有效
    }
}
```

#### 5.4.6 DealingMergeSort：单路归并特殊处理

**关键**：remainListNum_ == 1 时，无归并操作，直接用 DataCopy 拷贝。

```cpp
__aicore__ inline void DealingMergeSort()
{
    LocalTensor<float> sortBuffer = sortedQueue_.AllocTensor<float>();
    LocalTensor<float> ubInput = copyInQueue_.DeQue<float>();

    // 构造 tmpUbInputs[j]，按紧凑索引 j 组织有效路
    LocalTensor<float> tmpUbInputs[4];
    for (int64_t i = 0, j = 0; i < TOPK_LIST_MAX; i++) {
        if (dealLengths_[i] > 0) {
            tmpUbInputs[j] = ubInput[GetSortLen<float>(onceMaxElements_) * i];
            j++;
        }
    }

    if (remainListNum_ == 4) {
        MrgSortSrcList<float> sl(tmpUbInputs[0], tmpUbInputs[1],
                                  tmpUbInputs[2], tmpUbInputs[3]);
        MrgSort<float, true>(sortBuffer, sl, elementCountList_,
                              listSortedNums_, validBitTail_, 1);
    } else if (remainListNum_ == 3) {
        MrgSortSrcList<float> sl(tmpUbInputs[0], tmpUbInputs[1],
                                  tmpUbInputs[2], tmpUbInputs[0]);  // 第 4 路填第 0 路
        MrgSort<float, true>(sortBuffer, sl, elementCountList_,
                              listSortedNums_, validBitTail_, 1);
    } else if (remainListNum_ == 2) {
        MrgSortSrcList<float> sl(tmpUbInputs[0], tmpUbInputs[1],
                                  tmpUbInputs[0], tmpUbInputs[0]);  // 第 3、4 路填第 0 路
        MrgSort<float, true>(sortBuffer, sl, elementCountList_,
                              listSortedNums_, validBitTail_, 1);
    } else {
        // 关键：remainListNum_ == 1 时，无需 MrgSort，直接 DataCopy
        DataCopy(sortBuffer, tmpUbInputs[0],
                  static_cast<uint32_t>(TopkAlign(
                      GetSortLen<float>(elementCountList_[0]), sizeof(float))));
        // 关键：手动设置消耗计数
        listSortedNums_[0] = elementCountList_[0];
    }

    sortedQueue_.EnQue(sortBuffer);
    copyInQueue_.FreeTensor(ubInput);
}
```

#### 5.4.7 UpdateSortInfo：状态更新（紧凑索引）

**关键**：sortedNums 按 j（紧凑索引）访问，累加到 offsets_ 和扣减 listRemainElements_。

<!-- 正确示例（对应 3.3.1 归并循环必须调用 UpdateSortInfo —— 死循环）-->
```cpp
__aicore__ inline void UpdateSortInfo()
{
    curLoopSortedNum_ = 0;  // 重置本轮输出计数

    for (int64_t i = 0, j = 0; i < TOPK_LIST_MAX; i++) {
        if (dealLengths_[i] > 0) {
            // 关键：用 j（紧凑索引）访问 sortedNums
            listRemainElements_[i] -= listSortedNums_[j];
            allRemainElements_ -= listSortedNums_[j];
            offsets_[i] += GetSortOffset<float>(listSortedNums_[j]);
            curLoopSortedNum_ += listSortedNums_[j];
            j++;  // 紧凑索引递增
        }
    }
}
```

#### 5.4.8 ClearCache：归并组结束后状态重置

**关键**：每个 group 归并完成后，重置所有状态变量，为下一个 group 准备。

```cpp
__aicore__ inline void ClearCache()
{
    // 重置全局计数状态
    allRemainElements_ = 0;
    wsOutOffset_ = 0;
    gmOutOffset_ = 0;
    remainListNum_ = 0;

    // 重置各路状态数组
    for (int64_t i = 0; i < TOPK_LIST_MAX; i++) {
        offsets_[i] = 0;
        listRemainElements_[i] = 0;
        elementCountList_[i] = 0;
    }
}
```

**调用时机**：
- Phase 2 每个 group 归并完成后（`Phase2NormalMergeRound`、`Phase2TruncatedMergeRound`、`Phase2FinalMergeWithTruncation`）
- Phase 3 每个 group 归并完成后
- Phase 4 最终归并完成后

#### 5.4.9 Phase 2：截断归并的 outputCount 控制

**关键**：截断归并时，输出数量受限，用 outputCount 控制循环退出。

```cpp
__aicore__ inline void Phase2TruncatedMergeRound(int64_t baseOffset)
{
    uint32_t totalGroups = (listNum_ + TOPK_LIST_MAX - 1) / TOPK_LIST_MAX;

    for (uint32_t g = 0; g < totalGroups; g++) {
        Phase2InitGroup(g, baseOffset);

        int64_t outputCount = 0;  // 累计本轮输出数量
        // 关键：退出条件增加 outputCount < kVal_ 限制
        for (; allRemainElements_ > 0 && outputCount < static_cast<int64_t>(kVal_);) {
            CopyInMultiCore();
            UpdateMrgParam();
            DealingMergeSort();
            UpdateSortInfo();
            CopyOutMultiCore();
            outputCount += curLoopSortedNum_;  // 累加输出数量
        }
        ClearCache();
    }
}
```

#### 5.4.10 Phase 2：截断分支流程控制（关键易错点）

**关键**：截断分支内部执行 workspace 双缓冲交换后，必须用 `continue` 跳过循环末尾交换，否则执行两次交换导致 workspaceInput_/workspaceOutput_ 指向错误位置。

<!-- 正确示例（对应 3.2.4 尾块长度更新顺序错误、3.2.6 截断分支 workspace 交换错误）-->

**完整while 循环结构**：

```cpp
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

    // 关键：while 循环的完整结构
    while (listNum_ > TOPK_LIST_MAX) {
        int64_t nextElements = currentElements_ * TOPK_LIST_MAX;
        if (nextElements >= kVal_) {
            // ══════════════════════════════════════════════════════════════
            // 截断分支：内部执行 workspace 双缓冲交换，然后用 continue 跳过末尾交换
            // ══════════════════════════════════════════════════════════════
            Phase2TruncatedMergeRound(myWsOffset);

            uint32_t currentGroupNum = (listNum_ + TOPK_LIST_MAX - 1) / TOPK_LIST_MAX;
            listNum_ = currentGroupNum;
            currentElements_ = currentElements_ * TOPK_LIST_MAX;
            currentTailElements_ = currentElements_;  // 关键：截断后尾块 = 地址间隔
            truncationFlag_ = true;

            // 关键：截断分支内部执行 workspace 双缓冲交换
            workSpaceFlag_ = (workSpaceFlag_ + 1) % 2;
            workspaceInput_ = workspaceGm_[workSpaceFlag_];
            workspaceOutput_ = workspaceGm_[1 - workSpaceFlag_];
            continue;  // 关键：跳过下面的 workspace 双缓冲交换，只交换一次
        }

        // ══════════════════════════════════════════════════════════════
        // 正常分支：末尾执行 workspace 双缓冲交换
        // ══════════════════════════════════════════════════════════════
        Phase2NormalMergeRound(myWsOffset);

        uint32_t currentGroupNum = (listNum_ + TOPK_LIST_MAX - 1) / TOPK_LIST_MAX;
        uint32_t remainListNum = listNum_ - (currentGroupNum - 1) * TOPK_LIST_MAX;
        currentTailElements_ = currentElements_ * (remainListNum - 1) + currentTailElements_;
        listNum_ = currentGroupNum;
        currentElements_ = currentElements_ * TOPK_LIST_MAX;
        truncationFlag_ = false;

        // 关键：正常分支末尾执行 workspace 双缓冲交换
        workSpaceFlag_ = (workSpaceFlag_ + 1) % 2;
        workspaceInput_ = workspaceGm_[workSpaceFlag_];
        workspaceOutput_ = workspaceGm_[1 - workSpaceFlag_];
    }

    Phase2FinalMergeWithTruncation(myWsOffset);
}
```

**常见错误**：

```cpp
// ❌ 错误：所有分支都执行循环末尾的 workspace 双缓冲交换
while (listNum_ > TOPK_LIST_MAX) {
    if (nextElements >= kVal_) {
        Phase2TruncatedMergeRound(myWsOffset);
        // ... 更新参数，但没有 workspace 交换
    } else {
        Phase2NormalMergeRound(myWsOffset);
        // ... 更新参数
    }
    // 所有分支都执行 → 截断分支执行两次交换！
    workSpaceFlag_ = (workSpaceFlag_ + 1) % 2;
    workspaceInput_ = workspaceGm_[workSpaceFlag_];
    workspaceOutput_ = workspaceGm_[1 - workSpaceFlag_];
}
// 结果：截断分支的 workspaceInput_/workspaceOutput_ 指向错误位置，数据读写错位

// ✅ 正确：截断分支内部交换后用 continue 跳过末尾交换（见上面完整示例）
```

**截断判断简化说明**：
- 截断条件只需 `nextElements >= kVal_`，不需要额外检查 `truncationFlag_` 状态
- 一旦进入截断，后续轮次 `nextElements` 永远 >= kVal_（因为 currentElements_ 已经 >= kVal_）

#### 5.4.11 Phase 2：最后一次归并（listNum_ ≤ 4）

**关键**：当 `listNum_ ≤ TOPK_LIST_MAX` 时，进入 Phase2FinalMergeWithTruncation。

```cpp
__aicore__ inline void Phase2FinalMergeWithTruncation(int64_t baseOffset)
{
    // 关键：最后一次归并，listNum_ 已经 ≤ 4
    Phase2InitFinal(baseOffset);

    int64_t outputCount = 0;
    // 关键：输出限制为 K（与截断归并相同）
    for (; allRemainElements_ > 0 && outputCount < static_cast<int64_t>(kVal_);) {
        Phase2CopyIn(baseOffset);
        UpdateMrgParam();
        DealingMergeSort();
        UpdateSortInfo();
        Phase2CopyOut(baseOffset);
        outputCount += curLoopSortedNum_;
    }
    ClearCache();
}

// Phase 2 Final 初始化：直接用 listNum_ 作为路数（无需 groupIdx）
__aicore__ inline void Phase2InitFinal(int64_t baseOffset)
{
    wsOutOffset_ = baseOffset;  // 输出从核 workspace 基址开始
    allRemainElements_ = 0;

    int64_t effectiveLength = truncationFlag_
        ? min(currentElements_, static_cast<int64_t>(kVal_))
        : currentElements_;
    int64_t effectiveTailLength = truncationFlag_
        ? min(currentTailElements_, static_cast<int64_t>(kVal_))
        : currentTailElements_;

    for (int64_t i = 0; i < TOPK_LIST_MAX; i++) {
        uint32_t blockNum = static_cast<uint32_t>(i);  // 直接用 i 作为 blockNum
        if (blockNum < static_cast<uint32_t>(listNum_) - 1) {
            listRemainElements_[i] = effectiveLength;
            offsets_[i] = baseOffset + GetSortOffset<float>(blockNum * currentElements_);
            allRemainElements_ += listRemainElements_[i];
        } else if (blockNum == static_cast<uint32_t>(listNum_) - 1) {
            listRemainElements_[i] = effectiveTailLength;
            offsets_[i] = baseOffset + GetSortOffset<float>(blockNum * currentElements_);
            allRemainElements_ += effectiveTailLength;
        } else {
            listRemainElements_[i] = 0;
        }
    }
}
```

#### 5.4.12 Phase 2 Init：effectiveLength 计算

**关键**：截断标志决定有效长度是否截断到 K。

```cpp
__aicore__ inline void Phase2InitGroup(uint32_t groupIdx, int64_t baseOffset)
{
    // 计算有效长度（关键）
    int64_t effectiveLength = truncationFlag_
        ? min(currentElements_, static_cast<int64_t>(kVal_))  // 截断到 K
        : currentElements_;                                    // 保持原值

    int64_t effectiveTailLength = truncationFlag_
        ? min(currentTailElements_, static_cast<int64_t>(kVal_))
        : currentTailElements_;

    for (int64_t i = 0; i < TOPK_LIST_MAX; i++) {
        uint32_t blockNum = groupIdx * TOPK_LIST_MAX + static_cast<uint32_t>(i);
        if (blockNum < static_cast<uint32_t>(listNum_) - 1) {
            // 非尾块：使用 effectiveLength
            listRemainElements_[i] = effectiveLength;
            offsets_[i] = baseOffset + GetSortOffset<float>(
                static_cast<int64_t>(blockNum) * currentElements_);  // 地址用 currentElements_
        } else if (blockNum == static_cast<uint32_t>(listNum_) - 1) {
            // 尾块：使用 effectiveTailLength
            listRemainElements_[i] = effectiveTailLength;
            offsets_[i] = baseOffset + GetSortOffset<float>(
                static_cast<int64_t>(blockNum) * currentElements_);
        } else {
            listRemainElements_[i] = 0;  // 无效路
        }
    }
}
```

#### 5.4.13 workspace 双缓冲交换机制

**关键**：每轮归并结束后，交换 workspace 输入/输出位置。

<!-- 正确示例（对应 3.2.2 workspace 溢出、3.2.3 GetCoreWsOffset 计算错误）-->
```cpp
// Phase 2 轮次结束时的交换
workSpaceFlag_ = (workSpaceFlag_ + 1) % 2;  // 0→1 或 1→0
workspaceInput_ = workspaceGm_[workSpaceFlag_];    // 新一轮的输入
workspaceOutput_ = workspaceGm_[1 - workSpaceFlag_]; // 新一轮的输出

// Phase 3 Round 0 特殊：继承 Phase 2 输出位置作为输入
workspaceInput_ = workspaceGm_[1 - workSpaceFlag_];  // Phase 2 写入的位置
workspaceOutput_ = workspaceGm_[workSpaceFlag_];
```

**GetCoreWsOffset 正确实现**：
```cpp
// ✅ 正确：直接乘法计算（不能用 GetSortLen 包装）
int64_t GetCoreWsOffset(int coreId) {
    return coreId * elementsPerCore_ * 2;  // 核偏移 = 核ID × E_c × 2
}
```

#### 5.4.14 Phase 3：Round 0 与后续轮次

**关键**：Phase 3 分 Round 0 和后续轮次两部分，Round 0 继承 Phase 2 输出，后续轮次动态处理。

<!-- 正确示例（对应 3.2.5 Phase 3 单核处理缺失、3.3.3 归并循环终止条件）-->

```cpp
__aicore__ inline void Phase3InterCoreMerge()
{
    // ══════════════════════════════════════════════════════════════
    // Round 0：coreNum → ceil(coreNum / TOPK_LIST_MAX) groups
    // ══════════════════════════════════════════════════════════════
    {
        int64_t listLen = static_cast<int64_t>(kVal_);
        uint32_t totalGroups = (coreNum_ + TOPK_LIST_MAX - 1) / TOPK_LIST_MAX;

        // 关键：继承 Phase 2 输出位置作为输入（Phase 2 写入 1-workSpaceFlag_）
        workspaceInput_ = workspaceGm_[1 - workSpaceFlag_];
        workspaceOutput_ = workspaceGm_[workSpaceFlag_];

        if (blockIdx_ < totalGroups) {
            Phase3Round0Init(blockIdx_, listLen);
            int64_t stopThreshold = allRemainElements_ - static_cast<int64_t>(kVal_);

            for (; allRemainElements_ > stopThreshold;) {
                CopyInMultiCore();
                UpdateMrgParam();
                DealingMergeSort();
                UpdateSortInfo();
                CopyOutMultiCore();
            }
            ClearCache();
        }
        SyncAll();
    }

    // ══════════════════════════════════════════════════════════════
    // Round 1 及后续轮次（动态计算）
    // ══════════════════════════════════════════════════════════════
    {
        // 关键：继承 Round 0 输出参数
        uint32_t round0OutputLists = (coreNum_ + TOPK_LIST_MAX - 1) / TOPK_LIST_MAX;
        listNum_ = round0OutputLists;
        // 关键：Round 1 开始，每路长度 = K × 4（Round 0 输出的地址间隔）
        currentElements_ = static_cast<int64_t>(kVal_) * TOPK_LIST_MAX;
        currentTailElements_ = currentElements_;  // 截断后尾块也等于地址间隔

        workspaceInput_ = workspaceGm_[workSpaceFlag_];
        workspaceOutput_ = workspaceGm_[1 - workSpaceFlag_];

        while (listNum_ > TOPK_LIST_MAX) {
            uint32_t roundOutputLists = (listNum_ + TOPK_LIST_MAX - 1) / TOPK_LIST_MAX;

            if (blockIdx_ < roundOutputLists) {
                // 关键：后续轮次的 inline 初始化
                wsOutOffset_ = GetSortLen<float>(
                    static_cast<int64_t>(blockIdx_) * TOPK_LIST_MAX * currentElements_);
                allRemainElements_ = 0;

                for (int64_t i = 0; i < TOPK_LIST_MAX; i++) {
                    uint32_t blockNum = blockIdx_ * TOPK_LIST_MAX + static_cast<uint32_t>(i);
                    if (blockNum < static_cast<uint32_t>(listNum_)) {
                        // 关键：每路长度固定为 K（已截断）
                        listRemainElements_[i] = static_cast<int64_t>(kVal_);
                        offsets_[i] = GetSortOffset<float>(
                            static_cast<int64_t>(blockNum) * currentElements_);
                        allRemainElements_ += static_cast<int64_t>(kVal_);
                    } else {
                        listRemainElements_[i] = 0;
                    }
                }

                int64_t stopThreshold = allRemainElements_ - static_cast<int64_t>(kVal_);
                for (; allRemainElements_ > stopThreshold;) {
                    CopyInMultiCore();
                    UpdateMrgParam();
                    DealingMergeSort();
                    UpdateSortInfo();
                    CopyOutMultiCore();
                }
                ClearCache();
            }
            SyncAll();

            // 关键：更新下一轮参数
            workSpaceFlag_ = (workSpaceFlag_ + 1) % 2;
            workspaceInput_ = workspaceGm_[workSpaceFlag_];
            workspaceOutput_ = workspaceGm_[1 - workSpaceFlag_];

            listNum_ = roundOutputLists;
            currentElements_ = currentElements_ * TOPK_LIST_MAX;
            currentTailElements_ = currentElements_;
        }
    }
}

// Phase 3 Round 0 初始化：从核 workspace 读取
__aicore__ inline void Phase3Round0Init(uint32_t groupIdx, int64_t listLen)
{
    wsOutOffset_ = GetSortLen<float>(static_cast<int64_t>(groupIdx) * TOPK_LIST_MAX * listLen);
    allRemainElements_ = 0;

    for (int64_t i = 0; i < TOPK_LIST_MAX; i++) {
        uint32_t coreIdx = groupIdx * TOPK_LIST_MAX + static_cast<uint32_t>(i);
        if (coreIdx < coreNum_) {
            listRemainElements_[i] = listLen;  // 每路长度 = K
            // 关键：用核偏移 GetCoreWsOffset(coreIdx)，而非 proposal 偏移
            offsets_[i] = GetCoreWsOffset(coreIdx);
            allRemainElements_ += listLen;
        } else {
            listRemainElements_[i] = 0;
        }
    }
}
```

#### 5.4.15 Phase 4：继承机制与 actualOutput 边界检查

**关键**：Phase 4 继承 Phase 3 结束状态，actualOutput 防止输出越界。

```cpp
__aicore__ inline void FinalSortInit()
{
    wsOutOffset_ = 0;
    gmOutOffset_ = 0;
    allRemainElements_ = 0;

    // 关键：根据 listNum_ 设置各路长度（继承 Phase 3 结束状态）
    for (int64_t i = 0; i < TOPK_LIST_MAX; i++) {
        if (i < listNum_ - 1) {
            listRemainElements_[i] = currentElements_;
            offsets_[i] = GetSortOffset<float>(i * currentElements_);
            allRemainElements_ += listRemainElements_[i];
        } else if (i == listNum_ - 1) {
            listRemainElements_[i] = currentTailElements_;
            offsets_[i] = GetSortOffset<float>(i * currentElements_);
            allRemainElements_ += currentTailElements_;
        } else {
            listRemainElements_[i] = 0;
        }
    }
}

__aicore__ inline void Phase4FinalMergeAndOutput()
{
    // 关键：继承 Phase 3 结束状态
    workspaceInput_ = workspaceGm_[workSpaceFlag_];
    // listNum_、currentElements_ 已在 Phase 3 结束时设置好

    if (blockIdx_ == 0) {
        FinalSortInit();

        // 关键：总输入 = K × listNum_（每路已截断到 K）
        allRemainElements_ = static_cast<int64_t>(kVal_) * listNum_;
        int64_t stopThreshold = allRemainElements_ - static_cast<int64_t>(kVal_);

        for (; allRemainElements_ > stopThreshold;) {
            CopyInMultiCore();
            UpdateMrgParam();
            DealingMergeSort();
            UpdateSortInfo();
            ExtractAndCopyOut();
        }
        ClearCache();
    }
    SyncAll();
}

__aicore__ inline void ExtractAndCopyOut()
{
    // 关键：actualOutput 边界检查，防止输出超过 K
    int64_t actualOutput = curLoopSortedNum_;
    if (gmOutOffset_ + actualOutput > static_cast<int64_t>(kVal_)) {
        actualOutput = static_cast<int64_t>(kVal_) - gmOutOffset_;
    }
    if (actualOutput <= 0) {
        // 已输出足够元素，跳过
        LocalTensor<float> sortTempBuffer = sortedQueue_.DeQue<float>();
        sortedQueue_.FreeTensor(sortTempBuffer);
        return;
    }

    LocalTensor<float> sortTempBuffer = sortedQueue_.DeQue<float>();
    LocalTensor<float> castValue = castValueQueue_.AllocTensor<float>();
    LocalTensor<uint32_t> castIndex = castIndexQueue_.AllocTensor<uint32_t>();

    // Extract：从 proposal 格式分离 value 和 index
    Extract(castValue, castIndex, sortTempBuffer,
            (actualOutput + TOPK_EXTRACT_NUM - 1) / TOPK_EXTRACT_NUM);

    // Cast value：float → bf16
    LocalTensor<bfloat16_t> ubOutput1 = outValueQueue_.AllocTensor<bfloat16_t>();
    uint32_t sortedValueAlign = TopkAlign(actualOutput, sizeof(float));
    Cast(ubOutput1, castValue, RoundMode::CAST_RINT, sortedValueAlign);
    outValueQueue_.EnQue(ubOutput1);
    ubOutput1 = outValueQueue_.DeQue<bfloat16_t>();

    // CopyOut value → GM
    DataCopyExtParams copyParamsValue;
    copyParamsValue.blockCount = 1;
    copyParamsValue.blockLen = actualOutput * sizeof(bfloat16_t);
    copyParamsValue.srcStride = 0;
    copyParamsValue.dstStride = 0;
    DataCopyPad(outValueGm_[gmOutOffset_], ubOutput1, copyParamsValue);
    outValueQueue_.FreeTensor(ubOutput1);

    // CopyOut index → GM（ReinterpretCast uint32 → int32）
    castIndexQueue_.EnQue(castIndex);
    castIndex = castIndexQueue_.DeQue<uint32_t>();
    LocalTensor<int32_t> castIndexTemp = castIndex.ReinterpretCast<int32_t>();
    DataCopyExtParams copyParamsIndex;
    copyParamsIndex.blockCount = 1;
    copyParamsIndex.blockLen = actualOutput * sizeof(int32_t);
    copyParamsIndex.srcStride = 0;
    copyParamsIndex.dstStride = 0;
    DataCopyPad(outIndexGm_[gmOutOffset_], castIndexTemp, copyParamsIndex);
    castIndexQueue_.FreeTensor(castIndex);

    sortedQueue_.FreeTensor(sortTempBuffer);
    castValueQueue_.FreeTensor(castValue);

    gmOutOffset_ += actualOutput;
}
```
