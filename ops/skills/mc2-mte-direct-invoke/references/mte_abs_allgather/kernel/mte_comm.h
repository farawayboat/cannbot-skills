#ifndef MTE_COMM_H
#define MTE_COMM_H

#include "utils.h"
#include "kernel_operator.h"

namespace AbsAllGatherImpl {

using namespace AscendC;

/**
 * @brief 常量定义 - 内存对齐与分区布局
 */
constexpr static uint32_t UB_ALIGN_BYTES = 32U;
constexpr static uint32_t FLOAT_ALIGN_NUM = 8U;
constexpr static uint32_t BUFFER_NUM = 2U;
constexpr static uint32_t MAX_PER_BLOCK_NUM = 1024U * 15U;
constexpr static uint64_t STATE_WIN_SIZE = 1024UL * 1024UL;
constexpr static uint64_t SINGLE_STATE_REGION_SIZE = 462UL * 1024UL;
constexpr static uint32_t ZERONE_STATE_POS = 0U;
constexpr static uint64_t WIN_ADDR_ALIGN = 512UL;

/**
 * @brief MTE Win Area 通信类（先计算后通信模式）
 *
 * 与 AllGather+Abs 版本的关键区别：
 * - 没有 CopyDataToWin（省掉了这一步）
 * - 新增 CopyDataFromWin：从 Win Area 读取所有 rank 数据到输出 GM
 * - 新增 localWinOutTensor_：供算子将计算结果直接写入 Win Area
 *
 * 通信流程：
 * 1. 算子直接将计算结果写入 localWinOutTensor_（Win Area 数据区）
 * 2. WriteStatusToWin：通知所有 rank 数据就绪
 * 3. ReadStatus：等待所有 rank 数据就绪
 * 4. CopyDataFromWin：从各 rank 的 Win Area 读取数据到输出 GM
 */
template<typename DataType>
class MTECommunication {
public:
    __aicore__ inline MTECommunication() {};
    __aicore__ inline void InitHcclContextByAddr(GM_ADDR mc2Context);
    __aicore__ inline void ComputeBlockParams();
    __aicore__ inline void InitParams();
    __aicore__ inline void InitGMTensor(GM_ADDR x, GM_ADDR y, uint64_t xSize, uint64_t winSpaceGmSize);
    __aicore__ inline void InitBuffer(TPipe *tPipe);
    __aicore__ inline void SetBlockSize(uint32_t elementsPerBlock, uint64_t aivNum, uint64_t lastBlockNum);
    __aicore__ inline void WriteStatusToWin();
    __aicore__ inline void ReadStatus();
    __aicore__ inline void ComputeTailAivId(uint64_t totalAivCount);
    __aicore__ inline void CopyDataFromWin();
    __aicore__ inline GM_ADDR GetWinAddrGm(uint32_t rankId, uint64_t offset = 0);
    __aicore__ inline GM_ADDR GetWinDataAddrGm(uint32_t rankId, uint32_t winFlag);
    __aicore__ inline GM_ADDR GetWinStatusAddrGm(uint32_t rankId, uint32_t winFlag);

    __gm__ HcclA5OpResParam *hcclContext_;
    uint32_t aivId_{0};
    uint64_t aivNum_{0};
    uint32_t round_{0};
    uint32_t tailBlockNums_{0};
    uint32_t assignedBlockNums_{0};
    uint64_t xOffset_{0};
    uint64_t lastAivId_{0};
    uint32_t winBufferFlags_{0};
    uint32_t xNumPerBlock_{0};
    uint64_t tailXNums_{0};
    uint64_t xNums_{0};
    uint64_t totalLen_{0};
    GlobalTensor<DataType> inputTensor_;         // 输入 GM tensor
    GlobalTensor<DataType> outputTensor_;         // 输出 GM tensor
    GlobalTensor<DataType> localWinOutTensor_;    // 本地 Win Area 数据区 tensor（计算结果直接写入此处）

private:
    __aicore__ inline void CopyDataBlockFromWin(uint32_t remoteRankId, uint64_t readOffset, uint64_t curOutOffset, uint32_t count);

    TQueBind<QuePosition::VECIN, QuePosition::VECOUT, 1> xQueue_;
    TBuf<> winFlagsBuf_;
    TBuf<> writeStateBuf_;
    TBuf<> readStateBuf_;
    TBuf<> stateResetBuf_;

