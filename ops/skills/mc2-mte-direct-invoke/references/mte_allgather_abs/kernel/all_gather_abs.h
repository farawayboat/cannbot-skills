#ifndef ALL_GATHER_ABS_KERNEL_H
#define ALL_GATHER_ABS_KERNEL_H

#include "utils.h"
#include "mte_comm.h"
#include "basic_api/kernel_basic_intf.h"

namespace AllGatherAbsImpl {

using namespace AscendC;
using namespace AllGatherAbsMTECommImpl;

/**
 * @brief AllGather + Abs 算子类
 * 
 * 功能：从所有 rank 收集数据（AllGather），然后取绝对值（Abs）
 * 
 * 算法流程：
 * 1. CopyDataToWin：每个 rank 将自己的数据写入 Win area
 * 2. WriteStatusToWin：通知所有 rank 数据就绪
 * 3. ReadStatus：等待所有 rank 数据就绪
 * 4. ExecuteAllGatherAbs：从 Win area 读取所有 rank 数据，计算 Abs，写入输出
 * 
 * 多核并行：
 * - 数据按块切分，每个 AIV 核处理若干块
 * - 核间通过 Win area 状态区同步
 * 
 * 输出布局：
 * y[0, perRankLen)：               abs(rank0 的数据)
 * y[perRankLen, 2*perRankLen)：    abs(rank1 的数据)
 * y[2*perRankLen, 3*perRankLen)：  abs(rank2 的数据)
 * ...
 */
template<typename DataType>
class AllGatherAbsOp {
public:
    __aicore__ inline AllGatherAbsOp() {};
    __aicore__ inline void Init(GM_ADDR x, GM_ADDR y, GM_ADDR mc2Context, GM_ADDR tilingGM, TPipe *tPipe);
    __aicore__ inline void Process();

private:
    __aicore__ inline void ExecuteAllGatherAbs();

    // ========== 数据规模参数 ==========
    uint64_t xSize_{0};              // 每个 rank 的数据大小（字节）
    uint64_t xNums_{0};              // 每个 rank 的元素数
    uint64_t totalLen_{0};           // 总元素数（所有 rank）
    uint64_t totalWinSize_{0};       // Win area 总大小
    uint64_t tailXNums_{0};          // 尾块元素数（最后一块可能不满）
    uint32_t totalBlockNums_{0};     // 总块数
    uint32_t rankDim_{0};            // rank 数量

    // ========== 数据结构与对象 ==========
    __gm__ AllGatherAbsTilingData* tilingDataOut_;  // Tiling 数据（GM）
    MTECommunication<DataType> mteComm_;             // MTE Win area 通信对象

    // ========== Tensor 对象 ==========
    GlobalTensor<DataType> remoteWinXTensor_;  // 远程 Win area tensor（用于读取其他 rank 数据）

