/*!
 * \file add_rms_norm_arch32.cpp
 * \brief AddRmsNormCustom kernel entry (arch32 / Ascend910B)
 *
 * Template parameters (matching add_rms_norm_tiling_key.h):
 *   - D_T_X: data type (half / bfloat16_t / float)
 *   - NEED_CHUNK: whether hidden_size needs chunked processing (false/true)
 */

#include "arch32/add_rms_norm.h"

template <typename D_T_X, int NEED_CHUNK>
__global__ __aicore__ void add_rms_norm_custom(
    GM_ADDR x1, GM_ADDR x2, GM_ADDR gamma,
    GM_ADDR y, GM_ADDR rstd, GM_ADDR x_out,
    GM_ADDR workspace, GM_ADDR tiling)
{
    REGISTER_TILING_DEFAULT(AddRmsNormTilingData);
    GET_TILING_DATA_WITH_STRUCT(AddRmsNormTilingData, tilingData, tiling);

    NsAddRmsNorm::KernelAddRmsNorm<D_T_X, NEED_CHUNK> op;
    op.Init(x1, x2, gamma, y, rstd, x_out, tilingData);
    op.Process();
}
