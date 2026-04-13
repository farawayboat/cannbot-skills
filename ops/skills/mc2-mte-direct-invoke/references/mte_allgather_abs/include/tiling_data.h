#ifndef TILING_DATA_H
#define TILING_DATA_H

#include <stdint.h>
#include <kernel_tiling/kernel_tiling.h>

namespace AllGatherAbsImpl {

constexpr static int64_t MAX_RANK_NUM = 64;

/**
 * @brief HCCL A5 通信参数结构体（由 HcclAllocComResourceByTiling 填充）
 * 
 * 该结构体包含了 MTE Win Area 通信所需的所有资源信息：
 * - workSpace: 工作空间地址（通用）
 * - workSpaceSize: 工作空间大小
 * - rankId: 当前 rank 的 ID（0 ~ rankDim-1）
 * - rankDim: 总 rank 数量（通信组大小）
 * - winSize: Win area 总大小
 * - windowsIn[rankDim]: 所有 rank 的输入 Win area 地址数组
 *   * windowsIn[i] 指向 rank i 的输入 Win area
 *   * 当前 rank 可通过该地址读取其他 rank 的数据
 * - windowsOut[rankDim]: 所有 rank 的输出 Win area 地址数组
 *   * windowsOut[i] 指向 rank i 的输出 Win area
 *   * 当前 rank 可向该地址写入数据供其他 rank 读取
 * 
 * Win Area 双缓冲机制：
 * - 0分区（windowsIn）：状态区在 [0, 462KB)，数据区在 [1MB, 1MB+数据大小)
 * - 1分区（windowsOut）：数据区在 [0, 数据大小)（独立内存区域）
 * - 状态区1在 windowsIn 的 [462KB, 924KB)
 * - 通过 winBufferFlags_ 切换分区（0 或 1）
 */
struct HcclA5OpResParam {
    uint64_t workSpace;
    uint64_t workSpaceSize;
    uint32_t rankId;
    uint32_t rankDim;
    uint64_t winSize;
    uint64_t windowsIn[MAX_RANK_NUM];
    uint64_t windowsOut[MAX_RANK_NUM];
    uint64_t xnAddr;
    uint64_t ckeAddr;
    uint64_t msAddr;
    uint64_t msSize;
};

/**
 * @brief AllGather + Abs 算子的 Tiling 信息
 * 
 * 由 Host 端填充，传递给 Kernel 端使用：
 * - perRankLen: 每个 rank 的数据长度（元素个数，不是字节数）
 *   * 例：总数据量 4096，4个rank，则 perRankLen = 1024
 * - aivNum: 使用的 AIV 核数量
 *   * 决定多核切分的粒度
 * - totalWinSize: Win area 总大小（单位：MB）
 *   * 来自 HCCL 配置的 hcclBufferSize
 */
struct AllGatherAbsTilingInfo {
    uint64_t perRankLen;
    uint64_t aivNum;
    uint64_t totalWinSize;
};

/**
 * @brief AllGather + Abs 完整 Tiling 数据结构
 * 
 * 包含三部分：
 * 1. mc2InitTiling: HCCL 初始化 Tiling（由 Mc2CcTilingConfig.GetTiling 填充）
 * 2. mc2CcTiling: HCCL 通信计算 Tiling（由 Mc2CcTilingConfig.GetTiling 填充）
 * 3. tilingInfo: 算子特定的 Tiling 信息
 * 
 * Host 端创建流程：
 * 1. Mc2CcTilingConfig config(hcomName, 6, "AlltoAll=level0:fullmesh;...");
 * 2. config.SetCommEngine(3);  // 使用 MTE 引擎
 * 3. config.GetTiling(tilingData->mc2InitTiling);
 * 4. config.GetTiling(tilingData->mc2CcTiling);
 * 5. HcclAllocComResourceByTiling(..., &mc2Context);  // 填充 HcclA5OpResParam
 */
struct AllGatherAbsTilingData {
    Mc2InitTiling mc2InitTiling;
    Mc2CcTiling mc2CcTiling;
    AllGatherAbsTilingInfo tilingInfo;
};

} // namespace AllGatherAbsImpl

#endif // TILING_DATA_H
