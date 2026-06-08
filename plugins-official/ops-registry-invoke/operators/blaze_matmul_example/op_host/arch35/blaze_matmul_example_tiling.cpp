/**
 * Copyright (c) 2026 Huawei Technologies Co., Ltd.
 * This program is free software; you can redistribute it and/or modify it under the terms and conditions of
 * CANN Open Software License Agreement Version 2.0 (the "License").
 * Please refer to the License for details. You may not use this file except in compliance with the License.
 * THIS SOFTWARE IS PROVIDED ON AN "AS IS" BASIS, WITHOUT WARRANTIES OF ANY KIND, EITHER EXPRESS OR IMPLIED,
 * INCLUDING BUT NOT LIMITED TO NON-INFRINGEMENT, MERCHANTABILITY, OR FITNESS FOR A PARTICULAR PURPOSE.
 * See LICENSE in the root of the software repository for the full text of the License.
 */

/*!
 * \file blaze_matmul_example_tiling.cpp
 * \brief
 */

#include "register/op_def_registry.h"
#include "op_common/log/log.h"
#include "op_common/op_host/util/platform_util.h"
#include "../../op_kernel/arch35/blaze_matmul_example_tiling_data.h"
#include "../../op_kernel/arch35/blaze_matmul_example_tiling_key.h"
#include "blaze_matmul_example_tiling.h"

// Blaze SWAT Tiling 引擎
#include "tiling/matmul_tiling.h"
#include "platform/platform_ascendc.h"

namespace optiling {

// ============================================================================
// MatmulTilingSwatRegistry: 适配 gert::TilingContext 的 SWAT Tiling 子类
// ============================================================================
class BlazeMatmulExampleTilingSwatRegistry : public MatmulTilingSwat {
public:
    BlazeMatmulExampleTilingSwatRegistry() = default;
    ~BlazeMatmulExampleTilingSwatRegistry() override = default;

    void SetPlatformInfo(const MatmulPlatformInfo& info)
    {
        platformInfo_ = info;
    }

