# 归并排序算法（MrgSort 外部归并）

**适用场景**: 数据量超过单核 UB 容量，需要多核并行排序 + 跨核归并。

**优势**: 多核并行 tile 排序、4-way 外部归并、SyncAll 次数最小化。

---

## 方案选择对照表

| 数据规模 | 推荐方案 | 核心API | 特点 |
|---------|---------|---------|------|
| **< 8K 元素** | Sort 高阶 API 单次调用 | `Sort<T, true>` | 简单直接，无需分批 |
| **8K ~ UB 容量上限** | Sort 高阶 API 分批调用 | `Sort<T, true>` | API 处理分批排序 |
| **> UB 容量上限** | **多阶段外部归并** | `Sort<T, true>` + `MrgSort<T, true>` | 多核并行 + 跨核归并 |

---

## 多阶段架构

当输入数据量超过单核 UB 容量时，采用多阶段归并架构：

| Phase | 职责 | 核数参与 | SyncAll 次数 | 数据流 |
|-------|------|---------|-------------|--------|
| **Phase 1** | 各核并行 tile 排序 | 全核 | 0 次 | GM → UB → Sort → workspace |
| **Phase 2** | 各核独立归并自己的 tiles | 全核 | 1 次（结束时） | workspace → UB → MrgSort → workspace |
| **Phase 3** | 跨核归并（逐步减少核数） | 递减 | 每轮归并 1 次 | workspace → UB → MrgSort → workspace |
| **Phase 4** | Core 0 最终归并 + Extract 输出 | 1 核 | 1 次（结束） | workspace → UB → Extract → GM |

**关键设计**: Phase 2 无 SyncAll，各核独立运行；总 SyncAll 从原方案的 7+ 次降到约 4 次。

---

## 通用变量定义

| 变量符号 | 含义 | 来源 |
|---------|------|------|
| N | 总元素数 | 输入参数 |
| C | 使用核数 | tiling 计算 |
| T | tileSize | tiling 计算（推荐 4096） |
| M | MRG_SORT_ELEMENT_LEN（通常=4） | 硬件常量 |
| S_c | 单核 tile 数 | ceil(ceil(N/T)/C) |
| E_c | 单核元素数 | S_c × T |

**Phase 2 归并状态变量**：

| 变量 | 含义 | 初始值 | 更新方式 |
|------|------|--------|---------|
| `listNum_` | 当前轮次待归并数列数 | S_c | `ceil(listNum_ / 4)` |
| `currentElements_` | 每路地址间隔（元素数） | T | `currentElements_ × 4` |
| `currentTailElements_` | 尾块实际长度 | 尾核最后一个 tile 大小 | **公式见下文** |
| `workSpaceFlag_` | workspace 输入位置标志 | 0 | 每轮结束后反转 |

---

## Phase 计算逻辑

### Phase 1：各核并行 tile 排序

```
输入：N 个元素（GM）
输出：ceil(N/T) 个有序 tile → workspace[0]

for tileIdx in [0, myTiles):
    globalOffset = blockIdx × S_c × T + tileIdx × T
    curTileSize = (tileIdx == lastTile) ? lastTileSize : T
    DataCopyPad(GM → UB)
    Cast(bf16 → float)  // 如需要
    Concat(value + index → proposal)
    Sort(proposal)
    DataCopyPad(UB → workspace[globalOffset])
```

### Phase 2：各核独立归并

```
输入：每核 S_c 个有序 tile（workspace 核内区域）
输出：C 个有序数列（分散在各核 workspace 区域）

listNum = S_c
currentElements = T
while listNum > 1:
    totalGroups = ceil(listNum / M)
    for each group:
        while allRemainElements > 0:
            CopyIn → MrgSort → CopyOut
            UpdateSortInfo()
    listNum = totalGroups
    currentElements = currentElements × M
    currentTailElements = currentElements × (remainListNum - 1) + currentTailElements
    workSpaceFlag = (workSpaceFlag + 1) % 2
```

### Phase 3：跨核归并

```
输入：C 个有序数列（workspace 各核区域）

listNum = C
while listNum > 4:
    groups = ceil(listNum / M)
    for each group:
        CopyIn → MrgSort → CopyOut
    SyncAll()
    listNum = groups
    currentElements = currentElements × M
```

### Phase 4：最终归并 + 输出

```
输入：≤ 4 个有序数列
输出：N 个元素 → GM（仅 Core 0）

while allRemainElements > 0:
    CopyIn → MrgSort → Extract → CopyOut(GM)
```

---

