#ifndef MTE_COMM_H
#define MTE_COMM_H

#include "utils.h"
#include "basic_api/kernel_basic_intf.h"
#include "adv_api/reduce/sum.h"

namespace AllGatherAbsMTECommImpl {

using namespace AscendC;
using namespace AllGatherAbsImpl;

/**
 * @brief 常量定义 - 内存对齐与分区布局
 */
constexpr static uint32_t UB_ALIGN_BYTES = 32U;         // UB 32字节对齐要求（InitBuffer/DataCopyPad 需要）
constexpr static uint32_t FLOAT_ALIGN_NUM = 8U;         // float 类型对齐元素数（32B/4B=8，状态区布局使用）
constexpr static uint32_t BUFFER_NUM = 2U;              // 双缓冲数量
constexpr static uint32_t MAX_PER_BLOCK_NUM = 1024U * 15U;  // 经验最优上限：15KB = 15360 元素
constexpr static uint64_t STATE_WIN_SIZE = 1024UL * 1024UL;           // 状态区大小：1MB
constexpr static uint64_t SINGLE_STATE_REGION_SIZE = 462UL * 1024UL;  // 单个状态分区大小：462KB
constexpr static uint32_t ZERONE_STATE_POS = 0U;        // 状态值在 tensor 中的位置
constexpr static uint64_t WIN_ADDR_ALIGN = 512UL;       // Win area 地址对齐要求

/**
 * @brief MTE Win Area 通信类
 * 
 * 负责 MTE（Memory Transfer Engine）Win Area 数据传输和状态同步：
 * 1. 将本地数据写入 Win area（CopyDataToWin）
 * 2. 通知其他 rank 数据就绪（WriteStatusToWin）
 * 3. 等待所有 rank 数据就绪（ReadStatus）
 * 4. 从 Win area 读取其他 rank 数据（GetWinDataAddrGm）
 * 
 * Win Area 双缓冲机制：
 * - 分区0（windowsIn）：状态区[0, 462KB) + 数据区[1MB, 1MB+数据大小)
 * - 分区1（windowsOut）：数据区[0, 数据大小)（独立内存区域）
 * - 每轮通信切换分区，实现乒乓缓冲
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
    __aicore__ inline void CopyDataToWin();
    __aicore__ inline void WriteStatusToWin();
    __aicore__ inline void ReadStatus();
    __aicore__ inline void ComputeTailAivId(uint64_t totalAivCount);
    __aicore__ inline GM_ADDR GetWinAddrGm(uint32_t rankId, uint64_t offset = 0);
    __aicore__ inline GM_ADDR GetWinDataAddrGm(uint32_t rankId, uint32_t winFlag);
    __aicore__ inline GM_ADDR GetWinStatusAddrGm(uint32_t rankId, uint32_t winFlag);

    // 公共成员变量
    __gm__ HcclA5OpResParam *hcclContext_;     // HCCL 上下文（包含 rankId, rankDim, Win addresses）
    uint32_t aivId_{0};                        // 当前 AIV 核 ID
    uint64_t aivNum_{0};                       // AIV 核总数
    uint32_t round_{0};                        // 每个 AIV 处理的完整块数（整除部分）
    uint32_t tailBlockNums_{0};                // 尾块数量（非整除部分，分配给前 tailBlockNums_ 个 AIV）
    uint32_t assignedBlockNums_{0};            // 当前 AIV 分配到的块数
    uint64_t xOffset_{0};                      // 当前 AIV 处理的数据起始偏移（元素数）
    uint64_t lastAivId_{0};                    // 最后一个 AIV 核 ID（处理尾块）
    uint32_t winBufferFlags_{0};               // 当前使用的 Win 分区标志（0 或 1）
    uint32_t xNumPerBlock_{0};                 // 每块的元素数
    uint64_t tailXNums_{0};                    // 尾块的元素数
    GlobalTensor<DataType> outputTensor_;      // 输出 GM tensor

private:
    __aicore__ inline void CopyDataBlock(uint64_t curXOffset, uint32_t count);

    // 私有成员变量
    GlobalTensor<DataType> xGMTensor_;              // 输入 GM tensor
    GlobalTensor<DataType> localWinXGMTensor_;      // 本地 Win area GM tensor
    GlobalTensor<uint32_t> selfWinFlagGMTensor_;    // Win 标志位 GM tensor

    LocalTensor<DataType> xTmpTensor_;              // 临时数据 Local tensor
    LocalTensor<float> stateResetTensor_;           // 状态重置 tensor（全0）

    TQueBind<QuePosition::VECIN, QuePosition::VECOUT, 1> xQueue_;  // 数据搬运队列
    TBuf<> winFlagsBuf_;          // Win 标志位缓冲区
    TBuf<> writeStateBuf_;        // 写状态缓冲区
    TBuf<> readStateBuf_;         // 读状态缓冲区
    TBuf<> stateResetBuf_;        // 状态重置缓冲区
};

/**
 * @brief 初始化 HCCL 上下文
 * @param mc2Context HcclAllocComResourceByTiling 返回的上下文地址
 * 
 * 将传入的 mc2Context 强转为 HcclA5OpResParam 指针
 */
template<typename DataType>
__aicore__ inline void MTECommunication<DataType>::InitHcclContextByAddr(GM_ADDR mc2Context)
{
    hcclContext_ = (__gm__ HcclA5OpResParam*)(mc2Context);
}

/**
 * @brief 计算分块大小（策略1：基于 UB 容量动态计算）
 * 
 * 计算步骤：
 * 1. 预留状态缓冲区空间：64B + 2 * rankDim * 32B
 * 2. 剩余空间分配给8个双缓冲数据队列
 * 3. 限制最大为 15360 元素（经验最优值）
 */
template<typename DataType>
__aicore__ inline void MTECommunication<DataType>::ComputeBlockParams()
{
    // 状态缓冲区大小
    uint64_t stateBufSize = UB_ALIGN_BYTES * 2 + hcclContext_->rankDim * UB_ALIGN_BYTES * 2;
    
    // 剩余空间用于双缓冲数据队列（8个缓冲区）
    uint64_t availableUbForData = TOTAL_UB_SIZE - stateBufSize;
    uint64_t maxPerBlockBytes = FloorAlign(availableUbForData / 8, UB_ALIGN_BYTES);
    
    // 计算元素数
    uint64_t maxPerBlockNum = maxPerBlockBytes / sizeof(DataType);
    
    // 限制为经验最优值
    xNumPerBlock_ = static_cast<uint32_t>(MIN(MAX_PER_BLOCK_NUM, maxPerBlockNum));
}

/**
 * @brief 初始化当前 AIV 核的参数
 * 
 * 计算当前 AIV 核负责处理的数据块：
 * 1. 获取当前核 ID（aivId_）
 * 2. 计算分配的块数：
 *    - 前 tailBlockNums_ 个核：round_ + 1 块
 *    - 其他核：round_ 块
 * 3. 计算数据起始偏移：
 *    - xOffset_ = blockIdx * xNumPerBlock_
 *    - blockIdx = aivId_ * round_ + min(aivId_, tailBlockNums_)
 * 
 * @example 假设 10 块，4 个 AIV
 *   round = 10 / 4 = 2
 *   tailBlockNums = 10 % 4 = 2
 *   AIV0: 3 块（round+1），offset = 0 * 2 + 0 = 0
 *   AIV1: 3 块（round+1），offset = 1 * 2 + 1 = 3
 *   AIV2: 2 块（round），  offset = 2 * 2 + 2 = 6
 *   AIV3: 2 块（round），  offset = 3 * 2 + 2 = 8
 */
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
 * @param x 输入数据 GM 地址
 * @param y 输出数据 GM 地址
 * @param xSize 每个 rank 的数据大小（字节）
 * @param winSpaceGmSize Win area 总大小
 * 
 * 步骤：
 * 1. 设置输入输出 GM tensor
 * 2. 读取并切换 Win 分区标志：
 *    - 从 [2*SINGLE_STATE_REGION_SIZE + aivId*WIN_ADDR_ALIGN] 读取当前标志
 *    - 将标志取反（0->1 或 1->0）并写回
 * 3. 根据 winBufferFlags_ 设置本地 Win area 数据区地址
 * 
 * Win Area 分区布局：
 * - [0, 462KB): 状态区0
 * - [462KB, 924KB): 状态区1
 * - [924KB, 1MB): 标志区
 * - [1MB, 1MB+数据大小): 数据区0（winFlag=0）
 * - [winOut, 数据大小): 数据区1（winFlag=1）
 * 
 */
template<typename DataType>
__aicore__ inline void MTECommunication<DataType>::InitGMTensor(GM_ADDR x, GM_ADDR y, uint64_t xSize, uint64_t winSpaceGmSize)
{
    xGMTensor_.SetGlobalBuffer((__gm__ DataType*)x);
    outputTensor_.SetGlobalBuffer((__gm__ DataType*)y);

    // 读取当前核的 Win 分区标志
    uint64_t currCoreFlagOffset = 2UL * SINGLE_STATE_REGION_SIZE + aivId_ * WIN_ADDR_ALIGN;
    selfWinFlagGMTensor_.SetGlobalBuffer((__gm__ uint32_t*)GetWinAddrGm(hcclContext_->rankId, currCoreFlagOffset));
    LocalTensor<uint32_t> winFlagLocalTensor = winFlagsBuf_.Get<uint32_t>();
    DataCopyExtParams flagCopyInParams{1, static_cast<uint32_t>(UB_ALIGN_BYTES), 0, 0, 0};
    DataCopyPadExtParams<uint32_t> flagPadParams{false, 0, 0, 0};
    DataCopyPad(winFlagLocalTensor, selfWinFlagGMTensor_, flagCopyInParams, flagPadParams);
    SyncFunc<AscendC::HardEvent::MTE2_S>();
    
    // 获取当前标志并取反
    winBufferFlags_ = winFlagLocalTensor.GetValue(ZERONE_STATE_POS);
    winFlagLocalTensor.SetValue(ZERONE_STATE_POS, 1 - winBufferFlags_);
    
    // 写回新标志（切换分区）
    SyncFunc<AscendC::HardEvent::S_MTE3>();
    DataCopyExtParams flagCopyOutParams{1, static_cast<uint32_t>(UB_ALIGN_BYTES), 0, 0, 0};
    DataCopyPad(selfWinFlagGMTensor_, winFlagLocalTensor, flagCopyOutParams);

    // 设置本地 Win area 数据区地址
    GM_ADDR localDataSpaceGm = GetWinDataAddrGm(hcclContext_->rankId, winBufferFlags_);
    localWinXGMTensor_.SetGlobalBuffer((__gm__ DataType*)localDataSpaceGm);
}

/**
 * @brief 初始化 UB 缓冲区
 * @param tPipe TPipe 指针
 * 
 * 分配 UB 空间：
 * - xQueue_: 数据搬运队列（TQueBind），双缓冲
 * - winFlagsBuf_: Win 标志位，32B
 * - writeStateBuf_: 写状态，32B
 * - readStateBuf_: 读状态，rankDim * 32B（存储所有 rank 的状态）
 * - stateResetBuf_: 状态重置，rankDim * 32B
 * 
 * 初始化 stateResetTensor_ 为全 0
 */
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

/**
 * @brief 设置块大小参数
 * @param elementsPerBlock 每块元素数（512）
 * @param aivNum AIV 核总数
 * @param lastBlockNum 尾块元素数
 */
template<typename DataType>
__aicore__ inline void MTECommunication<DataType>::SetBlockSize(uint32_t elementsPerBlock, uint64_t aivNum, uint64_t lastBlockNum)
{
    xNumPerBlock_ = elementsPerBlock;
    aivNum_ = aivNum;
    tailXNums_ = lastBlockNum;
}

/**
 * @brief 计算最后一个 AIV 核 ID
 * @param totalAivCount AIV 核总数
 * 
 * 计算逻辑：
 * - round_ == 0：数据量很小（总块数 < 核数），只有前 tailBlockNums_ 个核各处理 1 块
 *   此时最后一个处理数据的核是 tailBlockNums_ - 1
 * - round_ > 0：数据量足够，所有核都处理数据
 *   此时最后一个核是 totalAivCount - 1
 * 
 * @example 
 *   情况1：totalBlockNums=2, aivNum=4
 *     round_=0, tailBlockNums_=2
 *     AIV0 处理 1 块，AIV1 处理 1 块，AIV2/3 不处理
 *     lastAivId_ = 1 (tailBlockNums_ - 1)
 *   
 *   情况2：totalBlockNums=10, aivNum=4
 *     round_=2, tailBlockNums_=2
 *     所有核都处理数据，lastAivId_ = 3 (totalAivCount - 1)
 */
template<typename DataType>
__aicore__ inline void MTECommunication<DataType>::ComputeTailAivId(uint64_t totalAivCount)
{
    if (round_ == 0) {
        lastAivId_ = tailBlockNums_ - 1;
    } else {
        lastAivId_ = totalAivCount - 1;
    }
}

/**
 * @brief 拷贝单个数据块：GM -> UB -> Win
 * @param curXOffset 当前块在输入数据中的偏移（元素数）
 * @param count 拷贝元素数
 */
template<typename DataType>
__aicore__ inline void MTECommunication<DataType>::CopyDataBlock(uint64_t curXOffset, uint32_t count)
{
    xTmpTensor_ = xQueue_.AllocTensor<DataType>();
    DataCopyExtParams dataCopyInParams{1, static_cast<uint32_t>(count * sizeof(DataType)), 0, 0, 0};
    DataCopyPadExtParams<DataType> dataPadParams{false, 0, 0, 0};
    DataCopyPad(xTmpTensor_, xGMTensor_[curXOffset], dataCopyInParams, dataPadParams);
    xQueue_.EnQue(xTmpTensor_);
    xTmpTensor_ = xQueue_.DeQue<DataType>();
    DataCopyExtParams dataCopyOutParams{1, static_cast<uint32_t>(count * sizeof(DataType)), 0, 0, 0};
    DataCopyPad(localWinXGMTensor_[curXOffset], xTmpTensor_, dataCopyOutParams);
    xQueue_.FreeTensor<DataType>(xTmpTensor_);
}

/**
 * @brief 将本地数据拷贝到 Win area
 * 
 * 遍历当前 AIV 核负责的所有数据块，将数据从 GM 拷贝到 Win area：
 * 1. 对于每个块，计算偏移和元素数
 * 2. 最后一个核的最后一个块可能不足一整块（尾块）
 * 3. 调用 CopyDataBlock 完成拷贝
 * 4. 最后 PipeBarrier 确保所有拷贝完成
 */
template<typename DataType>
__aicore__ inline void MTECommunication<DataType>::CopyDataToWin()
{
    for (uint64_t curBlock = 0; curBlock < assignedBlockNums_; ++curBlock) {
        uint64_t curXOffset = xOffset_ + curBlock * xNumPerBlock_;
        uint32_t copyBlockNum = xNumPerBlock_;
        if ((aivId_ == lastAivId_) && (curBlock == assignedBlockNums_ - 1)) {
            copyBlockNum = tailXNums_;
        }
        CopyDataBlock(curXOffset, copyBlockNum);
    }
    PipeBarrier<PIPE_ALL>();
}

/**
 * @brief 向所有 rank 写入状态标志
 * 
 * 对于每个 rank（包括自己）：
 * 1. 准备状态 tensor（从 stateResetTensor_ 拷贝，然后设置第一个元素为 1.0）
 * 2. 计算状态写入地址和偏移
 * 3. 写入状态
 * 
 * 状态区布局：
 * - 每个核的状态占 rankDim * FLOAT_ALIGN_NUM 个 float
 * - 当前核的状态偏移 = (aivId_ * rankDim + rankId) * FLOAT_ALIGN_NUM
 * - 写入自己的 rankId 对应的位置为 1.0
 * 
 * 状态写入机制：
 * - 每个 rank 向所有 rank（包括自己）的状态区写入"已就绪"标志
 * - 写入位置 = (aivId_ * rankDim + rankId) * FLOAT_ALIGN_NUM
 *   * aivId_：当前核 ID
 *   * rankId：当前 rank ID
 * - 其他 rank 在 ReadStatus 时读取自己的状态区，检查所有 rank 是否都已写入
 */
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

/**
 * @brief 等待所有 rank 的数据就绪
 * 
 * 轮询读取自己的状态区，检查所有 rank 是否都已写入标志：
 * 1. 从 Win area 读取状态区（rankDim * FLOAT_ALIGN_NUM 个 float）
 * 2. 使用 Sum 求和
 * 3. 如果和在 [rankDim - 0.5, rankDim + 0.5) 范围内，说明所有 rank 都准备好
 * 4. 清零状态区（写回 stateResetTensor_）
 * 
 * 状态读取与验证：
 * - 使用 Sum 聚合 + 范围判断，而非逐个元素检查
 * - 优势：
 *   1. 一次读取整个状态区，减少内存访问次数
 *   2. 单次 Sum 指令聚合所有状态，高效判断是否全部就绪
 *   3. 浮点容差 ±0.5 处理潜在的浮点精度问题
 * - 判断条件：flag ∈ [rankDim - 0.5, rankDim + 0.5)
 *   表示 rankDim 个状态都为 1.0
 */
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
 * @brief 获取 Win area 地址
 * @param rankId 目标 rank ID
 * @param offset 偏移量（字节）
 * @return Win area 地址
 */
template<typename DataType>
__aicore__ inline GM_ADDR MTECommunication<DataType>::GetWinAddrGm(uint32_t rankId, uint64_t offset)
{
    return (GM_ADDR)(hcclContext_->windowsIn[rankId] + offset);
}

/**
 * @brief 获取 Win area 数据区地址
 * @param rankId 目标 rank ID
 * @param winFlag Win 分区标志（0 或 1）
 * @return 数据区地址
 * 
 * winFlag == 0: 数据区在 STATE_WIN_SIZE (1MB) 之后（位于 windowsIn 内）
 * winFlag == 1: 数据区位于 windowsOut 区域（独立内存区域）
 */
template<typename DataType>
__aicore__ inline GM_ADDR MTECommunication<DataType>::GetWinDataAddrGm(uint32_t rankId, uint32_t winFlag)
{
    if (winFlag == 0U) {
        return GetWinAddrGm(rankId, STATE_WIN_SIZE);
    } else {
        return (GM_ADDR)(hcclContext_->windowsOut[rankId]);
    }
}

/**
 * @brief 获取 Win area 状态区地址
 * @param rankId 目标 rank ID
 * @param winFlag Win 分区标志（0 或 1）
 * @return 状态区地址
 * 
 * winFlag == 0: 状态区在开头（offset=0）
 * winFlag == 1: 状态区在 SINGLE_STATE_REGION_SIZE (462KB) 之后
 */
template<typename DataType>
__aicore__ inline GM_ADDR MTECommunication<DataType>::GetWinStatusAddrGm(uint32_t rankId, uint32_t winFlag)
{
    if (winFlag == 0U) {
        return GetWinAddrGm(rankId);
    } else {
        return GetWinAddrGm(rankId, SINGLE_STATE_REGION_SIZE);
    }
}

} // namespace AllGatherAbsMTECommImpl

#endif // MTE_COMM_H
