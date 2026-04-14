# Kernel 模板修改指南

## 概述

本文档指导如何基于参考工程创建新的 MC2 MTE 通信算子。有两个参考工程可选：

| 参考工程 | 模式 | 选择条件 |
|---------|------|---------|
| `mte_allgather_abs` | 先通信后计算 | 需要先收集数据再计算 |
| `mte_abs_allgather` | 先计算后通信 | 需要先计算再广播结果（省掉 CopyDataToWin） |

所有需要修改的位置都标注了 `[MODIFY]`。

## 文件修改清单

```
your_op/
├── kernel/
│   ├── your_op.h          [MODIFY] Op 类：计算逻辑
│   └── mte_comm.h         通常不需修改（通信层通用）
├── include/
│   ├── tiling_data.h      [MODIFY] Tiling 结构体名和字段
│   └── utils.h            通常不需修改（工具函数通用）
├── test/
│   └── test_your_op.cpp   [MODIFY] Host 端测试逻辑
├── scripts/
│   └── verify_precision.py [MODIFY] 精度验证逻辑
├── your_op.cpp            [MODIFY] Kernel 入口函数名
├── CMakeLists.txt         [MODIFY] 目标名
├── build.sh               通常不需修改
└── run_multi_data_test.sh [MODIFY] 测试参数
```

## 逐文件修改指南

### 1. `include/tiling_data.h` — Tiling 结构体

```cpp
// [MODIFY] 命名空间
namespace YourOpImpl {

// HcclA5OpResParam 不需修改，是通信上下文标准结构

// [MODIFY] Tiling 信息结构体
struct YourOpTilingInfo {
    uint64_t perRankLen;     // 每 rank 数据长度（必需）
    uint64_t aivNum;         // AIV 核数量（必需）
    uint64_t totalWinSize;   // Win Area 大小（必需）
    // 添加你的算子特有参数，例如：
    // uint32_t someParam;
};

// [MODIFY] 完整 Tiling 结构体
struct YourOpTilingData {
    Mc2InitTiling mc2InitTiling;     // 必须是第一个字段
    Mc2CcTiling mc2CcTiling;         // 通信任务配置
    YourOpTilingInfo tilingInfo;     // 自定义信息
};
```

### 2. `kernel/your_op.h` — Op 类（计算逻辑）

这是最主要的修改文件。核心修改点：

#### 2a. 类名和模板

```cpp
// [MODIFY] 命名空间和类名
namespace YourOpImpl {

template<typename DataType>
class YourOp {
public:
    __aicore__ inline void Init(GM_ADDR x, GM_ADDR y, GM_ADDR mc2Context,
                                 GM_ADDR tilingGM, TPipe *tPipe);
    __aicore__ inline void Process();

private:
    // [MODIFY] 你的计算函数
    __aicore__ inline void ExecuteYourComputation();

    // 以下成员变量根据需要保留或修改
    uint64_t xSize_{0};
    uint64_t xNums_{0};
    // ...

    // [MODIFY] Tiling 指针类型
    __gm__ YourOpTilingData* tilingDataOut_;

    // 通信对象（通常保持不变）
    MTECommunication<DataType> mteComm_;

    // [MODIFY] 根据你的计算逻辑调整 UB 队列
    TQue<QuePosition::VECIN, 1> xInQueue_;
    TQue<QuePosition::VECOUT, 1> computeOutQueue_;
};
```

#### 2b. Init 函数

Init 中通信初始化部分通常不需要修改，只需修改：
- Tiling 结构体名称
- UB Buffer 分配（根据你的计算需要的额外空间）

