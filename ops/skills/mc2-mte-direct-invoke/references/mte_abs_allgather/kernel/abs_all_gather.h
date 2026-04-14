#ifndef ABS_ALL_GATHER_KERNEL_H
#define ABS_ALL_GATHER_KERNEL_H

#include "utils.h"
#include "mte_comm.h"

namespace AbsAllGatherImpl {

using namespace AscendC;

/**
 * @brief Abs + AllGather 算子类（先计算后通信模式）
 *
 * 功能：先对本 rank 的输入数据计算 Abs，结果直接写入 Win Area；
 *       然后通过 AllGather 汇聚所有 rank 的结果到输出 GM。
 *
 * 与 AllGather+Abs（先通信后计算）的关键区别：
 *
 * AllGather+Abs 流程（通信依赖输入数据）：
 *   CopyDataToWin → WriteStatus → ReadStatus → 从Win读+计算+写GM
 *
 * Abs+AllGather 流程（通信依赖计算结果）：
 *   从GM读+计算+写Win → WriteStatus → ReadStatus → CopyDataFromWin
 *
 * 核心优化点：
 *   当计算在通信之前时（先计算后通信），可以将计算结果直接写入
 *   Win Area（localWinOutTensor_），从而省掉 CopyDataToWin 步骤。
 *   这减少了一次完整的 GM→UB→Win 数据搬运。
 *
 * 适用条件：
 *   - 通信内容依赖于计算结果（先计算后通信）
 *   - 计算的输入来自 GM，计算的输出需要广播给所有 rank
 */
template<typename DataType>
class AbsAllGatherOp {
public:
    __aicore__ inline AbsAllGatherOp() {};
    __aicore__ inline void Init(GM_ADDR x, GM_ADDR y, GM_ADDR mc2Context, GM_ADDR tilingGM, TPipe *tPipe);
    __aicore__ inline void Process();

private:
    // [MODIFY] 替换为你的计算函数
    __aicore__ inline void ExecuteAbsToWin();

    uint64_t xSize_{0};
    uint64_t xNums_{0};
    uint64_t totalLen_{0};
    uint64_t totalWinSize_{0};
    uint64_t tailXNums_{0};
    uint32_t totalBlockNums_{0};
    uint32_t rankDim_{0};

    __gm__ AbsAllGatherTilingData* tilingDataOut_;
    MTECommunication<DataType> mteComm_;