    // ========== UB 队列 ==========
    TQue<QuePosition::VECIN, 1> xInQueue_;     // 输入数据队列（存储从 Win area 读入的数据）
    TQue<QuePosition::VECOUT, 1> absOutQueue_; // Abs 输出队列（存储 Abs 计算结果）
};

/**
 * @brief 初始化算子
 * 
 * 初始化流程：
 * 1. 初始化 HCCL 上下文（获取 rankId, rankDim, Win area 地址）
 * 2. 从 Tiling 数据获取参数：perRankLen, aivNum, totalWinSize
 * 3. 计算数据规模：xNums, xSize, totalLen, totalBlockNums, tailXNums
 * 4. 计算多核切分参数：round, tailBlockNums, lastAivId
 * 5. 初始化 UB 缓冲区：xInQueue, absOutQueue
 * 6. 初始化 MTE 通信对象
 * 
 * 多核切分示例：
 * 假设 totalBlockNums=10, aivNum=4
 * - round = 10 / 4 = 2（每个核至少处理 2 块）
 * - tailBlockNums = 10 % 4 = 2（前 2 个核各多处理 1 块）
 * - AIV0: 3 块（round + 1）
 * - AIV1: 3 块（round + 1）
 * - AIV2: 2 块（round）
 * - AIV3: 2 块（round）
 * 
 * @param x 输入数据 GM 地址
 * @param y 输出数据 GM 地址
 * @param mc2Context HCCL 上下文地址（HcclA5OpResParam）
 * @param tilingGM Tiling 数据地址
 * @param tPipe TPipe 指针
 */
template<typename DataType>
__aicore__ inline void AllGatherAbsOp<DataType>::Init(GM_ADDR x, GM_ADDR y, GM_ADDR mc2Context, GM_ADDR tilingGM, TPipe *tPipe)
{
    // 步骤 1: 初始化 HCCL 上下文
    // 获取 rankId, rankDim, windowsIn, windowsOut 等信息
    mteComm_.InitHcclContextByAddr(mc2Context);
    tilingDataOut_ = (__gm__ AllGatherAbsTilingData*)tilingGM;

    // 步骤 2: 获取 Tiling 参数
    auto&& tInfo = tilingDataOut_->tilingInfo;
    xNums_ = tInfo.perRankLen;                    // 每个 rank 的元素数
    xSize_ = xNums_ * sizeof(DataType);           // 每个 rank 的字节数
    totalLen_ = xNums_ * mteComm_.hcclContext_->rankDim;  // 总元素数 = 每rank元素数 * rank数
    totalWinSize_ = tInfo.totalWinSize;           // Win area 大小（MB）
    rankDim_ = mteComm_.hcclContext_->rankDim;
    
    // 步骤 3: 计算分块大小（动态计算，基于 UB 容量）
    // 分块大小由 mteComm_.xNumPerBlock_ 动态计算（参考 gm_ub_gm_copy.h）：
    // - 经验最优上限：MAX_PER_BLOCK_NUM = 15KB = 15360 元素
    // - 实际分块大小基于 UB 容量动态计算（策略 1）
    // - 预期每块约 24KB（12272 个 FP16 元素）
    //
    // 这是多核切分的基本单位：
    // - 数据按 xNumPerBlock_ 个元素切分成多个块
    // - 每个 AIV 核负责处理若干个块
    // - UB 缓冲区大小也以此为基准
    mteComm_.ComputeBlockParams();  // 计算 xNumPerBlock_
    
    // 步骤 4: 计算尾块元素数（使用动态计算的 xNumPerBlock_）
    tailXNums_ = BlockAlignMod(xNums_, mteComm_.xNumPerBlock_);
    
    // 步骤 5: 计算总块数
    totalBlockNums_ = CeilDiv(xSize_, mteComm_.xNumPerBlock_ * sizeof(DataType));
    
    // 步骤 6: 计算多核切分参数
    mteComm_.round_ = totalBlockNums_ / tInfo.aivNum;
    mteComm_.tailBlockNums_ = totalBlockNums_ % tInfo.aivNum;
    mteComm_.ComputeTailAivId(tInfo.aivNum);  // 计算最后一个核的 ID
    mteComm_.tailXNums_ = tailXNums_;  // 传递尾块大小

    // 步骤 7: 初始化 UB 缓冲区
    tPipe->Reset();  // 清空 pipe 的所有队列和事件
    // xInQueue: 输入队列，双缓冲，大小由 xNumPerBlock_ 决定
    tPipe->InitBuffer(xInQueue_, 2U, mteComm_.xNumPerBlock_ * sizeof(DataType));
    // absOutQueue: Abs 输出队列，双缓冲
    tPipe->InitBuffer(absOutQueue_, 2U, mteComm_.xNumPerBlock_ * sizeof(DataType));

    // 步骤 8: 初始化 MTE 通信对象
    mteComm_.SetBlockSize(mteComm_.xNumPerBlock_, tInfo.aivNum, tailXNums_);  // 设置块大小
    mteComm_.InitParams();           // 计算当前核的 xOffset, assignedBlockNums
    mteComm_.InitBuffer(tPipe);      // 初始化状态缓冲区
    mteComm_.InitGMTensor(x, y, xSize_, totalWinSize_);  // 初始化 GM tensor
}

/**
 * @brief 执行 AllGather + Abs 计算
 * 
 * 核心计算流程：
 * 1. ReadStatus：等待所有 rank 数据就绪
 * 2. 遍历当前核负责的所有数据块
 * 3. 对于每个块，遍历所有 rank（错序读取避免热点）：
 *    a. 从远程 Win area 读取数据
 *    b. 计算 Abs
 *    c. 写入输出对应位置
 * 
 * 错序读取：
 * remoteRankId = (rankId + i) % rankDim
 * - 遍历顺序：rankId, (rankId+1)%rankDim, (rankId+2)%rankDim, ...
 * - 避免所有 rank 同时访问同一个远程 rank 造成热点
 * 
 * 输出布局：
 * y[remoteRankId * xNums_ + curOffset] = abs(远程 rank 的数据)
 * - 每个远程 rank 的数据在输出中占一个独立的区间
 * - 例如：rank0 的数据写入 y[0, perRankLen)，rank1 的数据写入 y[perRankLen, 2*perRankLen)
 */
template<typename DataType>
__aicore__ inline void AllGatherAbsOp<DataType>::ExecuteAllGatherAbs()
{
    // 步骤 1: 等待所有 rank 数据就绪
    // 轮询读取自己的状态区，直到所有 rank 都写入标志
    mteComm_.ReadStatus();

    // 步骤 2: 遍历当前核负责的所有数据块
    for (uint64_t curBlock = 0; curBlock < mteComm_.assignedBlockNums_; ++curBlock) {
        // 当前块在数据中的偏移（元素数）
        // xOffset_: 当前核处理的数据起始偏移
        // curBlock * xNumPerBlock_: 当前块在当前核负责范围内的偏移
        uint64_t curXOffset = mteComm_.xOffset_ + curBlock * mteComm_.xNumPerBlock_;
        
        // 当前块的元素数
        // 最后一个核的最后一个块可能是尾块
        uint32_t copyBlockNum = mteComm_.xNumPerBlock_;
        if ((mteComm_.aivId_ == mteComm_.lastAivId_) && (curBlock == mteComm_.assignedBlockNums_ - 1)) {
            copyBlockNum = tailXNums_;
        }

        // 步骤 3: 遍历所有 rank（错序读取）
        for (uint32_t i = 0; i < mteComm_.hcclContext_->rankDim; ++i) {
            // 计算远程 rank ID（错序）
            // 例如：rankId=0, rankDim=4
            //   i=0: remoteRankId=0
            //   i=1: remoteRankId=1
            //   i=2: remoteRankId=2
            //   i=3: remoteRankId=3
            // 例如：rankId=2, rankDim=4
            //   i=0: remoteRankId=2
            //   i=1: remoteRankId=3
            //   i=2: remoteRankId=0
            //   i=3: remoteRankId=1
            uint32_t remoteRankId = (mteComm_.hcclContext_->rankId + i) % mteComm_.hcclContext_->rankDim;
            
            // 获取远程 Win area 数据区地址
            // winBufferFlags_: 当前使用的分区（0 或 1）
            GM_ADDR remoteDataSpaceGm = mteComm_.GetWinDataAddrGm(remoteRankId, mteComm_.winBufferFlags_);
            remoteWinXTensor_.SetGlobalBuffer((__gm__ DataType*)remoteDataSpaceGm);

            // 读取偏移 = 当前块偏移
            // 因为每个 rank 的数据在 Win area 中都是独立存储的（从偏移 0 开始）
            uint64_t readOffset = curXOffset;

            // ========== MTE 读：从远程 Win area 读取数据到 UB ==========
            LocalTensor<DataType> xTmp = xInQueue_.AllocTensor<DataType>();
            DataCopyExtParams copyInParams{1, static_cast<uint32_t>(copyBlockNum * sizeof(DataType)), 0, 0, 0};
            DataCopyPadExtParams<DataType> padInParams{false, 0, 0, 0};
            DataCopyPad(xTmp, remoteWinXTensor_[readOffset], copyInParams, padInParams);
            xInQueue_.EnQue(xTmp);
            xTmp = xInQueue_.DeQue<DataType>();

            // ========== AIV 计算：Abs ==========
            LocalTensor<DataType> absOut = absOutQueue_.AllocTensor<DataType>();
            Abs(absOut, xTmp, copyBlockNum);
            absOutQueue_.EnQue(absOut);
            absOut = absOutQueue_.DeQue<DataType>();

            // ========== MTE 写：写入输出 GM ==========
            // 输出偏移 = remoteRankId * xNums_ + 当前块偏移
            // - remoteRankId * xNums_: 远程 rank 的数据在输出中的起始位置
            // - xOffset_ + curBlock * xNumPerBlock_: 当前块偏移
            uint64_t outOffset = remoteRankId * xNums_ + mteComm_.xOffset_ + curBlock * mteComm_.xNumPerBlock_;
            DataCopyExtParams copyOutParams{1, static_cast<uint32_t>(copyBlockNum * sizeof(DataType)), 0, 0, 0};
            DataCopyPad(mteComm_.outputTensor_[outOffset], absOut, copyOutParams);
            
            // 释放 tensor
            absOutQueue_.FreeTensor(absOut);
            xInQueue_.FreeTensor(xTmp);
        }
    }
}

/**
 * @brief 算子处理入口
 * 
 * 完整流程：
 * 1. AIC 核直接返回（只在 AIV 核执行）
 * 2. CopyDataToWin：将本地数据写入 Win area
 * 3. WriteStatusToWin：通知所有 rank 数据就绪
 * 4. ExecuteAllGatherAbs：执行 AllGather + Abs 计算
 * 
 * 为什么 AIC 核不执行？
 * - AIC（AI Core）主要用于 Cube 矩阵计算
 * - AIV（AI Vector Core）用于矢量计算
 * - 本算子只做 Abs（矢量计算），所以只在 AIV 执行
 */
template<typename DataType>
__aicore__ inline void AllGatherAbsOp<DataType>::Process()
{
    // AIC 核不执行
    if ASCEND_IS_AIC {
        return;
    }

    // 步骤 1: 将本地数据写入 Win area
    // 每个核将自己负责的数据块从 GM 拷贝到 Win area
    mteComm_.CopyDataToWin();
    
    // 步骤 2: 通知所有 rank 数据就绪
    // 向每个 rank 的状态区写入标志位 "1"
    mteComm_.WriteStatusToWin();
    
    // 步骤 3: 执行 AllGather + Abs
    // 等待所有 rank 数据就绪后，从 Win area 读取数据并计算
    ExecuteAllGatherAbs();
}

} // namespace AllGatherAbsImpl

#endif // ALL_GATHER_ABS_KERNEL_H