```cpp
template<typename DataType>
__aicore__ inline void YourOp<DataType>::Init(...)
{
    // 通信初始化（不变）
    mteComm_.InitHcclContextByAddr(mc2Context);
    tilingDataOut_ = (__gm__ YourOpTilingData*)tilingGM;  // [MODIFY] 类型名

    // 获取 Tiling 参数（字段名可能变化）
    auto&& tInfo = tilingDataOut_->tilingInfo;
    xNums_ = tInfo.perRankLen;
    // ...

    // 通信参数计算（不变）
    mteComm_.ComputeBlockParams();
    // ...

    // [MODIFY] UB Buffer 分配 — 根据你的计算逻辑调整
    tPipe->InitBuffer(xInQueue_, 2U, mteComm_.xNumPerBlock_ * sizeof(DataType));
    tPipe->InitBuffer(computeOutQueue_, 2U, mteComm_.xNumPerBlock_ * sizeof(DataType));
    // 如果需要额外的中间 Buffer：
    // tPipe->InitBuffer(tmpBuf_, mteComm_.xNumPerBlock_ * sizeof(DataType));

    // 通信对象初始化（不变）
    mteComm_.SetBlockSize(mteComm_.xNumPerBlock_, tInfo.aivNum, tailXNums_);
    mteComm_.InitParams();
    mteComm_.InitBuffer(tPipe);
    mteComm_.InitGMTensor(x, y, xSize_, totalWinSize_);
}
```

#### 2c. 计算函数 — 核心修改点

根据选择的模式，计算函数的结构不同：

**模式一：先通信后计算（mte_allgather_abs）**

计算函数从 Win Area 读取数据，做计算，写入输出 GM：

```cpp
// [MODIFY] 替换整个计算逻辑
template<typename DataType>
__aicore__ inline void YourOp<DataType>::ExecuteYourComputation()
{
    // 等待所有 rank 数据就绪（不变）
    mteComm_.ReadStatus();

    // 遍历当前核负责的数据块
    for (uint64_t curBlock = 0; curBlock < mteComm_.assignedBlockNums_; ++curBlock) {
        uint64_t curXOffset = mteComm_.xOffset_ + curBlock * mteComm_.xNumPerBlock_;
        uint32_t copyBlockNum = mteComm_.xNumPerBlock_;
        if ((mteComm_.aivId_ == mteComm_.lastAivId_) &&
            (curBlock == mteComm_.assignedBlockNums_ - 1)) {
            copyBlockNum = tailXNums_;
        }

        // 遍历所有 rank（错序读取）
        for (uint32_t i = 0; i < mteComm_.hcclContext_->rankDim; ++i) {
            uint32_t remoteRankId = (mteComm_.hcclContext_->rankId + i)
                                    % mteComm_.hcclContext_->rankDim;

            // 获取远程 Win Area 数据地址
            GM_ADDR remoteDataGm = mteComm_.GetWinDataAddrGm(
                remoteRankId, mteComm_.winBufferFlags_);
            remoteWinTensor_.SetGlobalBuffer((__gm__ DataType*)remoteDataGm);

            // ===== MTE 读：Win Area → UB =====
            LocalTensor<DataType> xTmp = xInQueue_.AllocTensor<DataType>();
            DataCopyExtParams copyInParams{
                1, static_cast<uint32_t>(copyBlockNum * sizeof(DataType)), 0, 0, 0};
            DataCopyPadExtParams<DataType> padParams{false, 0, 0, 0};
            DataCopyPad(xTmp, remoteWinTensor_[curXOffset], copyInParams, padParams);
            xInQueue_.EnQue(xTmp);
            xTmp = xInQueue_.DeQue<DataType>();

            // ===== [MODIFY] AIV 计算 =====
            LocalTensor<DataType> result = computeOutQueue_.AllocTensor<DataType>();
            YourCompute(result, xTmp, copyBlockNum);
            computeOutQueue_.EnQue(result);
            result = computeOutQueue_.DeQue<DataType>();

            // ===== MTE 写：UB → GM 输出 =====
            uint64_t outOffset = remoteRankId * xNums_
                                 + mteComm_.xOffset_
                                 + curBlock * mteComm_.xNumPerBlock_;
            DataCopyExtParams copyOutParams{
                1, static_cast<uint32_t>(copyBlockNum * sizeof(DataType)), 0, 0, 0};
            DataCopyPad(mteComm_.outputTensor_[outOffset], result, copyOutParams);

            computeOutQueue_.FreeTensor(result);
            xInQueue_.FreeTensor(xTmp);
        }
    }
}
```

**模式二：先计算后通信（mte_abs_allgather，省掉 CopyDataToWin）**

计算函数从输入 GM 读取数据，做计算，结果直接写入 Win Area：