    // [MODIFY] 根据你的计算逻辑调整 UB 队列
    TQue<QuePosition::VECIN, 1> xInQueue_;
    TQue<QuePosition::VECOUT, 1> absOutQueue_;
};

template<typename DataType>
__aicore__ inline void AbsAllGatherOp<DataType>::Init(GM_ADDR x, GM_ADDR y, GM_ADDR mc2Context, GM_ADDR tilingGM, TPipe *tPipe)
{
    mteComm_.InitHcclContextByAddr(mc2Context);
    tilingDataOut_ = (__gm__ AbsAllGatherTilingData*)tilingGM;

    auto&& tInfo = tilingDataOut_->tilingInfo;
    xNums_ = tInfo.perRankLen;
    xSize_ = xNums_ * sizeof(DataType);
    totalLen_ = xNums_ * mteComm_.hcclContext_->rankDim;
    totalWinSize_ = tInfo.totalWinSize;
    rankDim_ = mteComm_.hcclContext_->rankDim;

    mteComm_.ComputeBlockParams();

    tailXNums_ = BlockAlignMod(xNums_, mteComm_.xNumPerBlock_);

    totalBlockNums_ = CeilDiv(xSize_, mteComm_.xNumPerBlock_ * sizeof(DataType));

    mteComm_.round_ = totalBlockNums_ / tInfo.aivNum;
    mteComm_.tailBlockNums_ = totalBlockNums_ % tInfo.aivNum;
    mteComm_.ComputeTailAivId(tInfo.aivNum);
    mteComm_.tailXNums_ = tailXNums_;
    mteComm_.xNums_ = xNums_;
    mteComm_.totalLen_ = totalLen_;

    // [MODIFY] UB Buffer 分配 — 根据你的计算逻辑调整
    tPipe->Reset();
    tPipe->InitBuffer(xInQueue_, 2U, mteComm_.xNumPerBlock_ * sizeof(DataType));
    tPipe->InitBuffer(absOutQueue_, 2U, mteComm_.xNumPerBlock_ * sizeof(DataType));

    mteComm_.SetBlockSize(mteComm_.xNumPerBlock_, tInfo.aivNum, tailXNums_);
    mteComm_.InitParams();
    mteComm_.InitBuffer(tPipe);
    mteComm_.InitGMTensor(x, y, xSize_, totalWinSize_);
}

/**
 * @brief 执行 Abs 计算并将结果直接写入 Win Area
 *
 * 这是"先计算后通信"模式的核心函数。
 * 数据流：GM 输入 → UB → Abs 计算 → Win Area（localWinOutTensor_）
 *
 * [MODIFY] 替换 Abs 为你的计算逻辑。关键点是计算结果写入
 * mteComm_.localWinOutTensor_ 而不是 mteComm_.outputTensor_。
 */
template<typename DataType>
__aicore__ inline void AbsAllGatherOp<DataType>::ExecuteAbsToWin()
{
    for (uint64_t curBlock = 0; curBlock < mteComm_.assignedBlockNums_; ++curBlock) {
        uint64_t curXOffset = mteComm_.xOffset_ + curBlock * mteComm_.xNumPerBlock_;

        uint32_t copyBlockNum = mteComm_.xNumPerBlock_;
        if ((mteComm_.aivId_ == mteComm_.lastAivId_) && (curBlock == mteComm_.assignedBlockNums_ - 1)) {
            copyBlockNum = tailXNums_;
        }

        // ===== MTE 读：从输入 GM 读取数据到 UB =====
        LocalTensor<DataType> xTmp = xInQueue_.AllocTensor<DataType>();
        DataCopyExtParams copyInParams{1, static_cast<uint32_t>(copyBlockNum * sizeof(DataType)), 0, 0, 0};
        DataCopyPadExtParams<DataType> padInParams{false, 0, 0, 0};
        DataCopyPad(xTmp, mteComm_.inputTensor_[curXOffset], copyInParams, padInParams);
        xInQueue_.EnQue(xTmp);
        xTmp = xInQueue_.DeQue<DataType>();

        // ===== [MODIFY] AIV 计算：Abs =====
        LocalTensor<DataType> absOut = absOutQueue_.AllocTensor<DataType>();
        Abs(absOut, xTmp, copyBlockNum);
        absOutQueue_.EnQue(absOut);
        absOut = absOutQueue_.DeQue<DataType>();

        // ===== MTE 写：计算结果直接写入 Win Area（关键优化）=====
        // 写入 localWinOutTensor_ 而不是 outputTensor_，省掉后续的 CopyDataToWin
        DataCopyExtParams copyOutParams{1, static_cast<uint32_t>(copyBlockNum * sizeof(DataType)), 0, 0, 0};
        DataCopyPad(mteComm_.localWinOutTensor_[curXOffset], absOut, copyOutParams);

        absOutQueue_.FreeTensor(absOut);
        xInQueue_.FreeTensor(xTmp);
    }
    PipeBarrier<PIPE_ALL>();
}

/**
 * @brief 算子处理入口
 *
 * 先计算后通信流程（对比 AllGather+Abs 的先通信后计算）：
 *
 * AllGather+Abs（先通信后计算）：
 *   1. CopyDataToWin    ← 将输入数据写入 Win Area
 *   2. WriteStatusToWin ← 通知所有 rank
 *   3. ReadStatus + 计算 ← 等待后从 Win 读取并计算
 *
 * Abs+AllGather（先计算后通信，本算子）：
 *   1. ExecuteAbsToWin   ← 计算结果直接写入 Win Area（省掉 CopyDataToWin）
 *   2. WriteStatusToWin  ← 通知所有 rank
 *   3. ReadStatus        ← 等待所有 rank 数据就绪
 *   4. CopyDataFromWin   ← 从 Win Area 汇聚到输出 GM
 */
template<typename DataType>
__aicore__ inline void AbsAllGatherOp<DataType>::Process()
{
    if ASCEND_IS_AIC {
        return;
    }

    // 步骤 1: Abs 计算，结果直接写入 Win Area（省掉 CopyDataToWin）
    ExecuteAbsToWin();

    // 步骤 2: 通知所有 rank 数据就绪
    mteComm_.WriteStatusToWin();

    // 步骤 3: 等待所有 rank 数据就绪
    mteComm_.ReadStatus();

    // 步骤 4: 从 Win Area 汇聚所有 rank 数据到输出 GM
    mteComm_.CopyDataFromWin();
}

} // namespace AbsAllGatherImpl

#endif // ABS_ALL_GATHER_KERNEL_H
