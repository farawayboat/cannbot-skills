#ifndef UTILS_H
#define UTILS_H

#include "tiling_data.h"
#include "kernel_operator.h"

namespace AbsAllGatherImpl {

using namespace AscendC;

__aicore__ inline uint64_t CeilDiv(uint64_t a, uint32_t b)
{
    if (b == 0) {
        return 0;
    }
    return (a + b - 1) / b;
};

__aicore__ inline uint64_t FloorAlign(uint64_t a, uint32_t b)
{
    uint64_t bTemp = static_cast<uint64_t>(b);
    return (bTemp == 0) ? a : (a / bTemp) * bTemp;
};

__aicore__ inline uint64_t MIN(uint64_t a, uint64_t b)
{
    return (a < b) ? a : b;
}

__aicore__ inline uint64_t BlockAlignMod(uint64_t a, uint32_t b)
{
    if (b == 0) {
        return 0;
    }
    uint64_t c = a % b;
    return c ? c : b;
}

template<AscendC::HardEvent event>
__aicore__ inline void SyncFunc()
{
    AscendC::TEventID eventID = GetTPipePtr()->FetchEventID<event>();
    AscendC::SetFlag<event>(eventID);
    AscendC::WaitFlag<event>(eventID);
}

} // namespace AbsAllGatherImpl

#endif // UTILS_H
