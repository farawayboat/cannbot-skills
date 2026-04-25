<!-- @file: alg-merge-sort.md
     @topic: sort, merge, mrgsort, tiling, methodology
     @agents: designer, implementer, compile_debugger, precision_debugger
     @platform: ascend910b -->
# 归并排序算法方案设计（ascend910b）

本文档描述基于 MrgSort API 的外部归并排序方案设计，适用于 Sort、ArgSort、TopK 等排序类算子。

---

## 0. 方案适用约束

**本方案基于大规模 MrgSort 外部归并排序**，适用条件如下：

| 条件 | 要求 | 说明 |
|------|------|------|
| **数据规模** | totalElements > 单核 UB 容量上限 | 小规模数据可直接用 Sort 高阶 API 单次调用 |
| **排序方式** | MrgSort 4-way 外部归并 | 依赖 MrgSort API 的多路归并能力 |
| **平台约束** | ascend910b (A2) | 需使用高阶 MrgSort API，MrgSort4 基础 API 禁用 |

### 0.1 不同规模下的方案选择

| 数据规模 | 推荐方案 | 核心API | 特点 |
|---------|---------|---------|------|
| **< 8K 元素** | Sort 高阶 API 单次调用 | `Sort<T, true>` | 简单直接，无需分批 |
| **8K ~ UB 容量上限** | Sort 高阶 API 分批调用 | `Sort<T, true>` | API 处理分批排序 |
| **> UB 容量上限** | **多阶段外部归并方案** | `Sort<T, true>` + `MrgSort<T, true>` | 多核并行 + 跨核归并 |

### 0.2 方案本质

**本质**：基于 MrgSort 4-way 外部归并的多核并行排序框架。

**核心假设**：
1. 数据量足够大，单个核无法一次性排序完成
2. MrgSort API 可处理 4 路归并（MRG_SORT_ELEMENT_LEN = 4）
3. 多核并行可显著减少 tile 内排序时间
4. 核间同步（SyncAll）开销较大，应最小化

---

## 1. 方案设计

### 1.1 多阶段架构

当输入数据量超过单核 UB 容量时，采用多阶段归并架构：

| Phase | 职责 | 核数参与 | SyncAll 次数 | 数据流 |
|-------|------|---------|-------------|--------|
| **Phase 1** | 各核并行 tile 排序 | 全核 | 0 次 | GM → UB → Sort → workspace |
| **Phase 2** | 各核独立归并自己的 tiles | 全核 | 1 次（结束时） | workspace → UB → MrgSort → workspace |
| **Phase 3** | 跨核归并（逐步减少核数） | 递减 | 每轮归并 1 次 | workspace → UB → MrgSort → workspace |
| **Phase 4** | Core 0 最终归并 + Extract 输出 | 1 核 | 1 次（结束） | workspace → UB → Extract → GM |

**关键优势**：
- Phase 2 无 SyncAll，各核独立运行
- 总 SyncAll 从原方案的 7+ 次降到约 4 次

### 1.2 通用变量定义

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
| `currentTailElements_` | 尾块实际长度 | 见下表 | **公式：`currentElements_ × (remainListNum-1) + currentTailElements_`** |
| `workSpaceFlag_` | workspace 输入位置标志 | 0 | 每轮结束后反转 |

**尾块初始值区分**：
- 尾核（blockIdx_ == coreNum_-1）的最后一个 tile 可能是残缺的
- 其他核的最后一个 tile 是满 tile

### 1.3 Phase 计算逻辑

#### Phase 1：各核并行 tile 排序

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
    Cast(bf16 → float)  // 如需要
    Concat(value + index → proposal)
    Sort(proposal)
    DataCopyPad(UB → workspace[globalOffset])
```

#### Phase 2：各核独立归并

```
输入：每核 S_c 个有序 tile（workspace 核内区域）
归并轮次：ceil(log_M(S_c)) 轮 M-way 归并
输出：C 个有序数列（分散在各核 workspace 区域）

计算逻辑（每核独立）：
  listNum = S_c
  currentElements = T
  while listNum > 1:
    totalGroups = ceil(listNum / M)
    for each group (g = 0 .. totalGroups-1):
      InitGroup(g)  // 设置 offsets_、listRemainElements_
      while allRemainElements > 0:
        CopyInMultiCore(workspace核内区域 → UB)
        MrgSort(exhaustion=true)
        UpdateSortInfo()
        CopyOutMultiCore(UB → workspace核内区域)

    // 轮次结束更新参数
    remainListNum = listNum - (totalGroups - 1) × M
    listNum = totalGroups
    currentElements = currentElements × M  // 地址间隔
    currentTailElements = currentElements × (remainListNum - 1) + currentTailElements
    workSpaceFlag = (workSpaceFlag + 1) % 2