## UB 内存排布

### Phase 1 UB 分配（tile 排序）

| Buffer | 大小 | 用途 |
|--------|------|------|
| inputQueue | T × sizeof(T) | 输入数据 |
| inputValueTempBuf | T × 4B | 类型转换（如需要） |
| sortedValueIndexUb | T × 4B | 索引 |
| concatTempBuf | T × 8B | Concat tmp |
| sortTempBuf | T × 8B | Sort tmp |
| sortedValueUb | T × 8B | Sort 输出（proposal 格式） |

**proposal 格式**: 每个 proposal 占 8 字节（value 4B + index 4B）

### Phase 2/3 UB 分配（归并）

| Buffer | 大小 | 用途 |
|--------|------|------|
| sortedQueue | 4 × onceMaxElems × 8B | 归并输出 |
| copyInQueue | 4 × onceMaxElems × 8B | 归并输入 |

**onceMaxElems 计算**:
```
onceMaxElems = U / 16  // 192KB / 16B = 12K
onceMaxElems = floor(onceMaxElems / 32) × 32  // 对齐到 32
```

### Phase 4 UB 分配（输出）

| Buffer | 大小 | 用途 |
|--------|------|------|
| sortedQueue | 4 × onceMaxElems × 8B | 归并输出 |
| copyInQueue | 4 × onceMaxElems × 8B | 归并输入 |
| castValueQueue | 4 × onceMaxElems × 4B | value 提取 |
| castIndexQueue | 4 × onceMaxElems × 4B | index 提取 |

---

## Workspace 内存排布

### 双缓冲设计

```
workspace[0]: Phase 1 输出 / 偶数轮归并输入
workspace[1]: 奇数轮归并输出

大小：N × 8B × 2（proposal 格式，双缓冲）
```

### Phase 2 核内区域

```
核 i 的 workspace 区域：[i × E_c × 8B, (i+1) × E_c × 8B)
```

---

## 关键设计要点

### 1. 尾块长度正确更新（极易出错）

**核心公式**（每轮归并结束后更新尾块长度）：

```
currentTailElements_ = currentElements_ × (remainListNum - 1) + currentTailElements_
```

**公式含义**:
- `remainListNum`: 最后一个 group 的实际路数（可能 < 4）
- 新尾块长度 = (前 remainListNum-1 路的完整长度) + (上一轮尾块的残缺长度)

**常见错误**:
```cpp
// ❌ 错误：通过输出长度计算尾块长度
lastBlockActualLen_ = (wsOutOffset_ - wsOutOffsetStart) / 2;

// ✅ 正确：使用公式直接计算
currentTailElements_ = currentElements_ * (remainListNum - 1) + currentTailElements_;
```

### 2. 截断归并（TopK 场景）

**核心原则**: 截断只影响有效长度，不影响地址间隔。

| 概念 | 决定什么 | 截断后的变化 |
|------|---------|-------------|
| **地址间隔** | workspace 中如何定位每路数据起始位置 | **保持不变**（×4 递增） |
| **有效长度** | 每路实际有多少数据可读 | **截断到 K** |

### 3. flag 管理规则

`workSpaceFlag_` 表示**当前归并轮次的输入位置**:

```
workspace[0]: 奇数轮输出 / 偶数轮输入
workspace[1]: 偶数轮输出 / 奏数轮输入

Round 0: 读[flag=0] → 写[1-flag=1] → flag反转 → flag=1
Round 1: 读[flag=1] → 写[1-flag=0] → flag反转 → flag=0
```

**设计原则**: flag 在**每轮归并结束后**由 Phase 管理层交换，公共原子内部不交换。

---

## 常见易错点

| 错误 | 原因 | 解决方案 |
|-----|------|---------|
| VEC_ERROR | 使用 `MrgSort4` 基础 API（910b 禁用） | 使用 `MrgSort` 基础 API 或高阶 API |
| 归并结果错误 | 输入 4 路数据不是各自有序 | 正确计算地址偏移 |
| 越界崩溃 | proposal 偏移计算错误（4B vs 8B） | 使用 `GetSortOffset<T>(n)` |
| 尾块处理错误 | 尾块长度更新公式错误 | 使用公式而非输出长度计算 |

---

## 性能优化建议

### tileSize 经验最优值

| tileSize | UB 剩余空间 | 实测性能 | 评价 |
|----------|-----------|---------|------|
| **4096** | **56 KB** | **最优** | 经验推荐值 |
| 5120 | 21.3 KB | ↓ 4.2% | UB 紧张，性能下降 |

---
