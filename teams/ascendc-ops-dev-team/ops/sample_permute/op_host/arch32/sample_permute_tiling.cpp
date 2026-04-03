/*!
 * \file sample_permute_tiling.cpp
 * \brief SamplePermuteCustom tiling implementation (arch32 / Ascend910B)
 */

#include "register/op_def_registry.h"
#include "op_common/log/log.h"
#include "op_common/op_host/util/math_util.h"
#include "op_common/op_host/util/platform_util.h"
#include "../../op_kernel/arch32/sample_permute_tiling_data.h"
#include "../../op_kernel/arch32/sample_permute_tiling_key.h"

namespace optiling {

using Ops::Base::CeilDiv;
using Ops::Base::CeilAlign;

constexpr uint32_t WS_SYS_SIZE = 0U;

static ge::graphStatus GetPlatformInfo(gert::TilingContext* context, uint64_t& ubSize, int64_t& coreNum)
{
    fe::PlatFormInfos* platformInfoPtr = context->GetPlatformInfo();
    OP_CHECK_NULL_WITH_CONTEXT(context, platformInfoPtr);
    auto ascendcPlatform = platform_ascendc::PlatformAscendC(platformInfoPtr);
    coreNum = ascendcPlatform.GetCoreNumAiv();
    if (coreNum == 0) {
        coreNum = ascendcPlatform.GetCoreNum();
    }
    if (coreNum == 0) {
        // Fallback for Ascend910B: 20 AIV cores
        coreNum = 20;
        OP_LOGW(context, "GetCoreNum returned 0, using default %ld for Ascend910B", coreNum);
    }
    ascendcPlatform.GetCoreMemSize(platform_ascendc::CoreMemType::UB, ubSize);
    if (ubSize == 0) {
        // Fallback: Ascend910B UB size is 192KB (196608 bytes)
        ubSize = 196608;
        OP_LOGW(context, "GetCoreMemSize returned 0, using default %lu for Ascend910B", ubSize);
    }
    return ge::GRAPH_SUCCESS;
}

// Calculate total buffer size needed per column for full-load mode.
// Buffers: inputBuf(T) + fp32Buf(float) + halfBuf(half) + uint8Buf(uint8)
// Note: Ascend910B requires fp32->half->uint8 cast chain
static int64_t CalcTotalBufferSize(int64_t mAligned, ge::DataType dtype)
{
    int64_t typeSize = (dtype == ge::DT_FLOAT) ? 4 : 2;
    int64_t halfAligned = ((mAligned + 15) / 16) * 16;  // half: 2 bytes, 16 elems = 32 bytes
    int64_t uint8Aligned = ((mAligned + 31) / 32) * 32;
    // inputBuf(T) + fp32Buf(float) + halfBuf(half) + uint8Buf(uint8)
    int64_t bufferSize = mAligned * typeSize + mAligned * 4 + halfAligned * 2 + uint8Aligned;
    return bufferSize;
}

static ge::graphStatus GetWorkspaceSize(gert::TilingContext* context)
{
    size_t* currentWorkspace = context->GetWorkspaceSizes(1);
    OP_CHECK_NULL_WITH_CONTEXT(context, currentWorkspace);
    currentWorkspace[0] = WS_SYS_SIZE;
    return ge::GRAPH_SUCCESS;
}

static ge::graphStatus SamplePermuteCustomTilingFunc(gert::TilingContext* context)
{
    // 1. Get platform info
    uint64_t ubSize;
    int64_t coreNum;
    OP_CHECK_IF(
        GetPlatformInfo(context, ubSize, coreNum) != ge::GRAPH_SUCCESS,
        OP_LOGE(context, "GetPlatformInfo error"),
        return ge::GRAPH_FAILED);

    // 2. Get input info
    auto inputDesc = context->GetInputDesc(0);
    OP_CHECK_NULL_WITH_CONTEXT(context, inputDesc);
    ge::DataType dtype = inputDesc->GetDataType();

    auto inputShapePtr = context->GetInputShape(0);
    OP_CHECK_NULL_WITH_CONTEXT(context, inputShapePtr);
    auto inputShape = inputShapePtr->GetStorageShape();
    int64_t ndim = inputShape.GetDimNum();
    OP_CHECK_IF(ndim != 2, OP_LOGE(context, "input must be 2D"), return ge::GRAPH_FAILED);

    int64_t m = inputShape.GetDim(0);
    int64_t n = inputShape.GetDim(1);

    // 3. Calculate UB tiling
    int64_t typeSize = (dtype == ge::DT_FLOAT) ? 4 : 2;
    int64_t alignElements = 32 / typeSize;  // 32-byte alignment
    int64_t mAligned = CeilAlign(m, alignElements);

    int64_t bufferTotal = CalcTotalBufferSize(mAligned, dtype);
    // Safety margin for TPipe overhead and per-buffer alignment
    constexpr int64_t UB_SAFETY_MARGIN = 2048;
    bool needChunk = (bufferTotal + UB_SAFETY_MARGIN > static_cast<int64_t>(ubSize));

    int64_t chunkSize, chunkNum, tailChunkSize;
    if (!needChunk) {
        chunkSize = m;
        chunkNum = 1;
        tailChunkSize = m;
    } else {
        // Calculate max elements per chunk that fit in UB
        int64_t bytesPerElement = typeSize + 4 + 1;  // inputBuf(T) + fp32Buf(float) + uint8Buf(uint8)
        int64_t available = static_cast<int64_t>(ubSize) - UB_SAFETY_MARGIN;
        int64_t maxElements = available / bytesPerElement;
        chunkSize = (maxElements / alignElements) * alignElements;  // align down
        OP_CHECK_IF(chunkSize <= 0, OP_LOGE(context, "UB too small for even one chunk"), return ge::GRAPH_FAILED);
        chunkNum = CeilDiv(m, chunkSize);
        tailChunkSize = m - (chunkNum - 1) * chunkSize;
    }

    // 4. Multi-core tiling (by output rows = n)
    int64_t rowsPerCore = CeilDiv(n, coreNum);
    int64_t usedCoreNum = CeilDiv(n, rowsPerCore);
    int64_t tailRows = n - (usedCoreNum - 1) * rowsPerCore;

    // 5. Fill TilingData
    auto tiling = context->GetTilingData<SamplePermuteTilingData>();
    OP_CHECK_NULL_WITH_CONTEXT(context, tiling);
    OP_CHECK_IF(
        memset_s(tiling, sizeof(SamplePermuteTilingData), 0, sizeof(SamplePermuteTilingData)) != EOK,
        OP_LOGE(context, "set tiling data error"), return ge::GRAPH_FAILED);

    tiling->m = m;
    tiling->n = n;
    tiling->rowsPerCore = rowsPerCore;
    tiling->tailRows = tailRows;
    tiling->chunkSize = chunkSize;
    tiling->chunkNum = chunkNum;
    tiling->tailChunkSize = tailChunkSize;

    context->SetBlockDim(usedCoreNum);

    // 6. Set TilingKey
    uint32_t dTypeX = static_cast<uint32_t>(dtype);
    uint32_t needChunkVal = needChunk ? 1 : 0;
    ASCENDC_TPL_SEL_PARAM(context, dTypeX, needChunkVal);

    // 7. Workspace
    OP_CHECK_IF(
        GetWorkspaceSize(context) != ge::GRAPH_SUCCESS,
        OP_LOGE(context, "GetWorkspaceSize error"),
        return ge::GRAPH_FAILED);

    return ge::GRAPH_SUCCESS;
}

static ge::graphStatus TilingParseForSamplePermuteCustom([[maybe_unused]] gert::TilingParseContext* context)
{
    return ge::GRAPH_SUCCESS;
}

struct SamplePermuteCustomCompileInfo {};

IMPL_OP_OPTILING(SamplePermuteCustom).Tiling(SamplePermuteCustomTilingFunc).TilingParse<SamplePermuteCustomCompileInfo>(TilingParseForSamplePermuteCustom);

} // namespace optiling
