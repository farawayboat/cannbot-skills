# MTE Win Area 通信机制详解

## 什么是 MTE Win Area 通信

MTE（Memory Transfer Engine）是 Ascend NPU 上的数据搬运引擎。在 MC2 算子中，MTE 被用于在 rank 间通过**共享内存窗口（Win Area）**直接传输数据，无需经过 HCCL 服务端调度。

核心思路：每个 rank 拥有一块 Win Area 内存，该内存对所有 rank 可见。rank 间通过 MTE 引擎直接读写彼此的 Win Area，配合状态标志实现同步。

## Win Area 内存布局

每个 rank 的 Win Area 由 `HcclAllocComResourceByTiling` 分配，分为两个分区（双缓冲），通过 `winBufferFlags_` 交替使用：

```
windowsIn[rankId] 指向的内存空间：
┌──────────────────────────────────────────────────────┐
│ 偏移 0                                               │
│ ┌──────────────┐                                     │
│ │ 状态区 0      │  [0, 462KB)        SINGLE_STATE_REGION_SIZE = 462KB │
│ ├──────────────┤                                     │
│ │ 状态区 1      │  [462KB, 924KB)                     │
│ ├──────────────┤                                     │
│ │ 标志区        │  [924KB, 1MB)      存储 winBufferFlags │
│ ├──────────────┤                                     │
│ │ 数据区 0      │  [1MB, 1MB+dataSize)  当 winFlag==0 时使用 │
│ └──────────────┘                                     │
└──────────────────────────────────────────────────────┘

windowsOut[rankId] 指向的独立内存空间：
┌──────────────────────────────────────────────────────┐
│ 数据区 1        │  [0, dataSize)      当 winFlag==1 时使用 │
└──────────────────────────────────────────────────────┘
```

### 关键常量

```cpp
constexpr uint64_t STATE_WIN_SIZE = 1024UL * 1024UL;          // 状态+标志区总大小：1MB
constexpr uint64_t SINGLE_STATE_REGION_SIZE = 462UL * 1024UL; // 单个状态分区：462KB
constexpr uint64_t WIN_ADDR_ALIGN = 512UL;                    // Win 地址对齐要求
constexpr uint32_t FLOAT_ALIGN_NUM = 8U;                      // 状态值对齐（32B/4B=8 个 float）
```

### 地址获取

```cpp
// 获取 Win Area 基地址
GM_ADDR GetWinAddrGm(uint32_t rankId, uint64_t offset = 0) {
    return (GM_ADDR)(hcclContext_->windowsIn[rankId] + offset);
}

// 获取数据区地址（根据 winFlag 切换分区）
GM_ADDR GetWinDataAddrGm(uint32_t rankId, uint32_t winFlag) {
    if (winFlag == 0U) {
        return GetWinAddrGm(rankId, STATE_WIN_SIZE);  // windowsIn 中 1MB 之后
    } else {
        return (GM_ADDR)(hcclContext_->windowsOut[rankId]);  // windowsOut 独立区域
    }
}

// 获取状态区地址
GM_ADDR GetWinStatusAddrGm(uint32_t rankId, uint32_t winFlag) {
    if (winFlag == 0U) {
        return GetWinAddrGm(rankId);                          // 偏移 0
    } else {
        return GetWinAddrGm(rankId, SINGLE_STATE_REGION_SIZE); // 偏移 462KB
    }
}
```

## 通信流程

MTE Win Area 通信有两种模式，根据计算和通信的先后顺序选择。

### 模式一：先通信后计算（CopyDataToWin → 计算）

适用场景：通信数据就是原始输入，计算在通信之后执行（如 AllGather+Abs）。

流程分为四个阶段：

#### 阶段 1：CopyDataToWin — 将本地数据写入 Win Area

每个 rank 的每个 AIV 核将自己负责的数据块从 GM 拷贝到本地 Win Area 的数据区。

```
GM(输入数据) ──MTE──> UB ──MTE──> Win Area 数据区
```

实现要点：
- 每个 AIV 核处理自己分配到的数据块（由 `xOffset_` 和 `assignedBlockNums_` 确定）
- 最后一个核的最后一个块可能是尾块（`tailXNums_` 元素）
- 拷贝完成后 `PipeBarrier<PIPE_ALL>()` 确保所有搬运完成

```cpp
// 搬运路径：GM → UB (xQueue_) → Win Area
xTmpTensor_ = xQueue_.AllocTensor<DataType>();
DataCopyPad(xTmpTensor_, xGMTensor_[curXOffset], ...);  // GM → UB
xQueue_.EnQue(xTmpTensor_);
xTmpTensor_ = xQueue_.DeQue<DataType>();
DataCopyPad(localWinXGMTensor_[curXOffset], xTmpTensor_, ...);  // UB → Win
xQueue_.FreeTensor(xTmpTensor_);
```

