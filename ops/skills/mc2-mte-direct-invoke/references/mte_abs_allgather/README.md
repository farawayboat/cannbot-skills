# Abs + AllGather 通信-计算融合算子（先计算后通信模式）

## 简介

本模板展示 **先计算后通信** 的 MC2 MTE+AIV 融合模式：先 Abs（AIV 计算），计算结果直接写入 Win Area；然后 AllGather（MTE 通信），从 Win Area 汇聚所有 rank 数据到输出 GM。

**核心优化**：省掉 CopyDataToWin 步骤，将计算结果直接写入 Win Area。

### 与 AllGather+Abs（先通信后计算）的对比

| 对比项 | AllGather+Abs（mte_allgather_abs） | Abs+AllGather（本模板） |
|--------|-----------------------------------|------------------------|
| 流程顺序 | CopyDataToWin → WriteStatus → ReadStatus → 从Win读+计算+写GM | 从GM读+计算+写Win → WriteStatus → ReadStatus → CopyDataFromWin |
| Win Area 用途 | 存储原始输入数据 | 直接作为计算输出地址 |
| CopyDataToWin | 需要 | **省掉** |
| CopyDataFromWin | 不需要（读Win时直接计算写GM） | 需要（从Win搬到GM） |
| 适用场景 | 通信数据就是原始输入（先通信后计算） | 通信数据是计算结果（先计算后通信） |

### 数据流对比

```
AllGather+Abs（先通信后计算）：
  GM输入 → UB → Win（CopyDataToWin）→ WriteStatus → ReadStatus → Win → UB → Abs → UB → GM输出

Abs+AllGather（先计算后通信，本模板）：
  GM输入 → UB → Abs → UB → Win（直接写入）→ WriteStatus → ReadStatus → Win → UB → GM输出
```

核心优化：计算结果直接写入 Win Area，省掉了 CopyDataToWin 对本地数据的单独遍历，
减少了一次完整的 GM→UB→Win 搬运过程。

## 目录结构

```
mte_abs_allgather/
├── kernel/
│   ├── abs_all_gather.h    # [MODIFY] Op 类：ExecuteAbsToWin + Process
│   └── mte_comm.h          # MTECommunication 类（含 CopyDataFromWin）
├── include/
│   ├── tiling_data.h       # [MODIFY] Tiling 结构体
│   └── utils.h             # 辅助函数
├── test/
│   └── test_abs_all_gather.cpp  # [MODIFY] Host 端测试
├── scripts/
│   └── verify_precision.py      # 精度验证
├── abs_all_gather.cpp      # Kernel 入口
├── CMakeLists.txt          # [MODIFY] 构建配置
├── build.sh                # 编译脚本
└── run_multi_data_test.sh  # 多数据量测试脚本
```

## 快速开始

### 1. 环境准备

```bash
export ASCEND_HOME_PATH=/path/to/cann
source ${ASCEND_HOME_PATH}/set_env.sh
export RANK_TABLE_FILE=/path/to/ranktable.json
```

### 2. 编译运行

```bash
bash build.sh
bash run_multi_data_test.sh
```

## 核心设计

### Process() 流程

```cpp
void AbsAllGatherOp<DataType>::Process()
{
    if ASCEND_IS_AIC { return; }

    // 步骤 1: Abs 计算，结果直接写入 Win Area（省掉 CopyDataToWin）
    ExecuteAbsToWin();

    // 步骤 2: 通知所有 rank 数据就绪
    mteComm_.WriteStatusToWin();

    // 步骤 3: 等待所有 rank 数据就绪
    mteComm_.ReadStatus();

    // 步骤 4: 从 Win Area 汇聚所有 rank 数据到输出 GM
    mteComm_.CopyDataFromWin();
}
```

### ExecuteAbsToWin() — 计算结果直接写 Win

```cpp
// 关键：写入 localWinOutTensor_ 而不是 outputTensor_
for (每个数据块) {
    // GM → UB
    DataCopyPad(xTmp, inputTensor_[offset], ...);

    // AIV 计算：Abs
    Abs(absOut, xTmp, count);

    // UB → Win Area（直接写入，省掉 CopyDataToWin）
    DataCopyPad(localWinOutTensor_[offset], absOut, ...);
}
```

### mte_comm.h 的变化

与 AllGather+Abs 版本的 mte_comm.h 相比：
- **去掉** `CopyDataToWin`（不再需要）
- **新增** `CopyDataFromWin`：从各 rank 的 Win Area 读取数据到输出 GM
- **新增** `inputTensor_` 和 `localWinOutTensor_` 公共成员

## 创建新算子

选择本模板的条件：你的算子是**先计算后通信**（计算结果需要广播给所有 rank）。

1. 复制本目录到新算子名
2. 修改 `kernel/abs_all_gather.h` 中 `ExecuteAbsToWin()`，将 `Abs` 替换为你的计算逻辑
3. 确保计算结果写入 `mteComm_.localWinOutTensor_` 而非 `mteComm_.outputTensor_`
4. 修改 Tiling 结构体、Kernel 入口、测试代码等（同 mte_allgather_abs 模板）

## 精度标准

FP16: atol=1e-3, rtol=5e-4

## 参考资料

- 先通信后计算模板：`references/mte_allgather_abs/`
- MTE+AIV 融合开发完整指南：参见本 skill 的 SKILL.md