```

#### Phase 3：跨核归并

```
输入：C 个有序数列（workspace 各核区域）
归并轮次：ceil(log_M(C)) 轮
地址间隔：currentElements × M（不变）

计算逻辑：
  listNum = C
  currentElements = S_c × T  // 每路初始长度

  while listNum > 4:
    groups = ceil(listNum / M)
    // 跨核并行：groups 个核各处理 1 组

    for each group:
      offsets[i] = (groupIdx × M + i) × E_c × 2
      lengths[i] = 有效长度

      CopyInMultiCore(workspace → UB)
      MrgSort(exhaustion=true)
      CopyOutMultiCore(UB → workspace)

    SyncAll()
    listNum = groups
    currentElements = currentElements × M
    workSpaceFlag = (workSpaceFlag + 1) % 2
```

#### Phase 4：最终归并 + 输出

```
输入：ceil(C/M^rounds) 个有序数列
输出：N 个元素 → GM

计算逻辑（仅 Core 0）：
  allRemainElements = listNum × 有效长度

  while allRemainElements > 0:
    CopyInMultiCore(workspace → UB)
    MrgSort(exhaustion=true)
    Extract(proposal → value, index)
    Cast(float → bf16)  // 如需要
    DataCopyPad(UB → GM)
    allRemainElements -= curLoopSortedNum
```

---

## 2. UB 内存排布

### 2.1 Phase 1 UB 分配

| Buffer | 大小 | 用途 |
|--------|------|------|
| inputQueue | T × sizeof(T) | 输入数据 |
| inputValueTempBuf | T × 4B | 类型转换（如需要） |
| sortedValueIndexUb | T × 4B | 索引 |
| concatTempBuf | T × 8B | Concat tmp |
| sortTempBuf | T × 8B | Sort tmp |
| sortedValueUb | T × 8B | Sort 输出（proposal 格式） |

**proposal 格式**：每个 proposal 占 8 字节（value 4B + index 4B）

### 2.2 Phase 2/3 UB 分配

| Buffer | 大小 | 用途 |
|--------|------|------|
| sortedQueue | 4 × onceMaxElems × 8B | 归并输出 |
| copyInQueue | 4 × onceMaxElems × 8B | 归并输入 |

onceMaxElems 计算：
```
onceMaxElems = U / 16  // 192KB / 16B = 12K
onceMaxElems = floor(onceMaxElems / 32) × 32  // 对齐到 32
```

### 2.3 Phase 4 UB 分配

| Buffer | 大小 | 用途 |
|--------|------|------|
| sortedQueue | 4 × onceMaxElems × 8B | 归并输出 |
| copyInQueue | 4 × onceMaxElems × 8B | 归并输入 |
| castValueQueue | 4 × onceMaxElems × 4B | value 提取 |
| castIndexQueue | 4 × onceMaxElems × 4B | index 提取 |

### 2.4 pipe_.Reset() 阶段切换

```
Phase 1 结束：
  SyncAll()
  pipe_.Reset()  // 释放 Phase 1 UB
  AllocatePhase2UB()  // 重新分配 Phase 2 UB

Phase 2 结束：
  SyncAll()
  pipe_.Reset()
  AllocatePhase4UB()  // 重新分配 Phase 4 UB
```

---

## 3. Workspace 内存排布

### 3.1 双缓冲设计

```
workspace[0]: Phase 1 输出 / 偶数轮归并输入
workspace[1]: 奇数轮归并输出 / 偶数轮归并输入

大小：N × 8B × 2（proposal 格式，双缓冲）
```

### 3.2 Phase 2 核内区域

```
核 i 的 workspace 区域：[i × E_c × 8B, (i+1) × E_c × 8B)

布局示意：
workspace[0]:
┌──────────────────────────────────────────────────────────┐
│ 核0区域      │ 核1区域      │ ... │ 核C-1区域    │ (空闲) │
│ [0, E_c×8)  │ [E_c×8, ...) │     │              │        │
│ Phase1输出   │ Phase1输出   │     │ Phase1输出   │        │
│ Phase2输出  │ Phase2输出  │     │ Phase2输出  │        │
└──────────────────────────────────────────────────────────┘
```

### 3.3 地址计算关键点

**GetSortLen / GetSortOffset 单位说明**：

| 函数 | 返回值单位 | 用途 |
|------|-----------|------|
| `GetSortLen<T>(n)` | **float 数** = n × 2 | proposal 数量转为 float 索引 |
| `GetSortOffset<T>(n)` | **float 数** = n × 2 | proposal 偏移转为 float 索引 |

---

## 4. 关键设计要点

### 4.1 尾块长度正确更新（极易出错）

**核心公式**（每轮归并结束后更新尾块长度）：

```
currentTailElements_ = currentElements_ × (remainListNum - 1) + currentTailElements_
```

**公式含义**：
- `remainListNum`：最后一个 group 的实际路数（可能 < 4）
- `currentElements_`：当前轮次每路的地址间隔
- 新尾块长度 = (前 remainListNum-1 路的完整长度) + (上一轮尾块的残缺长度)

**常见错误**：
```cpp
// 错误：通过输出长度计算尾块长度
lastBlockActualLen_ = (wsOutOffset_ - wsOutOffsetStart) / 2;

