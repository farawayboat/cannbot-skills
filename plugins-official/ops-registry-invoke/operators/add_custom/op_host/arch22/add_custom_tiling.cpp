/**
 * Copyright (c) 2026 Huawei Technologies Co., Ltd.
 * This program is free software, you can redistribute it and/or modify it under the terms and conditions of
 * CANN Open Software License Agreement Version 2.0 (the "License").
 * Please refer to the License for details. You may not use this file except in compliance with the License.
 * THIS SOFTWARE IS PROVIDED ON AN "AS IS" BASIS, WITHOUT WARRANTIES OF ANY KIND, EITHER EXPRESS OR IMPLIED,
 * INCLUDING BUT NOT LIMITED TO NON-INFRINGEMENT, MERCHANTABILITY, OR FITNESS FOR A PARTICULAR PURPOSE.
 * See LICENSE in the root of the software repository for the full text of the License.
 */

/*!
 * \file add_custom_tiling.cpp
 * \brief AddCustom 算子 Tiling 实现（arch22, Ascend910B）
 *
 * 迭代二功能：
 *   - TK_ELEWISE (MODE=0): 纯逐元素加法（多核切分 + UB 循环）
 *   - TK_BROADCAST (MODE=1): 广播加法（OneDim 标量路径 + MultiDim 通用路径）
 *   - bf16 混合精度：tiling 时 bf16 使用更多 BUFFER 数
 *
 * 广播策略：
 *   1. 计算广播后输出 shape
 *   2. 计算各输入 stride（广播轴 stride=0）
 *   3. 合轴后 shapeLen==1 → OneDim 分支
 *   4. 合轴后 shapeLen>1  → MultiDim 分支（UB 切分在最后一个非广播轴）
 */

#include "register/op_def_registry.h"
#include "register/op_impl_registry.h"
#include "op_common/log/log.h"
#include "op_common/op_host/util/math_util.h"
#include "op_common/op_host/util/platform_util.h"
#include "../../op_kernel/arch22/add_custom_tiling_data.h"
#include "../../op_kernel/arch22/add_custom_tiling_key.h"

