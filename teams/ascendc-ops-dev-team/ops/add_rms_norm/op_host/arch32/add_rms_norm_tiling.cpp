/*!
 * \file add_rms_norm_tiling.cpp
 * \brief AddRmsNormCustom tiling implementation (arch32 / Ascend910B)
 */

#include "register/op_def_registry.h"
#include "op_common/log/log.h"
#include "op_common/op_host/util/math_util.h"
#include "op_common/op_host/util/platform_util.h"
#include "../../op_kernel/arch32/add_rms_norm_tiling_data.h"
#include "../../op_kernel/arch32/add_rms_norm_tiling_key.h"

namespace optiling {

using Ops::Base::CeilDiv;
using Ops::Base::CeilAlign;

constexpr uint32_t WS_SYS_SIZE = 0U;
// ReduceSum work buffer minimum size.
// Must be large enough for internal tree reduction: at least CeilDiv(count, 8) * 4 bytes
// for the first pass, plus space for subsequent passes. 8192 bytes supports up to
// count=16384 elements safely.
constexpr int64_t REDUCE_TMP_MIN_SIZE = 8192;

static ge::graphStatus GetPlatformInfo(gert::TilingContext* context, uint64_t& ubSize, int64_t& coreNum)
{
    fe::PlatFormInfos* platformInfoPtr = context->GetPlatformInfo();
    OP_CHECK_NULL_WITH_CONTEXT(context, platformInfoPtr);
    auto ascendcPlatform = platform_ascendc::PlatformAscendC(platformInfoPtr);
    coreNum = ascendcPlatform.GetCoreNumAiv();
    if (coreNum == 0) {
        // Fallback: try GetCoreNum() which returns total AI cores
        coreNum = ascendcPlatform.GetCoreNum();
    }
    if (coreNum == 0) {
        // Fallback for CANN environments where platform info is not fully initialized
        // for custom vendor operators. Ascend910B has 20 AIV cores.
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

// Calculate total buffer size needed for full-load mode.
// Must match actual simultaneous buffer allocation in the kernel (no reuse assumed).
// Buffers: x1Buf(T), x2Buf(T), xFp32Buf(float), squareBuf(float),
//          gammaBuf(T), [gammaFp32Buf(float) if needCast], reduceTmpBuf,
//          yBuf(T), xOutBuf(T)
static int64_t CalcTotalBufferSize(int64_t hiddenAligned, ge::DataType dtype)
{
    int64_t typeSize = (dtype == ge::DT_FLOAT) ? 4 : 2;
    if (dtype == ge::DT_FLOAT) {
        // fp32: no Cast needed, no gammaFp32Buf
        // x1Buf + x2Buf + xFp32Buf + squareBuf + gammaBuf + yBuf + xOutBuf + reduceTmp
        int64_t bufferSize = hiddenAligned * 4 * 7; // 7 float buffers
        bufferSize += REDUCE_TMP_MIN_SIZE;
        return bufferSize;
    }

    // fp16/bf16: all buffers allocated simultaneously (no reuse in current kernel)
    int64_t bufferSize = 0;
    bufferSize += hiddenAligned * typeSize * 5;   // x1Buf + x2Buf + gammaBuf + yBuf + xOutBuf
    bufferSize += hiddenAligned * 4 * 3;          // xFp32Buf + squareBuf + gammaFp32Buf (all float)
    bufferSize += REDUCE_TMP_MIN_SIZE;            // reduceTmp
    return bufferSize;
}

// Calculate max chunk size that fits in UB
static int64_t CalcMaxChunkSize(uint64_t ubSize, ge::DataType dtype, int64_t alignElements)
{
    int64_t typeSize = (dtype == ge::DT_FLOAT) ? 4 : 2;
    int64_t available = static_cast<int64_t>(ubSize) - REDUCE_TMP_MIN_SIZE - 32;

    int64_t bytesPerElement;
    if (dtype == ge::DT_FLOAT) {
        bytesPerElement = 4 * 4; // 4 float buffers
    } else {
        // xFp32Buf(4) + gammaBuf(typeSize) + reusable(4) + x1+x2(typeSize*2)
        bytesPerElement = 4 + typeSize + 4 + typeSize * 2;
    }

    int64_t maxElements = available / bytesPerElement;
    // Align down to alignment boundary
    maxElements = (maxElements / alignElements) * alignElements;
    return maxElements;
}

static ge::graphStatus GetWorkspaceSize(gert::TilingContext* context)
{
    size_t* currentWorkspace = context->GetWorkspaceSizes(1);
    OP_CHECK_NULL_WITH_CONTEXT(context, currentWorkspace);
    currentWorkspace[0] = WS_SYS_SIZE;
    return ge::GRAPH_SUCCESS;
}

static ge::graphStatus AddRmsNormCustomTilingFunc(gert::TilingContext* context)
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
    OP_CHECK_IF(ndim < 1, OP_LOGE(context, "input must be at least 1D"), return ge::GRAPH_FAILED);

    int64_t hiddenSize = inputShape.GetDim(ndim - 1);
    int64_t totalRows = inputShape.GetShapeSize() / hiddenSize;

    // 3. Get epsilon attribute
    const float* epsilonPtr = context->GetAttrs()->GetFloat(0);
    OP_CHECK_NULL_WITH_CONTEXT(context, epsilonPtr);
    float epsilon = *epsilonPtr;

    // 4. Calculate UB tiling
    int64_t typeSize = (dtype == ge::DT_FLOAT) ? 4 : 2;
    int64_t alignElements = 32 / typeSize;  // 32-byte alignment
    int64_t hiddenAligned = CeilAlign(hiddenSize, alignElements);

    int64_t bufferTotal = CalcTotalBufferSize(hiddenAligned, dtype);
    // Add safety margin for TPipe system overhead, per-buffer alignment, etc.
    // Each TBuf allocation may add up to 32 bytes alignment overhead.
    // 9 buffers * 32 = 288 bytes, plus TPipe base overhead (~1KB).
    constexpr int64_t UB_SAFETY_MARGIN = 2048;
    bool needChunk = (bufferTotal + UB_SAFETY_MARGIN > static_cast<int64_t>(ubSize));

    int64_t chunkSize, chunkNum, tailChunkSize;
    if (!needChunk) {
        chunkSize = hiddenSize;
        chunkNum = 1;
        tailChunkSize = hiddenSize;
    } else {
        chunkSize = CalcMaxChunkSize(ubSize, dtype, alignElements);
        OP_CHECK_IF(chunkSize <= 0, OP_LOGE(context, "UB too small for even one chunk"), return ge::GRAPH_FAILED);
        chunkNum = CeilDiv(hiddenSize, chunkSize);
        tailChunkSize = hiddenSize - (chunkNum - 1) * chunkSize;
    }

    // 5. Multi-core tiling (by rows)
    int64_t rowsPerCore = CeilDiv(totalRows, coreNum);
    int64_t usedCoreNum = CeilDiv(totalRows, rowsPerCore);
    int64_t tailRows = totalRows - (usedCoreNum - 1) * rowsPerCore;

    // 6. Fill TilingData
    auto tiling = context->GetTilingData<AddRmsNormTilingData>();
    OP_CHECK_NULL_WITH_CONTEXT(context, tiling);
    OP_CHECK_IF(
        memset_s(tiling, sizeof(AddRmsNormTilingData), 0, sizeof(AddRmsNormTilingData)) != EOK,
        OP_LOGE(context, "set tiling data error"), return ge::GRAPH_FAILED);

    tiling->totalRows = totalRows;
    tiling->hiddenSize = hiddenSize;
    tiling->rowsPerCore = rowsPerCore;
    tiling->tailRows = tailRows;
    tiling->chunkSize = chunkSize;
    tiling->chunkNum = chunkNum;
    tiling->tailChunkSize = tailChunkSize;
    tiling->epsilon = epsilon;

    context->SetBlockDim(usedCoreNum);

    // 7. Set TilingKey
    // Iteration 2: dynamically select full-load (NEED_CHUNK=0) or chunked (NEED_CHUNK=1)
    // based on whether hidden_size fits entirely in UB.
    uint32_t dTypeX = static_cast<uint32_t>(dtype);
    uint32_t needChunkVal = needChunk ? 1 : 0;
    ASCENDC_TPL_SEL_PARAM(context, dTypeX, needChunkVal);

    // 8. Workspace
    OP_CHECK_IF(
        GetWorkspaceSize(context) != ge::GRAPH_SUCCESS,
        OP_LOGE(context, "GetWorkspaceSize error"),
        return ge::GRAPH_FAILED);

    return ge::GRAPH_SUCCESS;
}

static ge::graphStatus TilingParseForAddRmsNormCustom([[maybe_unused]] gert::TilingParseContext* context)
{
    return ge::GRAPH_SUCCESS;
}

struct AddRmsNormCustomCompileInfo {};

IMPL_OP_OPTILING(AddRmsNormCustom).Tiling(AddRmsNormCustomTilingFunc).TilingParse<AddRmsNormCustomCompileInfo>(TilingParseForAddRmsNormCustom);

} // namespace optiling
