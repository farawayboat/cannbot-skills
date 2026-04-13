---
name: SyncAll race in multi-round GlobalSum
description: Using 1 SyncAll in GlobalSum causes data race when called in a loop (e.g., binary search)
type: pitfall
platform: 910b
verified: true
tags: [pitfall, verified, syncall, race-condition, multi-core]
---

# P041: 多轮 GlobalSum 中的 SyncAll 竞态

## 现象

在二分搜索等多轮算法中，每轮都调用 GlobalSum（各核写计数到 wsCtl → 聚合 → 广播），若 GlobalSum 只用 1 次 SyncAll，**第 N+1 轮的写入会覆盖第 N 轮尚未被所有核读取的数据**，导致非确定性的精度错误。

## 错误写法

```cpp
// GlobalSum — 1 SyncAll（有 race condition）
int32_t GlobalSum(int32_t myCount) {
    ib.SetValue(0, myCount);
    DataCopy(wsCtl[blockIdx * 8], ib, 8);
    PipeBarrier<PIPE_MTE3>(); SyncAll();  // 只有 1 次 SyncAll
    // 所有核自行读 40 个计数并求和
    int32_t total = 0;
    for (c = 0; c < numCores; c++) {
        DataCopy(ib, wsCtl[c * 8], 8); PipeBarrier<PIPE_MTE2>();
        total += ib.GetValue(0);
    }
    return total;
}
```

问题：Core A 完成读取后进入下一轮并覆写 wsCtl[A*8]，而 Core B 还在读上一轮的数据。

## 正确写法

```cpp
// 写入
ib.SetValue(0, myCount);
DataCopy(wsCtl[blockIdx * 8], ib, 8);
PipeBarrier<PIPE_MTE3>(); SyncAll();  // 第 1 次同步：确保所有核写完

// Core 0 汇总
if (blockIdx == 0) {
    int32_t total = 0;
    for (c = 0; c < numCores; c++) {
        DataCopy(ib, wsCtl[c * 8], 8); PipeBarrier<PIPE_MTE2>();
        total += ib.GetValue(0);
    }
    ib.SetValue(0, total);
    DataCopy(wsCtl[480], ib, 8); PipeBarrier<PIPE_MTE3>();
}
SyncAll();  // 第 2 次同步：确保 Core 0 写完 total

// 所有核读 total
DataCopy(ib, wsCtl[480], 8); PipeBarrier<PIPE_MTE2>();
return ib.GetValue(0);
```

**实测表现**: 1-SyncAll 版本在对抗性数据上 50% 的运行出现 60-329 个元素精度错误。恢复 2-SyncAll 后 5 次运行均 100% 正确。

## 根因
wsCtl 中的计数区域被多轮复用。第 N+1 轮某核写入的新计数可能覆盖第 N 轮其他核尚未读完的旧计数，导致求和结果偏差，进而使二分搜索收敛到错误的阈值。