#### 阶段 2：WriteStatusToWin + ReadStatus（同步）

（见下文"状态同步机制"章节）

#### 阶段 3：从 Win Area 读取 + 计算 + 写 GM

等待所有 rank 数据就绪后，遍历所有 rank 的 Win Area，读取数据、做计算、写入输出 GM。

```cpp
// 遍历所有 rank（错序读取）
for (uint32_t i = 0; i < rankDim; ++i) {
    uint32_t remoteRankId = (rankId + i) % rankDim;
    // Win Area → UB → 计算 → 输出 GM
}
```

### 模式二：先计算后通信（计算 → CopyDataFromWin）

适用场景：通信内容依赖于计算结果（如 Abs+AllGather）。**核心优化：省掉 CopyDataToWin 步骤**。

流程分为四个阶段：

#### 阶段 1：计算结果直接写入 Win Area（替代 CopyDataToWin）

每个 AIV 核从 GM 读取输入数据到 UB，执行计算，然后将结果直接写入本地 Win Area 的 `localWinOutTensor_`，而不是写入 `outputTensor_`。

```
GM(输入数据) ──MTE──> UB ──计算──> UB ──MTE──> Win Area 数据区
```

```cpp
// 关键：计算结果直接写入 Win Area
DataCopyPad(xTmp, inputTensor_[curXOffset], ...);       // GM → UB
Abs(absOut, xTmp, copyBlockNum);                         // 计算
DataCopyPad(localWinOutTensor_[curXOffset], absOut, ...); // UB → Win Area
```

这比"先 CopyDataToWin 再从 Win 读回计算"少了一次完整的 GM→UB→Win 搬运。

#### 阶段 2：WriteStatusToWin + ReadStatus（同步）

（与模式一完全相同）

#### 阶段 3：CopyDataFromWin — 从 Win Area 汇聚数据到输出 GM

等待所有 rank 数据就绪后，从每个 rank 的 Win Area 读取已计算好的数据，搬运到输出 GM。

```
远程 Win Area ──MTE──> UB ──MTE──> GM(输出)
```

```cpp
// 遍历所有 rank（错序读取）
for (uint32_t i = 0; i < rankDim; ++i) {
    uint32_t remoteRankId = (rankId + i) % rankDim;
    // Win Area → UB → 输出 GM（纯搬运，不做计算）
    DataCopyPad(xTmpTensor_, remoteWinXTensor[xOffset_], ...);  // Win → UB
    DataCopyPad(outputTensor_[curOutOffset], xTmpTensor_, ...);  // UB → GM
}
```

### 如何选择模式

| 判断条件 | 选择 |
|---------|------|
| 需要先收集其他 rank 数据再计算 | 模式一（先通信后计算） |
| 需要先计算再把结果广播给其他 rank | 模式二（先计算后通信） |
| 通信数据就是原始输入 | 模式一 |
| 通信数据是计算结果 | 模式二 |

### 状态同步机制

每个 AIV 核向**所有 rank**（包括自己）的状态区写入"已就绪"标志。

状态区布局（每个 rank 的状态区内）：
```
状态区大小 = aivNum * rankDim * FLOAT_ALIGN_NUM * sizeof(float)

偏移 = (aivId * rankDim + srcRankId) * FLOAT_ALIGN_NUM
       ^^^^^^^^^^^^^^^^   ^^^^^^^^^^
       当前核 ID          写入方的 rank ID

写入值 = 1.0（float）
```

**为什么每个 AIV 核都要写所有 rank？** 因为每个核负责的数据块不同，目标 rank 在 ReadStatus 时需要确认**所有源 rank 的所有核**都完成了数据写入。

#### WriteStatusToWin — 通知所有 rank 数据就绪

（两种模式通用）向每个 rank 的状态区写入标志位 `1.0`，通知该 rank 自己的数据已就绪。

#### ReadStatus — 等待所有 rank 数据就绪

每个 AIV 核轮询读取**自己 rank** 的状态区，检查所有 rank 是否都已写入标志。

验证方法：
1. 读取当前核对应的状态区段（`rankDim * FLOAT_ALIGN_NUM` 个 float）
2. `Sum` 求和得到总值
3. 判断：`sum ∈ [rankDim - 0.5, rankDim + 0.5)` → 所有 rank 就绪
4. 就绪后清零状态区（写入全 0），为下一轮通信做准备