    GlobalTensor<uint32_t> selfWinFlagGMTensor_;
    LocalTensor<DataType> xTmpTensor_;
    LocalTensor<float> stateResetTensor_;
};

template<typename DataType>
__aicore__ inline void MTECommunication<DataType>::InitHcclContextByAddr(GM_ADDR mc2Context)
{
    hcclContext_ = (__gm__ HcclA5OpResParam*)(mc2Context);
}

template<typename DataType>
__aicore__ inline void MTECommunication<DataType>::ComputeBlockParams()
{
    uint64_t stateBufSize = UB_ALIGN_BYTES * 2 + hcclContext_->rankDim * UB_ALIGN_BYTES * 2;
    uint64_t availableUbForData = TOTAL_UB_SIZE - stateBufSize;
    uint64_t maxPerBlockBytes = FloorAlign(availableUbForData / 8, UB_ALIGN_BYTES);
    uint64_t maxPerBlockNum = maxPerBlockBytes / sizeof(DataType);
    xNumPerBlock_ = static_cast<uint32_t>(MIN(MAX_PER_BLOCK_NUM, maxPerBlockNum));
}

template<typename DataType>
__aicore__ inline void MTECommunication<DataType>::InitParams()
{
    aivId_ = GetBlockIdx();
    assignedBlockNums_ = aivId_ < tailBlockNums_ ? round_ + 1 : round_;
    uint64_t blockIdx = aivId_ * round_ + (aivId_ < tailBlockNums_ ? aivId_ : tailBlockNums_);
    xOffset_ = blockIdx * xNumPerBlock_;
}

/**
 * @brief 初始化 GM Tensor 和 Win Area 分区
 *
 * 与 AllGather+Abs 版本的区别：
 * - 同时初始化 inputTensor_（读输入 GM）和 localWinOutTensor_（写 Win Area）
 * - localWinOutTensor_ 用于算子将计算结果直接写入 Win Area（省掉 CopyDataToWin）
 */
template<typename DataType>
__aicore__ inline void MTECommunication<DataType>::InitGMTensor(GM_ADDR x, GM_ADDR y, uint64_t xSize, uint64_t winSpaceGmSize)
{
    inputTensor_.SetGlobalBuffer((__gm__ DataType*)x);
    outputTensor_.SetGlobalBuffer((__gm__ DataType*)y);

    uint64_t currCoreFlagOffset = 2UL * SINGLE_STATE_REGION_SIZE + aivId_ * WIN_ADDR_ALIGN;
    selfWinFlagGMTensor_.SetGlobalBuffer((__gm__ uint32_t*)GetWinAddrGm(hcclContext_->rankId, currCoreFlagOffset));
    LocalTensor<uint32_t> winFlagLocalTensor = winFlagsBuf_.Get<uint32_t>();
    DataCopyExtParams flagCopyInParams{1, static_cast<uint32_t>(UB_ALIGN_BYTES), 0, 0, 0};
    DataCopyPadExtParams<uint32_t> flagPadParams{false, 0, 0, 0};
    DataCopyPad(winFlagLocalTensor, selfWinFlagGMTensor_, flagCopyInParams, flagPadParams);
    SyncFunc<AscendC::HardEvent::MTE2_S>();

    winBufferFlags_ = winFlagLocalTensor.GetValue(ZERONE_STATE_POS);
    winFlagLocalTensor.SetValue(ZERONE_STATE_POS, 1 - winBufferFlags_);

    SyncFunc<AscendC::HardEvent::S_MTE3>();
    DataCopyExtParams flagCopyOutParams{1, static_cast<uint32_t>(UB_ALIGN_BYTES), 0, 0, 0};
    DataCopyPad(selfWinFlagGMTensor_, winFlagLocalTensor, flagCopyOutParams);

    GM_ADDR localWinDataGm = GetWinDataAddrGm(hcclContext_->rankId, winBufferFlags_);
    localWinOutTensor_.SetGlobalBuffer((__gm__ DataType*)localWinDataGm);
}

template<typename DataType>
__aicore__ inline void MTECommunication<DataType>::InitBuffer(TPipe *tPipe)
{
    tPipe->InitBuffer(xQueue_, BUFFER_NUM, xNumPerBlock_ * sizeof(DataType));
    tPipe->InitBuffer(winFlagsBuf_, UB_ALIGN_BYTES);
    tPipe->InitBuffer(writeStateBuf_, UB_ALIGN_BYTES);
    tPipe->InitBuffer(readStateBuf_, hcclContext_->rankDim * UB_ALIGN_BYTES);
    tPipe->InitBuffer(stateResetBuf_, hcclContext_->rankDim * UB_ALIGN_BYTES);

    stateResetTensor_ = stateResetBuf_.Get<float>();
    Duplicate<float>(stateResetTensor_, (float)0.0, static_cast<uint32_t>(hcclContext_->rankDim * FLOAT_ALIGN_NUM));
}

template<typename DataType>
__aicore__ inline void MTECommunication<DataType>::SetBlockSize(uint32_t elementsPerBlock, uint64_t aivNum, uint64_t lastBlockNum)
{
    xNumPerBlock_ = elementsPerBlock;
    aivNum_ = aivNum;
    tailXNums_ = lastBlockNum;
}

template<typename DataType>
__aicore__ inline void MTECommunication<DataType>::ComputeTailAivId(uint64_t totalAivCount)
{
    if (round_ == 0) {
        lastAivId_ = tailBlockNums_ - 1;
    } else {
        lastAivId_ = totalAivCount - 1;
    }
}

template<typename DataType>
__aicore__ inline void MTECommunication<DataType>::WriteStatusToWin()
{
    uint32_t coreOffset = aivId_ * hcclContext_->rankDim;
    for (uint32_t curRank = 0; curRank < hcclContext_->rankDim; ++curRank) {
        LocalTensor<float> statusTensor = writeStateBuf_.Get<float>();
        DataCopy<float>(statusTensor, stateResetTensor_, FLOAT_ALIGN_NUM);
        SyncFunc<AscendC::HardEvent::MTE2_S>();
        statusTensor.SetValue(0, (float)1.0);
        GM_ADDR remoteWinStateGM = GetWinStatusAddrGm(curRank, winBufferFlags_);
        GlobalTensor<float> stateGMTensor;
        stateGMTensor.SetGlobalBuffer((__gm__ float*)remoteWinStateGM);
        uint64_t curOffset = (coreOffset + hcclContext_->rankId) * FLOAT_ALIGN_NUM;
        SyncFunc<AscendC::HardEvent::S_MTE3>();
        DataCopyExtParams stateCopyOutParams{1, static_cast<uint32_t>(FLOAT_ALIGN_NUM * sizeof(float)), 0, 0, 0};
        DataCopyPad(stateGMTensor[curOffset], statusTensor, stateCopyOutParams);
        SyncFunc<AscendC::HardEvent::MTE3_S>();
    }
}

template<typename DataType>
__aicore__ inline void MTECommunication<DataType>::ReadStatus()
{
    GM_ADDR stateGM = GetWinStatusAddrGm(hcclContext_->rankId, winBufferFlags_);
    GlobalTensor<float> selfStatusWinTensor;
    uint32_t offset = aivId_ * hcclContext_->rankDim * FLOAT_ALIGN_NUM;
    selfStatusWinTensor.SetGlobalBuffer((__gm__ float*)(stateGM));
    LocalTensor<float> statusTensor = readStateBuf_.Get<float>();
    float flag = 0;
    uint32_t statusCnt = hcclContext_->rankDim * FLOAT_ALIGN_NUM;
    SumParams sumParams{1, statusCnt, statusCnt};
    float minTarget = hcclContext_->rankDim - (float)0.5;
    float maxTarget = hcclContext_->rankDim + (float)0.5;
    while ((flag < minTarget) || (flag > maxTarget)) {
        SyncFunc<AscendC::HardEvent::S_MTE2>();
        DataCopyExtParams statusCopyInParams{1, static_cast<uint32_t>(statusCnt * sizeof(float)), 0, 0, 0};
        DataCopyPadExtParams<float> statusPadParams{false, 0, 0, 0};
        DataCopyPad(statusTensor, selfStatusWinTensor[offset], statusCopyInParams, statusPadParams);
        SyncFunc<AscendC::HardEvent::MTE2_V>();
        Sum(statusTensor, statusTensor, sumParams);
        SyncFunc<AscendC::HardEvent::V_S>();
        flag = statusTensor.GetValue(0);
    }
    SyncFunc<AscendC::HardEvent::S_MTE3>();
    DataCopyExtParams statusCopyOutParams{1, static_cast<uint32_t>(statusCnt * sizeof(float)), 0, 0, 0};
    DataCopyPad(selfStatusWinTensor[offset], stateResetTensor_, statusCopyOutParams);
}

/**
 * @brief 从远程 Win Area 拷贝单个数据块到输出 GM
 * @param remoteRankId 远程 rank ID
 * @param readOffset Win Area 中的读取偏移（元素数）
 * @param curOutOffset 输出 GM 中的偏移（元素数）
 * @param count 拷贝元素数
 *
 * 搬运路径：远程 Win Area → UB → 输出 GM
 */
template<typename DataType>
__aicore__ inline void MTECommunication<DataType>::CopyDataBlockFromWin(uint32_t remoteRankId, uint64_t readOffset, uint64_t curOutOffset, uint32_t count)
{
    GM_ADDR remoteWinDataGm = GetWinDataAddrGm(remoteRankId, winBufferFlags_);
    GlobalTensor<DataType> remoteWinXTensor;
    remoteWinXTensor.SetGlobalBuffer((__gm__ DataType*)remoteWinDataGm);

    xTmpTensor_ = xQueue_.AllocTensor<DataType>();
    DataCopyExtParams copyInParams{1, static_cast<uint32_t>(count * sizeof(DataType)), 0, 0, 0};
    DataCopyPadExtParams<DataType> padParams{false, 0, 0, 0};
    DataCopyPad(xTmpTensor_, remoteWinXTensor[readOffset], copyInParams, padParams);
    xQueue_.EnQue(xTmpTensor_);
    xTmpTensor_ = xQueue_.DeQue<DataType>();
    DataCopyExtParams copyOutParams{1, static_cast<uint32_t>(count * sizeof(DataType)), 0, 0, 0};
    DataCopyPad(outputTensor_[curOutOffset], xTmpTensor_, copyOutParams);
    xQueue_.FreeTensor(xTmpTensor_);
}

/**
 * @brief 从所有 rank 的 Win Area 拷贝数据到输出 GM
 *
 * 这是"先计算后通信"模式独有的步骤。在 AllGather+Abs 模式中，
 * 通信后的数据直接在读取时做计算写入输出 GM。而在本模式中，
 * 计算结果已经在 Win Area 中，此步骤负责汇聚所有 rank 的数据到输出。
 *
 * 使用错序访问（从自己的 rankId 开始循环）避免所有 rank 同时
 * 读取同一个远程 rank 造成热点。
 */
template<typename DataType>
__aicore__ inline void MTECommunication<DataType>::CopyDataFromWin()
{
    for (uint32_t i = 0; i < hcclContext_->rankDim; ++i) {
        uint32_t remoteRankId = (hcclContext_->rankId + i) % hcclContext_->rankDim;
        uint64_t outBaseOffset = remoteRankId * xNums_;

        for (uint64_t curBlock = 0; curBlock < assignedBlockNums_; ++curBlock) {
            uint64_t curReadOffset = xOffset_ + curBlock * xNumPerBlock_;
            uint64_t curOutOffset = outBaseOffset + xOffset_ + curBlock * xNumPerBlock_;
            uint32_t copyBlockNum = xNumPerBlock_;

            if ((aivId_ == lastAivId_) && (curBlock == assignedBlockNums_ - 1)) {
                copyBlockNum = tailXNums_;
            }
            CopyDataBlockFromWin(remoteRankId, curReadOffset, curOutOffset, copyBlockNum);
        }
    }
    PipeBarrier<PIPE_ALL>();
}

template<typename DataType>
__aicore__ inline GM_ADDR MTECommunication<DataType>::GetWinAddrGm(uint32_t rankId, uint64_t offset)
{
    return (GM_ADDR)(hcclContext_->windowsIn[rankId] + offset);
}

template<typename DataType>
__aicore__ inline GM_ADDR MTECommunication<DataType>::GetWinDataAddrGm(uint32_t rankId, uint32_t winFlag)
{
    if (winFlag == 0U) {
        return GetWinAddrGm(rankId, STATE_WIN_SIZE);
    } else {
        return (GM_ADDR)(hcclContext_->windowsOut[rankId]);
    }
}

template<typename DataType>
__aicore__ inline GM_ADDR MTECommunication<DataType>::GetWinStatusAddrGm(uint32_t rankId, uint32_t winFlag)
{
    if (winFlag == 0U) {
        return GetWinAddrGm(rankId);
    } else {
        return GetWinAddrGm(rankId, SINGLE_STATE_REGION_SIZE);
    }
}

} // namespace AbsAllGatherImpl

#endif // MTE_COMM_H