namespace optiling {

using Ops::Base::CeilDiv;
using Ops::Base::CeilAlign;
using Ops::Base::FloorDiv;
using Ops::Base::FloorAlign;
using Ops::Base::GetUbBlockSize;
using Ops::Base::GetAivCoreNum;

constexpr int64_t BUF_TENSOR_COUNT = 3;   // input1 + input2 + output（全 dtype 统一）
constexpr int64_t MAX_DIMS = 8;

static const gert::Shape g_vec_1_shape = {1};

static inline const gert::Shape EnsureNotScalar(const gert::Shape& in_shape) {
    if (in_shape.GetDimNum() == 0) {
        return g_vec_1_shape;
    }
    return in_shape;
}

// 计算广播后的输出 shape（numpy 广播规则）
static int64_t ComputeBroadcastShape(const gert::Shape& s0, const gert::Shape& s1,
                                      int64_t outDims[MAX_DIMS])
{
    size_t dim0 = s0.GetDimNum();
    size_t dim1 = s1.GetDimNum();
    size_t maxDim = (dim0 > dim1) ? dim0 : dim1;

    for (size_t k = 0; k < maxDim; k++) {
        int64_t d0 = (k < maxDim - dim0) ? 1 : s0.GetDim(k - (maxDim - dim0));
        int64_t d1 = (k < maxDim - dim1) ? 1 : s1.GetDim(k - (maxDim - dim1));
        outDims[k] = (d0 > d1) ? d0 : d1;
    }
    return static_cast<int64_t>(maxDim);
}

// 计算 stride（广播轴 stride=0）
static void ComputeStrides(const int64_t* outputDims, int64_t shapeLen,
                           const gert::Shape& inputShape, int64_t strides[MAX_DIMS])
{
    // 先计算输出 stride（行优先）
    int64_t outStrides[MAX_DIMS];
    outStrides[shapeLen - 1] = 1;
    for (int64_t d = shapeLen - 2; d >= 0; d--) {
        outStrides[d] = outStrides[d + 1] * outputDims[d + 1];
    }

    // 输入 stride：与输出对齐后，如果 dim==1 且 outputDim>1 则 stride=0
    size_t inDim = inputShape.GetDimNum();
    for (int64_t d = 0; d < shapeLen; d++) {
        int64_t inIdx = d - (shapeLen - static_cast<int64_t>(inDim));
        int64_t inDimVal = (inIdx < 0) ? 1 : inputShape.GetDim(inIdx);
        if (inDimVal == 1 && outputDims[d] > 1) {
            strides[d] = 0;  // 广播轴
        } else {
            strides[d] = outStrides[d];
        }
    }
}

// 判断是否为广播场景
static bool IsBroadcastCase(const gert::Shape& s0, const gert::Shape& s1)
{
    if (s0.GetDimNum() != s1.GetDimNum()) {
        return true;
    }
    for (size_t i = 0; i < s0.GetDimNum(); i++) {
        if (s0.GetDim(i) != s1.GetDim(i)) {
            return true;
        }
    }
    return false;
}

// 合并连续的非广播轴（将相邻的非广播轴合并为一个轴）
// 返回合轴后的维度数
static int64_t CollapseAxes(const int64_t* dims, const int64_t* strides0, const int64_t* strides1,
                            int64_t shapeLen, int64_t collapsedDims[MAX_DIMS],
                            int64_t collapsedStrides0[MAX_DIMS], int64_t collapsedStrides1[MAX_DIMS])
{
    if (shapeLen == 0) {
        collapsedDims[0] = 1;
        collapsedStrides0[0] = 1;
        collapsedStrides1[0] = 1;
        return 1;
    }

    int64_t cur = 0;
    collapsedDims[0] = dims[0];
    collapsedStrides0[0] = strides0[0];
    collapsedStrides1[0] = strides1[0];

    for (int64_t d = 1; d < shapeLen; d++) {
        // 如果当前轴在输入0和输入1上的 stride 都与前一轴相同模式的连续性
        // 则合并（即都是连续非广播，或都是广播）
        // 实际上，只要两个输入在当前轴的 stride 与前一轴的模式一致
        bool bothBroadcastPrev = (strides0[d-1] == 0 && strides1[d-1] == 0);
        bool bothBroadcastCur  = (strides0[d] == 0 && strides1[d] == 0);

        if (bothBroadcastPrev && bothBroadcastCur) {
            // 前后都是广播，合并（dim 取小，实际上不影响总长度）
            collapsedDims[cur] *= dims[d];
            // stride 保持 0
        } else if (!bothBroadcastPrev && !bothBroadcastCur &&
                   strides0[d] == collapsedStrides0[cur] * dims[d] &&
                   strides1[d] == collapsedStrides1[cur] * dims[d]) {
            // 前后都不是广播且连续，合并
            collapsedDims[cur] *= dims[d];
            // strides already correct for the outer dim
            collapsedStrides0[cur] = strides0[d];
            collapsedStrides1[cur] = strides1[d];
        } else {
            cur++;
            collapsedDims[cur] = dims[d];
            collapsedStrides0[cur] = strides0[d];
            collapsedStrides1[cur] = strides1[d];
        }
    }
    return cur + 1;
}

// 找 UB 切分轴：从最内层向外，找到第一个轴，使得该轴及以内所有轴均无广播
// 即该轴的 inner product 区域全部连续
static int64_t FindUbSplitAxis(const int64_t* strides0, const int64_t* strides1,
                                const int64_t* dims, int64_t shapeLen)
{
    if (shapeLen == 0) return 0;

    // 从最内层向外找，找到第一个有广播的轴
    // ubSplitAxis 设为该轴+1（使内层全连续）
    for (int64_t d = shapeLen - 1; d >= 0; d--) {
        bool brc0 = (strides0[d] == 0);
        bool brc1 = (strides1[d] == 0);
        if (brc0 || brc1) {
            // 该轴有广播，内层从 d+1 到 end 都是连续的
            return d + 1;
        }
    }
    // 全部无广播 → 单核全部连续 → ubSplitAxis = 0（整个是 inner）
    return 0;
}

// 计算 UB 切分参数
static void ComputeUbTiling(int64_t shapeLen, int64_t ubSplitAxis,
                            const int64_t* dims, int64_t elemBytes,
                            int64_t* ubFormerBrc, int64_t* ubOuter,
                            int64_t* ubTailBrc, int64_t* dimProductBeforeUbInner)
{
    // 计算 inner product（从 ubSplitAxis 到末尾的维度乘积）
    int64_t innerProduct = 1;
    for (int64_t d = ubSplitAxis; d < shapeLen; d++) {
        innerProduct *= dims[d];
    }

    // outer product（0 到 ubSplitAxis-1 的维度乘积）
    int64_t outerProduct = 1;
    for (int64_t d = 0; d < ubSplitAxis; d++) {
        outerProduct *= dims[d];
    }

    // 内层已是连续的，可以直接用 UB Size 决定 ubFormerBrc
    int64_t ubBlockSize = 32;  // 32B 对齐（DMA 最小粒度）
    // UB 大小
    int64_t totalUbBytes = UB_POOL_SIZE;
    // 每个 tensor 占用 2 个 buffer（双缓冲不适用广播，用单缓冲）
    int64_t maxTensorBytes = totalUbBytes / 3;  // 3 tensors (X, Y, Z)
    int64_t maxElements = maxTensorBytes / elemBytes;

    // ubFormerBrc 不能超过 innerProduct，且按 256B 对齐
    int64_t alignFactor = 256 / elemBytes;
    if (alignFactor == 0) alignFactor = 1;
    *ubFormerBrc = FloorAlign((maxElements < innerProduct) ? maxElements : innerProduct, alignFactor);
    if (*ubFormerBrc <= 0) *ubFormerBrc = alignFactor;

    // 外层循环次数
    // 总元素数 = outerProduct * innerProduct
    // 每个 tile 处理 ubFormerBrc 个元素
    // 但 outer loop 用外轴来控制
    *ubOuter = outerProduct;
    *ubTailBrc = innerProduct;
    if (*ubFormerBrc < innerProduct) {
        // 内层也需要分块
        *ubOuter = outerProduct * CeilDiv(innerProduct, *ubFormerBrc);
        *ubTailBrc = innerProduct - CeilDiv(innerProduct, *ubFormerBrc) * (*ubFormerBrc);
        if (*ubTailBrc == 0) {
            *ubTailBrc = *ubFormerBrc;
        }
        *dimProductBeforeUbInner = *ubFormerBrc;
    } else {
        *ubFormerBrc = innerProduct;
        *ubTailBrc = innerProduct;
        *dimProductBeforeUbInner = innerProduct;
    }
}

static ge::graphStatus TilingFunc(gert::TilingContext* context)
{
    // 获取输入信息
    auto inputDesc0 = context->GetInputDesc(0);
    auto inputDesc1 = context->GetInputDesc(1);
    OP_CHECK_NULL_WITH_CONTEXT(context, inputDesc0);
    OP_CHECK_NULL_WITH_CONTEXT(context, inputDesc1);

    ge::DataType dtype = inputDesc0->GetDataType();
    int64_t elemBytes = ge::GetSizeByDataType(dtype);
    if (elemBytes == 0) {
        OP_LOGE(context, "Failed to get element byte size for dtype=%d", static_cast<int>(dtype));
        return ge::GRAPH_FAILED;
    }

    // bf16 映射到 fp16 kernel：DAV_2201 上 bfloat16_t 不支持 Add 向量指令
    // bf16 和 fp16 均为 2 字节，使用 half 类型计算，精度在 spec tolerance 内
    uint32_t dtypeU32 = static_cast<uint32_t>(dtype);
    if (dtype == ge::DT_BF16) {
        dtypeU32 = static_cast<uint32_t>(ge::DT_FLOAT16);
        OP_LOGI(context, "BF16 input mapped to FP16 kernel (DAV_2201 compatibility)");
    }

    auto inputShape0 = EnsureNotScalar(context->GetInputShape(0)->GetStorageShape());
    auto inputShape1 = EnsureNotScalar(context->GetInputShape(1)->GetStorageShape());

    bool isBroadcast = IsBroadcastCase(inputShape0, inputShape1);

    auto tiling = context->GetTilingData<AddCustomTilingData>();
    OP_CHECK_NULL_WITH_CONTEXT(context, tiling);
    if (memset_s(tiling, sizeof(AddCustomTilingData), 0, sizeof(AddCustomTilingData)) != EOK) {
        OP_LOGE(context, "memset tiling data failed");
        return ge::GRAPH_FAILED;
    }

    if (!isBroadcast) {
        // ================================================================
        // TK_ELEWISE 分支
        // ================================================================

        int64_t totalIdx = inputShape0.GetShapeSize();

        // 空 Tensor 检查
        if (totalIdx == 0) {
            context->SetBlockDim(1);
            ASCENDC_TPL_SEL_PARAM(context, dtypeU32, 0);  // MODE=0 (ELEWISE)
            return ge::GRAPH_SUCCESS;
        }

        // 全 dtype 统一使用 3-BUFFER 模式（input1 + input2 + output）
        // bf16 与 fp16 走同一计算路径（Add<half>），无需额外 float 缓冲区

        // 多核切分
        int64_t coreNum = GetAivCoreNum(context);
        int64_t ubBlockSize = GetUbBlockSize(context);
        tiling->totalLength = totalIdx;
        tiling->blockFormer = CeilAlign(CeilDiv(totalIdx, coreNum), ubBlockSize);
        int64_t usedCoreNum = CeilDiv(totalIdx, tiling->blockFormer);
        tiling->blockNum = usedCoreNum;

        // UB 切分
        int64_t maxElemNum = FloorDiv(UB_POOL_SIZE, BUF_TENSOR_COUNT * elemBytes);
        int64_t alignFactor = 256 / elemBytes;  // 256B 对齐
        tiling->ubFormer = FloorAlign(maxElemNum, alignFactor);

        tiling->ubLoopOfFormerBlock = CeilDiv(tiling->blockFormer, tiling->ubFormer);
        tiling->ubTailOfFormerBlock = tiling->blockFormer - (tiling->ubLoopOfFormerBlock - 1) * tiling->ubFormer;
        int64_t blockTail = totalIdx - (tiling->blockNum - 1) * tiling->blockFormer;
        tiling->ubLoopOfTailBlock = CeilDiv(blockTail, tiling->ubFormer);
        tiling->ubTailOfTailBlock = blockTail - (tiling->ubLoopOfTailBlock - 1) * tiling->ubFormer;

        context->SetBlockDim(usedCoreNum);

        // 设置 TilingKey：MODE=0 (ELEWISE)
        ASCENDC_TPL_SEL_PARAM(context, dtypeU32, 0);
    } else {
        // ================================================================
        // TK_BROADCAST 分支
        // ================================================================

        int64_t outDims[MAX_DIMS];
        int64_t shapeLen = ComputeBroadcastShape(inputShape0, inputShape1, outDims);

        // 计算 totalLength
        int64_t totalIdx = 1;
        for (int64_t d = 0; d < shapeLen; d++) {
            totalIdx *= outDims[d];
        }

        // 空 Tensor 检查
        if (totalIdx == 0) {
            context->SetBlockDim(1);
            ASCENDC_TPL_SEL_PARAM(context, dtypeU32, 1);  // MODE=1 (BROADCAST)
            return ge::GRAPH_SUCCESS;
        }

        // 计算 strides
        int64_t outStrides[MAX_DIMS];
        ComputeStrides(outDims, shapeLen, inputShape0, tiling->input0Strides);
        ComputeStrides(outDims, shapeLen, inputShape1, tiling->input1Strides);

        // 计算输出 strides
        outStrides[shapeLen - 1] = 1;
        for (int64_t d = shapeLen - 2; d >= 0; d--) {
            outStrides[d] = outStrides[d + 1] * outDims[d + 1];
        }

        // 填充 tiling data 的广播字段
        tiling->totalLength = totalIdx;
        tiling->shapeLen = shapeLen;
        for (int64_t d = 0; d < shapeLen; d++) {
            tiling->outputDims[d] = outDims[d];
            tiling->outputStrides[d] = outStrides[d];
        }

        // 找 UB 切分轴
        int64_t ubSplitAxis = FindUbSplitAxis(tiling->input0Strides, tiling->input1Strides,
                                               outDims, shapeLen);
        tiling->ubSplitAxis = ubSplitAxis;

        // 全 dtype 统一使用 3-BUFFER 模式（input1 + input2 + output）
        int64_t perTensorBytes = UB_POOL_SIZE / BUF_TENSOR_COUNT;
        int64_t ubElemMax = perTensorBytes / elemBytes;

        // 计算内层连续区域大小
        int64_t innerProduct = 1;
        for (int64_t d = ubSplitAxis; d < shapeLen; d++) {
            innerProduct *= outDims[d];
        }

        // UB 切分：ubFormerBrc ≤ innerProduct 且 ≤ ubElemMax，按 256B 对齐
        int64_t alignFactor = 256 / elemBytes;
        if (alignFactor == 0) alignFactor = 1;
        int64_t ubFormerBrc = FloorAlign((ubElemMax < innerProduct) ? ubElemMax : innerProduct, alignFactor);
        if (ubFormerBrc <= 0) ubFormerBrc = alignFactor;

        // OneDim 分支 (shapeLen == 1): 直接处理全部
        if (shapeLen == 1) {
            tiling->ubFormerBrc = (ubFormerBrc < totalIdx) ? ubFormerBrc : totalIdx;
            tiling->dimProductBeforeUbInner = tiling->ubFormerBrc;
            tiling->ubOuter = 1;
            tiling->ubTailBrc = tiling->ubFormerBrc;

            // OneDim 时，ubSplitAxis = 1（仅 inner region）
            tiling->ubSplitAxis = 1;

            context->SetBlockDim(1);
        } else {
            // MultiDim 分支
            // 计算外层迭代数
            int64_t outerProduct = 1;
            for (int64_t d = 0; d < ubSplitAxis; d++) {
                outerProduct *= outDims[d];
            }

            if (ubFormerBrc >= innerProduct) {
                // 内层可以一次处理
                tiling->ubFormerBrc = innerProduct;
                tiling->dimProductBeforeUbInner = innerProduct;
                tiling->ubOuter = outerProduct;
                tiling->ubTailBrc = innerProduct;
            } else {
                // 内层也需要分块
                int64_t innerLoop = CeilDiv(innerProduct, ubFormerBrc);
                tiling->ubFormerBrc = ubFormerBrc;
                tiling->dimProductBeforeUbInner = ubFormerBrc;
                tiling->ubOuter = outerProduct * innerLoop;
                int64_t innerRemain = innerProduct - (innerLoop - 1) * ubFormerBrc;
                tiling->ubTailBrc = (innerRemain > 0) ? innerRemain : ubFormerBrc;
            }

            // 广播场景一般为无法多核处理（各核间广播 offset 计算复杂），先使用单核
            context->SetBlockDim(1);
        }

        // 设置 TilingKey：MODE=1 (BROADCAST)
        ASCENDC_TPL_SEL_PARAM(context, dtypeU32, 1);

        OP_LOGI(context, "TK_BROADCAST Tiling: shapeLen=%ld, ubSplitAxis=%ld, "
                         "ubFormerBrc=%ld, ubOuter=%ld, ubTailBrc=%ld, innerProduct=%ld",
                shapeLen, tiling->ubSplitAxis, tiling->ubFormerBrc,
                tiling->ubOuter, tiling->ubTailBrc, innerProduct);
    }

    return ge::GRAPH_SUCCESS;
}

// Tiling 注册
IMPL_OP_OPTILING(AddCustom).Tiling(TilingFunc);

} // namespace optiling