```cpp
// [MODIFY] 替换整个计算逻辑
template<typename DataType>
__aicore__ inline void YourOp<DataType>::ExecuteYourComputeToWin()
{
    for (uint64_t curBlock = 0; curBlock < mteComm_.assignedBlockNums_; ++curBlock) {
        uint64_t curXOffset = mteComm_.xOffset_ + curBlock * mteComm_.xNumPerBlock_;
        uint32_t copyBlockNum = mteComm_.xNumPerBlock_;
        if ((mteComm_.aivId_ == mteComm_.lastAivId_) &&
            (curBlock == mteComm_.assignedBlockNums_ - 1)) {
            copyBlockNum = tailXNums_;
        }

        // ===== MTE 读：从输入 GM 读取到 UB =====
        LocalTensor<DataType> xTmp = xInQueue_.AllocTensor<DataType>();
        DataCopyExtParams copyInParams{
            1, static_cast<uint32_t>(copyBlockNum * sizeof(DataType)), 0, 0, 0};
        DataCopyPadExtParams<DataType> padParams{false, 0, 0, 0};
        DataCopyPad(xTmp, mteComm_.inputTensor_[curXOffset], copyInParams, padParams);
        xInQueue_.EnQue(xTmp);
        xTmp = xInQueue_.DeQue<DataType>();

        // ===== [MODIFY] AIV 计算 =====
        LocalTensor<DataType> result = computeOutQueue_.AllocTensor<DataType>();
        YourCompute(result, xTmp, copyBlockNum);
        computeOutQueue_.EnQue(result);
        result = computeOutQueue_.DeQue<DataType>();

        // ===== MTE 写：计算结果直接写入 Win Area（关键优化）=====
        // 写入 localWinOutTensor_ 而不是 outputTensor_
        DataCopyExtParams copyOutParams{
            1, static_cast<uint32_t>(copyBlockNum * sizeof(DataType)), 0, 0, 0};
        DataCopyPad(mteComm_.localWinOutTensor_[curXOffset], result, copyOutParams);

        computeOutQueue_.FreeTensor(result);
        xInQueue_.FreeTensor(xTmp);
    }
    PipeBarrier<PIPE_ALL>();
}
```

#### 2d. Process 函数

根据模式选择不同的流程：

**模式一：先通信后计算**
```cpp
template<typename DataType>
__aicore__ inline void YourOp<DataType>::Process()
{
    if ASCEND_IS_AIC { return; }

    mteComm_.CopyDataToWin();        // 将输入数据写入 Win Area
    mteComm_.WriteStatusToWin();     // 通知所有 rank
    ExecuteYourComputation();        // 从 Win 读 + 计算 + 写 GM（含 ReadStatus）
}
```

**模式二：先计算后通信（省掉 CopyDataToWin）**
```cpp
template<typename DataType>
__aicore__ inline void YourOp<DataType>::Process()
{
    if ASCEND_IS_AIC { return; }

    ExecuteYourComputeToWin();       // 从 GM 读 + 计算 + 结果直接写 Win Area
    mteComm_.WriteStatusToWin();     // 通知所有 rank
    mteComm_.ReadStatus();           // 等待所有 rank 数据就绪
    mteComm_.CopyDataFromWin();      // 从 Win Area 汇聚到输出 GM
}
```

### 3. `your_op.cpp` — Kernel 入口

```cpp
#include "kernel_operator.h"
#include "kernel/your_op.h"

using namespace AscendC;
using namespace YourOpImpl;

// [MODIFY] helper 函数名、Op 类名
__attribute__((always_inline)) __aicore__ __inline__ void your_op_fp16(
    GM_ADDR x, GM_ADDR y, GM_ADDR workspaceGM, GM_ADDR mc2Context, GM_ADDR tilingGM)
{
    KERNEL_TASK_TYPE_DEFAULT(KERNEL_TYPE_AIV_ONLY);
    TPipe pipe;
    YourOp<half> op;
    op.Init(x, y, mc2Context, tilingGM, &pipe);
    op.Process();
}

// [MODIFY] 核函数名
extern "C" __global__ __aicore__ void YourOp_Generic(
    GM_ADDR x, GM_ADDR y, GM_ADDR workspaceGM, GM_ADDR mc2Context, GM_ADDR tilingGM)
{
    your_op_fp16(x, y, workspaceGM, mc2Context, tilingGM);
}

// [MODIFY] Host 端 launch 函数名
extern "C" void your_op_demo(uint32_t blockDim, void* stream,
    uint8_t* x, uint8_t* y, uint8_t* workspaceGM, uint8_t* mc2Context, uint8_t* tilingGM)
{
    YourOp_Generic<<<blockDim, nullptr, stream>>>(
        x, y, workspaceGM, mc2Context, tilingGM);
}
```