```cpp
// 轮询直到所有 rank 就绪
float flag = 0;
float minTarget = rankDim - 0.5f;
float maxTarget = rankDim + 0.5f;
while ((flag < minTarget) || (flag > maxTarget)) {
    DataCopyPad(statusTensor, selfStatusWinTensor[offset], ...);  // 读状态
    Sum(statusTensor, statusTensor, sumParams);                    // 求和
    flag = statusTensor.GetValue(0);                               // 取值
}
// 就绪后清零
DataCopyPad(selfStatusWinTensor[offset], stateResetTensor_, ...);
```

## 双缓冲机制

Win Area 使用乒乓缓冲（winBufferFlags_）避免读写冲突：

```
轮次 N（winFlag=0）：写分区 0，读分区 0
    → 完成后翻转标志：winFlag = 1 - 0 = 1
轮次 N+1（winFlag=1）：写分区 1，读分区 1
    → 完成后翻转标志：winFlag = 1 - 1 = 0
```

标志存储在 Win Area 的标志区（偏移 `2 * SINGLE_STATE_REGION_SIZE + aivId * WIN_ADDR_ALIGN`），每个 AIV 核独立维护。

初始化时读取当前标志并翻转：
```cpp
winBufferFlags_ = winFlagLocalTensor.GetValue(0);       // 读当前值
winFlagLocalTensor.SetValue(0, 1 - winBufferFlags_);    // 写翻转值
```

## 错序访问优化

在从 Win Area 读取其他 rank 的数据时，使用**错序访问**避免所有 rank 同时读同一个远程 rank 造成热点：

```cpp
// 遍历顺序：从自己的 rankId 开始循环
for (uint32_t i = 0; i < rankDim; ++i) {
    uint32_t remoteRankId = (rankId + i) % rankDim;
    // 从 remoteRankId 的 Win Area 读取数据
}
```

假设 4 个 rank，各 rank 的读取顺序：
```
rank 0: [0, 1, 2, 3]
rank 1: [1, 2, 3, 0]
rank 2: [2, 3, 0, 1]
rank 3: [3, 0, 1, 2]
```

这样在任一时刻，不同 rank 读取的远程 rank 不同，分散了内存访问压力。

## UB 空间管理

MTE 通信模块需要的 UB 空间：

| Buffer | 大小 | 用途 |
|--------|------|------|
| `xQueue_` | `2 * xNumPerBlock_ * sizeof(DataType)` | 数据搬运（双缓冲） |
| `winFlagsBuf_` | 32B | Win 标志位 |
| `writeStateBuf_` | 32B | 写状态 |
| `readStateBuf_` | `rankDim * 32B` | 读状态（所有 rank） |
| `stateResetBuf_` | `rankDim * 32B` | 状态清零 |

分块大小计算（基于 UB 容量动态计算）：
```cpp
uint64_t stateBufSize = 32 * 2 + rankDim * 32 * 2;
uint64_t availableUbForData = TOTAL_UB_SIZE - stateBufSize;
uint64_t maxPerBlockBytes = FloorAlign(availableUbForData / 8, 32);
xNumPerBlock_ = min(15360, maxPerBlockBytes / sizeof(DataType));
```

## 多核切分

数据在 AIV 核间均匀分配：

```
totalBlockNums = CeilDiv(dataSize, xNumPerBlock_ * sizeof(DataType))
round = totalBlockNums / aivNum          # 每核基本块数
tailBlockNums = totalBlockNums % aivNum  # 余数块

AIV[0..tailBlockNums-1]：round + 1 块
AIV[tailBlockNums..aivNum-1]：round 块
```

核间偏移计算：
```cpp
aivId = GetBlockIdx();
assignedBlockNums = (aivId < tailBlockNums) ? round + 1 : round;
blockIdx = aivId * round + min(aivId, tailBlockNums);
xOffset = blockIdx * xNumPerBlock_;
```

## HcclA5OpResParam 结构体

这是 MTE 通信的核心上下文，由 Host 侧 `HcclAllocComResourceByTiling` 填充：

```cpp
struct HcclA5OpResParam {
    uint64_t workSpace;                   // 工作空间地址
    uint64_t workSpaceSize;               // 工作空间大小
    uint32_t rankId;                      // 当前 rank ID (0 ~ rankDim-1)
    uint32_t rankDim;                     // 总 rank 数
    uint64_t winSize;                     // Win Area 大小
    uint64_t windowsIn[MAX_RANK_NUM];     // 所有 rank 的输入 Win Area 地址
    uint64_t windowsOut[MAX_RANK_NUM];    // 所有 rank 的输出 Win Area 地址
    uint64_t xnAddr;                      // 预留
    uint64_t ckeAddr;                     // 预留
    uint64_t msAddr;                      // 预留
    uint64_t msSize;                      // 预留
};
```

Kernel 侧通过 `GM_ADDR mc2Context` 参数获取，强转使用：
```cpp
hcclContext_ = (__gm__ HcclA5OpResParam*)(mc2Context);
```