// 正确：使用公式直接计算
currentTailElements_ = currentElements_ * (remainListNum - 1) + currentTailElements_;
```

### 4.2 截断归并（TopK 场景）

**核心原则**：截断只影响有效长度，不影响地址间隔。

| 概念 | 决定什么 | 截断后的变化 |
|------|---------|-------------|
| **地址间隔** | workspace 中如何定位每路数据起始位置 | **保持不变**（×4 递增） |
| **有效长度** | 每路实际有多少数据可读 | **截断到 K** |

**正确方案**：
```cpp
// 截断后更新参数
addressStride_ = addressStride_ * TOPK_LIST_MAX;  // 地址间隔保持 ×4

// Init 中计算有效长度
int64_t effectiveLength = truncationFlag_
    ? min(addressStride_, static_cast<int64_t>(kVal_))
    : addressStride_;

// 地址计算用 addressStride_（地址间隔）
offsets_[i] = baseOffset + blockNum * addressStride_;

// 有效长度用于读取
listRemainElements_[i] = effectiveLength;
```

### 4.3 flag 管理规则

**flag 语义定义**：

`workSpaceFlag_` 表示**当前归并轮次的输入位置**。

```
workspace[0]: 奇数轮输出 / 偶数轮输入
workspace[1]: 偶数轮输出 / 奇数轮输入

Round 0: 读[flag=0] → 写[1-flag=1] → flag反转 → flag=1
Round 1: 读[flag=1] → 写[1-flag=0] → flag反转 → flag=0
下一轮继承反转后的 flag，直接作为输入位置
```

**设计原则**：flag 在**每轮归并结束后**由 Phase 管理层交换，公共原子内部不交换。

---

## 5. 常见易错点

### 5.1 UB 地址对齐（32B）

**所有向量 API 要求操作的 LocalTensor 起始地址 32B 对齐。**

| dtype | sizeof(T) | offset 需为几的倍数 |
|-------|-----------|-------------------|
| fp16/bf16 | 2B | 16 |
| fp32 | 4B | 8 |
| int8 | 1B | 32 |

### 5.2 LocalTensor::operator[] 是元素偏移

**不是字节偏移，是元素偏移。**

```cpp
LocalTensor<float> buf;
buf[10]  // 偏移 10 个 float 元素 = 40 字节，不是 10 字节
```

### 5.3 MrgSort4 基础 API 在 910b 上不可用

ascend910b（A2）平台**不支持** `MrgSort4` 基础 API，会触发 VEC_ERROR。

**必须使用 `MrgSort` 基础 API 或 `MrgSort<T, true>` 高阶 API**。

### 5.4 MrgSort 输入有序性约束

**MrgSort API 约束**：
- 输入的 4 論数据必须**各自有序**
- 循环调用时需正确计算地址偏移，确保每路输入仍有序

---

## 6. 性能优化建议

### 6.1 减少 SyncAll（首要优化）

| 方案 | SyncAll 次数 | 优化点 |
|------|-------------|--------|
| 原三阶段 | 7+ 次 | Phase 2 每轮跨核归并都需 SyncAll |
| 多阶段 | 约 4 次 | Phase 2 改为核内归并 |

### 6.2 tileSize 经验最优值

**实测结论**：tileSize = 4096 是性能最优的经验值。

| tileSize | UB 剩余空间 | 实测性能 | 评价 |
|----------|-----------|---------|------|
| **4096** | **56 KB** | **最优** | 经验推荐值 |
| 5120 | 21.3 KB | ↓ 4.2% | UB 紧张，性能下降 |

---

## 7. 参考文档

- [api-mrgsort.md](../../ascendc-api-best-practices/references/api-mrgsort.md) — MrgSort API 使用指南
- `/mnt/workspace/cheng-ziyang2/code/ops-math/math/sort/op_kernel/arch35/merge_sort_big_size.h` — 归并排序实现参考