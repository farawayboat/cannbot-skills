#ifndef UTILS_H
#define UTILS_H

#include "tiling_data.h"
#include "kernel_operator.h"

namespace AllGatherAbsImpl {

using namespace AscendC;

/**
 * @brief 向上取整除法
 * @param a 被除数
 * @param b 除数
 * @return ceil(a / b)
 * @note 用于计算需要多少个块来容纳数据
 */
__aicore__ inline uint64_t CeilDiv(uint64_t a, uint32_t b)
{
    if (b == 0) {
        return 0;
    }
    return (a + b - 1) / b;
};

/**
 * @brief 向上对齐到 b 的倍数
 * @param a 原始值
 * @param b 对齐基数
 * @return 对齐后的值（>= a，且是 b 的倍数）
 * @note 用于地址对齐，确保满足硬件要求（如32字节对齐）
 */
__aicore__ inline uint64_t CeilAlign(uint64_t a, uint32_t b)
{
    uint64_t bTemp = static_cast<uint64_t>(b);
    return (bTemp == 0) ? a : CeilDiv(a, bTemp) * bTemp;
};

/**
 * @brief 向下对齐到 b 的倍数
 * @param a 原始值
 * @param b 对齐基数
 * @return 对齐后的值（<= a，且是 b 的倍数）
 * @note 用于 UB 空间分配，确保对齐且不越界
 */
__aicore__ inline uint64_t FloorAlign(uint64_t a, uint32_t b)
{
    uint64_t bTemp = static_cast<uint64_t>(b);
    return (bTemp == 0) ? a : (a / bTemp) * bTemp;
};

/**
 * @brief 取最小值
 * @param a 第一个值
 * @param b 第二个值
 * @return 较小的值
 */
__aicore__ inline uint64_t MIN(uint64_t a, uint64_t b)
{
    return (a < b) ? a : b;
}

/**
 * @brief 计算最后一个块的实际元素数（处理非整除情况）
 * @param a 总元素数
 * @param b 每个块的元素数
 * @return 最后一个块的元素数
 * @note 如果 a % b == 0，返回 b（满块）；否则返回 a % b（尾块）
 * @example 
 *   BlockAlignMod(1024, 512) = 512  (刚好2个满块)
 *   BlockAlignMod(1000, 512) = 488  (1个满块 + 1个尾块488元素)
 *   BlockAlignMod(512, 512) = 512   (1个满块)
 */
__aicore__ inline uint64_t BlockAlignMod(uint64_t a, uint32_t b)
{
    if (b == 0) {
        return 0;
    }
    uint64_t c = a % b;
    return c ? c : b;
}

/**
 * @brief 硬件事件同步函数模板
 * @tparam event 硬件事件类型（如 MTE2_S, S_MTE3, MTE2_V, V_S 等）
 * @note 实现 SetFlag + WaitFlag 的标准同步模式
 * 
 * 常用事件类型：
 * - MTE2_S: MTE搬运到UB后，通知Scalar可读
 * - S_MTE3: Scalar准备好数据后，通知MTE可搬运
 * - MTE2_V: MTE搬运到UB后，通知Vector可计算
 * - V_S: Vector计算完成后，通知Scalar可读
 */
template<AscendC::HardEvent event>
__aicore__ inline void SyncFunc()
{
    AscendC::TEventID eventID = GetTPipePtr()->FetchEventID<event>();
    AscendC::SetFlag<event>(eventID);
    AscendC::WaitFlag<event>(eventID);
}

} // namespace AllGatherAbsImpl

#endif // UTILS_H