    void ComputeTiling(uint64_t m, uint64_t n, uint64_t k, bool transB, MatmulTilingData& tilingData)
    {
        args_.m = m;
        args_.n = n;
        args_.k = k;
        args_.hasBias = false;
        args_.isATrans = false;
        args_.isBTrans = transB;
        DoOpTiling(tilingData);
    }
};

// 获取平台信息 (aicNum, l1Size, l0aSize 等)
static ge::graphStatus FillPlatformInfoFromContext(gert::TilingContext* context, MatmulPlatformInfo& platformInfo)
{
    fe::PlatFormInfos* platformInfoPtr = context->GetPlatformInfo();
    OP_CHECK_NULL_WITH_CONTEXT(context, platformInfoPtr);
    auto ascendcPlatform = platform_ascendc::PlatformAscendC(platformInfoPtr);

    platformInfo.aicNum = ascendcPlatform.GetCoreNumAic();
    platformInfo.aivNum = ascendcPlatform.GetCoreNumAiv();
    platformInfo.socVersion = ascendcPlatform.GetSocVersion();

    OP_CHECK_IF(platformInfo.aicNum == 0,
        OP_LOGE(context, "aicNum is 0"), return ge::GRAPH_FAILED);

    ascendcPlatform.GetCoreMemSize(platform_ascendc::CoreMemType::UB, platformInfo.ubSize);
    ascendcPlatform.GetCoreMemSize(platform_ascendc::CoreMemType::L1, platformInfo.l1Size);
    ascendcPlatform.GetCoreMemSize(platform_ascendc::CoreMemType::L0_A, platformInfo.l0aSize);
    ascendcPlatform.GetCoreMemSize(platform_ascendc::CoreMemType::L0_B, platformInfo.l0bSize);
    ascendcPlatform.GetCoreMemSize(platform_ascendc::CoreMemType::L0_C, platformInfo.l0cSize);
    ascendcPlatform.GetCoreMemSize(platform_ascendc::CoreMemType::L2, platformInfo.l2Size);
    ascendcPlatform.GetCoreMemSize(platform_ascendc::CoreMemType::BT, platformInfo.btSize);

    return ge::GRAPH_SUCCESS;
}

// 从输入 shape 提取 M, N, K, batch
// NOTE: DNExt(transB=true) 模式下，x2 在 L2 层已转置，
//   shape 从 (K,N) 变为 (N,K)，所以 N=x2[-2], K=x2[-1]
static ge::graphStatus GetShapeFromContext(gert::TilingContext* context,
    uint64_t& m, uint64_t& n, uint64_t& k, uint64_t& batch)
{
    auto x1Shape = context->GetInputShape(0)->GetStorageShape();
    auto x2Shape = context->GetInputShape(1)->GetStorageShape();
    auto x1DimNum = x1Shape.GetDimNum();
    auto x2DimNum = x2Shape.GetDimNum();

    m = static_cast<uint64_t>(x1Shape.GetDim(x1DimNum - 2));
    k = static_cast<uint64_t>(x1Shape.GetDim(x1DimNum - 1));

    // DNExt 模式: x2 已转置, N=x2[-2]
    n = static_cast<uint64_t>(x2Shape.GetDim(x2DimNum - 2));

    // batch 维: 2D → batch=1, 3D+ → batch=x1Shape[0]
    if (x1DimNum == 2 && x2DimNum == 2) {
        batch = 1;
    } else {
        batch = static_cast<uint64_t>(x1Shape.GetDim(0));
    }

    OP_CHECK_IF(m < 16 || n < 16 || k < 16,
        OP_LOGE(context, "M/N/K must >= 16. M=%lu, N=%lu, K=%lu", m, n, k),
        return ge::GRAPH_FAILED);

    uint64_t x2K = static_cast<uint64_t>(x2Shape.GetDim(x2DimNum - 1));
    OP_CHECK_IF(k != x2K,
        OP_LOGE(context, "K mismatch. x1K=%lu, x2K=%lu", k, x2K),
        return ge::GRAPH_FAILED);

    return ge::GRAPH_SUCCESS;
}

// 从 TilingContext 读取 transpose_a/transpose_b 属性
static bool GetTransposeBFromContext(gert::TilingContext* context)
{
    const gert::RuntimeAttrs* attrs = context->GetAttrs();
    OP_CHECK_NULL_WITH_CONTEXT(context, attrs);

    const bool* transposeBPtr = attrs->GetBool(1);
    OP_CHECK_NULL_WITH_CONTEXT(context, transposeBPtr);
    return *transposeBPtr;
}

constexpr size_t WORKSPACE_NUM = 1;
constexpr size_t WS_SYS_SIZE = 0;

static ge::graphStatus GetWorkspaceSize(gert::TilingContext* context)
{
    size_t* currentWorkspace = context->GetWorkspaceSizes(WORKSPACE_NUM);
    OP_CHECK_NULL_WITH_CONTEXT(context, currentWorkspace);
    currentWorkspace[0] = WS_SYS_SIZE;
    return ge::GRAPH_SUCCESS;
}

// tiling 分发入口
static ge::graphStatus BlazeMatmulExampleTilingFunc(gert::TilingContext* context)
{
    // 1、获取平台运行信息
    MatmulPlatformInfo platformInfo;
    OP_CHECK_IF(
        FillPlatformInfoFromContext(context, platformInfo) != ge::GRAPH_SUCCESS,
        OP_LOGE(context, "FillPlatformInfo error"), return ge::GRAPH_FAILED);
    // 2、获取 shape 信息
    uint64_t m = 0, n = 0, k = 0, batch = 1;
    OP_CHECK_IF(
        GetShapeFromContext(context, m, n, k, batch) != ge::GRAPH_SUCCESS,
        OP_LOGE(context, "GetShape error"), return ge::GRAPH_FAILED);
    // 3、获取 WorkspaceSize 信息
    OP_CHECK_IF(
        GetWorkspaceSize(context) != ge::GRAPH_SUCCESS,
        OP_LOGE(context, "GetWorkspaceSize error"), return ge::GRAPH_FAILED);

    bool transB = GetTransposeBFromContext(context);

    // 4、使用 Blaze SWAT Tiling 引擎计算切分参数
    BlazeMatmulExampleTilingSwatRegistry tilingEngine;
    tilingEngine.SetPlatformInfo(platformInfo);
    MatmulTilingData tilingData;
    tilingEngine.ComputeTiling(m, n, k, transB, tilingData);

    // 5、组装 TilingData (公共字段 + 扩展字段)
    BlazeMatmulExampleTilingData finalTilingData;
    OP_CHECK_IF(memcpy_s(&finalTilingData, sizeof(MatmulTilingData), &tilingData, sizeof(MatmulTilingData)) != EOK,
        OP_LOGE(context, "memcpy_s for common fields failed"), return ge::GRAPH_FAILED);
    finalTilingData.transB = transB ? 1 : 0;
    finalTilingData.batch = static_cast<uint32_t>(batch);

    BlazeMatmulExampleTilingData* tilingPtr = context->GetTilingData<BlazeMatmulExampleTilingData>();
    OP_CHECK_NULL_WITH_CONTEXT(context, tilingPtr);
    OP_CHECK_IF(memcpy_s(tilingPtr, sizeof(BlazeMatmulExampleTilingData), &finalTilingData, sizeof(BlazeMatmulExampleTilingData)) != EOK,
        OP_LOGE(context, "memcpy_s failed"), return ge::GRAPH_FAILED);

    context->SetBlockDim(static_cast<int64_t>(tilingData.usedCoreNum));

    // 6、设置 TilingKey
    // 参数顺序与 blaze_matmul_example_tiling_key.h 中 ASCENDC_TPL_ARGS_DECL 定义一致
    // 参数映射到 kernel 入口模板参数：blaze_matmul_example<D_T_A, D_T_B, D_T_C, LAYOUT_MODE>
    uint32_t dTypeA = static_cast<uint32_t>(context->GetInputDesc(0)->GetDataType());
    uint32_t dTypeB = static_cast<uint32_t>(context->GetInputDesc(1)->GetDataType());
    uint32_t dTypeC = static_cast<uint32_t>(context->GetOutputDesc(0)->GetDataType());
    uint32_t layoutMode = transB ? 0 : 1;
    ASCENDC_TPL_SEL_PARAM(context, dTypeA, dTypeB, dTypeC, layoutMode);
    return ge::GRAPH_SUCCESS;
}

static ge::graphStatus TilingParseForBlazeMatmulExample([[maybe_unused]] gert::TilingParseContext* context)
{
    return ge::GRAPH_SUCCESS;
}

struct BlazeMatmulExampleCompileInfo {}; // 必须定义, 入图场景依赖

// tiling注册入口
IMPL_OP_OPTILING(BlazeMatmulExample)
    .Tiling(BlazeMatmulExampleTilingFunc)
    .TilingParse<BlazeMatmulExampleCompileInfo>(TilingParseForBlazeMatmulExample);

} // namespace optiling