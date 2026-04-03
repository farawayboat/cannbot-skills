/*!
 * \file sample_permute_arch32.cpp
 * \brief SamplePermuteCustom kernel entry (arch32 / Ascend910B)
 *
 * Template parameters (matching sample_permute_tiling_key.h):
 *   - D_T_X: data type (float / bfloat16_t)
 *   - NEED_CHUNK: whether m-direction needs chunked processing (0/1)
 */

#include "arch32/sample_permute.h"

template <typename D_T_X, int NEED_CHUNK>
__global__ __aicore__ void sample_permute_custom(
    GM_ADDR x, GM_ADDR y,
    GM_ADDR workspace, GM_ADDR tiling)
{
    REGISTER_TILING_DEFAULT(SamplePermuteTilingData);
    GET_TILING_DATA_WITH_STRUCT(SamplePermuteTilingData, tilingData, tiling);

    NsSamplePermute::KernelSamplePermute<D_T_X, NEED_CHUNK> op;
    op.Init(x, y, tilingData);
    op.Process();
}