**Kernel 入口三函数结构**：
1. **helper 函数**：`__attribute__((always_inline))` + 具体类型特化，设置 `KERNEL_TYPE_AIV_ONLY`
2. **核函数**：`extern "C" __global__ __aicore__`，调用 helper
3. **launch 函数**：`extern "C"` 普通函数，使用 `<<<>>>` 启动核函数

### 4. `test/test_your_op.cpp` — Host 端测试

[MODIFY] 主要修改点：

1. **数据生成**：替换 `GenerateRandomFP16Data` 为适合你算子的输入数据生成
2. **CPU 参考实现**：替换 `CPUReferenceAllGatherAbs` 为你的算子的 CPU 参考实现
3. **extern 声明**：修改 launch 函数名
4. **输入输出内存分配**：根据你的算子调整

### 5. `CMakeLists.txt`

```cmake
# [MODIFY] 项目名
project(your_op)

# [MODIFY] Kernel 源文件
ascendc_library(ascendc_kernels SHARED ${CMAKE_CURRENT_SOURCE_DIR}/your_op.cpp)

# [MODIFY] 测试目标名和源文件
add_executable(test_your_op ${CMAKE_CURRENT_SOURCE_DIR}/test/test_your_op.cpp)
```

### 6. `scripts/verify_precision.py`

[MODIFY] 替换 `all_gather_abs_reference` 为你的算子的 CPU 参考实现。

## 扩展：后续支持 Matmul + MTE 通信

当前参考工程是纯 AIV 算子。后续扩展为 AIC Matmul + AIV MTE 通信时，主要变化：

| 变化 | 纯 AIV（当前） | AIC Matmul + AIV MTE |
|------|---------------|---------------------|
| `KERNEL_TASK_TYPE` | `KERNEL_TYPE_AIV_ONLY` | `KERNEL_TYPE_MIX_AIV_AIC` 或自定义 |
| AIC 核行为 | `if ASCEND_IS_AIC return;` | AIC 核执行 Matmul |
| 流水掩盖 | 无 | 通信与 Matmul 并行 |
| Tiling | 仅通信 Tiling | 通信 + `TCubeTiling` |
| UB 管理 | AIV 独占 | AIC/AIV 各自管理 |

扩展时需要：
1. 添加 `#include "lib/matmul_intf.h"` 和 Matmul 相关代码
2. AIC 核执行 Matmul 计算，AIV 核执行 MTE 通信
3. 在 Tiling 中添加 `TCubeTiling` 结构体
4. 实现通信与计算的流水掩盖调度

具体实现可参考 `asc-devkit/docs/guide/算子实践参考/SIMD算子实现/融合算子编程/通算融合/算子实现.md` 中 AllGatherMatmul 的 Kernel 实现。

## mte_comm.h 根据模式选择

两个参考工程的 `mte_comm.h` 略有不同：

| 功能 | mte_allgather_abs（先通信后计算） | mte_abs_allgather（先计算后通信） |
|------|----------------------------------|----------------------------------|
| `CopyDataToWin` | 有（GM→Win） | 无（省掉） |
| `CopyDataFromWin` | 无 | 有（Win→GM） |
| `localWinXGMTensor_` / `localWinOutTensor_` | 私有（`localWinXGMTensor_`，仅内部使用） | 公共（`localWinOutTensor_`，供算子直接写入） |
| `xGMTensor_` / `inputTensor_` | 私有（`xGMTensor_`） | 公共（`inputTensor_`，供算子读取输入） |

如果你的算子是先计算后通信，使用 `mte_abs_allgather` 的 `mte_comm.h`，它提供了 `localWinOutTensor_` 公共成员供你在计算函数中将结果直接写入 Win Area。

## utils.h 通常不需修改

包含的工具函数（`CeilDiv`、`FloorAlign`、`BlockAlignMod`、`SyncFunc`）都是通用计算辅助，适用于所有 MC2 MTE 算子。
