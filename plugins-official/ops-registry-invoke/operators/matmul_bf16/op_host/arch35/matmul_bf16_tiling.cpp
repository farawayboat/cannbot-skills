/**
 * Copyright (c) 2026 Huawei Technologies Co., Ltd.
 * This program is free software, you can redistribute it and/or modify it under the terms and conditions of
 * CANN Open Software License Agreement Version 2.0 (the "License").
 * Please refer to the License for details. You may not use this file in compliance with this License.
 * THIS SOFTWARE IS PROVIDED ON AN "AS IS" BASIS, WITHOUT WARRANTIES OF ANY KIND, EITHER EXPRESS OR IMPLIED,
 * INCLUDING BUT NOT LIMITED TO NON-INFRINGEMENT OF MERCHANTABILITY, OR FITNESS FOR A PARTICULAR PURPOSE.
 * See LICENSE in the root of the software repository for the full text of the License.
 */

/*!
 * \file matmul_bf16_tiling.cpp
 * \brief matmul_bf16 算子 Host 侧 Tiling 实现（arch35 架构）
 *
 * 使用 Blaze SWAT Tiling 引擎（MatmulTilingSwat）计算切分参数。
 * 通过 MatmulTilingSwatRegistry 子类适配 registry-invoke 的 gert::TilingContext。
 *
 * [迭代三] 全量覆盖版本：
 *   - 支持 2D GEMM (batch=1) 和 3D BMM (batch≥2)
 *   - 从输入 shape 提取 batch 维度并写入 TilingData
 *   - 单一 TilingKey: transB=true (DNExt), LayoutB 硬编码
 *   - transB=false 在 registry-invoke 不支持（op_api 层拦截）
 */

#include "register/op_def_registry.h"
#include "op_common/log/log.h"
#include "op_common/op_host/util/platform_util.h"
#include "../../op_kernel/arch35/matmul_bf16_tiling_data.h"
#include "../../op_kernel/arch35/matmul_bf16_tiling_key.h"
#include "matmul_bf16_tiling.h"

// Blaze SWAT Tiling 引擎 —— 通过 -I 路径引入
#include "tiling/matmul_tiling.h"
#include "platform/platform_ascendc.h"

namespace optiling {

// ============================================================================
// MatmulTilingSwatRegistry: 适配 registry-invoke 的 SWAT Tiling 子类
// ============================================================================
class MatmulTilingSwatRegistry : public MatmulTilingSwat {
public:
    MatmulTilingSwatRegistry() = default;
    ~MatmulTilingSwatRegistry() override = default;

    void SetPlatformInfo(const MatmulPlatformInfo& info)
    {
        platformInfo_ = info;
    }

    // 重写 GetTilingData: 跳过 InitCompileInfo，由外部已填充 platformInfo_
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

// ============================================================================
// 从 gert::TilingContext 获取平台信息并填充 MatmulPlatformInfo
// ============================================================================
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

// ============================================================================
// 从输入 Shape 提取 M, N, K, batch
// [迭代三] 增加 batch 维度提取：
//   - 2D 输入: batch = 1
//   - 3D+ 输入: batch = x1Shape[0]（batch 维必须与 x2 匹配，op_api 已校验）
// [修复 v3] x2 在 L2 层已转置 (swap 最后两维), shape 从 (K,N) 变为 (N,K)
//   DNExt Layout 期望 x2 为列主序格式, L2 层通过转置适配:
//   转置后 x2 shape=(N,K), 所以:
//   - N 从 x2[-2] 读取 (而非 x2[-1])
//   - K 从 x2[-1] 读取 (与 x1[-1] 匹配)
// ============================================================================
static ge::graphStatus GetShapeFromContext(gert::TilingContext* context,
    uint64_t& m, uint64_t& n, uint64_t& k, uint64_t& batch)
{
    auto x1Desc = context->GetInputDesc(0);
    OP_CHECK_NULL_WITH_CONTEXT(context, x1Desc);
    auto x2Desc = context->GetInputDesc(1);
    OP_CHECK_NULL_WITH_CONTEXT(context, x2Desc);

    auto x1Shape = context->GetInputShape(0)->GetStorageShape();
    auto x2Shape = context->GetInputShape(1)->GetStorageShape();

    auto x1DimNum = x1Shape.GetDimNum();
    auto x2DimNum = x2Shape.GetDimNum();

    m = static_cast<uint64_t>(x1Shape.GetDim(x1DimNum - 2));
    k = static_cast<uint64_t>(x1Shape.GetDim(x1DimNum - 1));

    // [修复 v3] x2 在 L2 层已转置 (swap 最后两维): shape 从 (K,N) 变为 (N,K)
    // DNExt Layout 期望列主序数据, 转置后 x2 行主序 (N,K) = 列主序 (K,N)
    // 所以 N 从 x2[-2] 读取, K 从 x2[-1] 读取 (与 x1[-1] 匹配)
    n = static_cast<uint64_t>(x2Shape.GetDim(x2DimNum - 2));

    // [迭代三] 提取 batch 维度
    // 2D: batch = 1 (标准 GEMM)
    // 3D+: batch = x1Shape[0] (BMM)
    if (x1DimNum == 2 && x2DimNum == 2) {
        batch = 1;
    } else {
        batch = static_cast<uint64_t>(x1Shape.GetDim(0));
    }

    OP_CHECK_IF(m < 16 || n < 16 || k < 16,
        OP_LOGE(context, "M/N/K must >= 16. M=%lu, N=%lu, K=%lu", m, n, k),
        return ge::GRAPH_FAILED);

    // [修复 v3] x2 已转置, K 从 x2[-1] 读取 (而非 x2[-2])
    uint64_t x2K = static_cast<uint64_t>(x2Shape.GetDim(x2DimNum - 1));
    OP_CHECK_IF(k != x2K,
        OP_LOGE(context, "K mismatch. x1K=%lu, x2K=%lu (x2 transposed: shape=[N,K])", k, x2K),
        return ge::GRAPH_FAILED);

    return ge::GRAPH_SUCCESS;
}

// ============================================================================
// 从 TilingContext 读取 transpose_b 属性
// ============================================================================
static bool GetTransposeBFromContext(gert::TilingContext* context)
{
    const gert::RuntimeAttrs* attrs = context->GetAttrs();
    OP_CHECK_NULL_WITH_CONTEXT(context, attrs);

    const bool* transposeAPtr = attrs->GetBool(0);
    const bool* transposeBPtr = attrs->GetBool(1);
    // [SEC-3.5/TOPK-1 修复] transposeAPtr 判空检查，防止 nullptr 解引用
    OP_CHECK_NULL_WITH_CONTEXT(context, transposeAPtr);
    OP_CHECK_NULL_WITH_CONTEXT(context, transposeBPtr);

    bool transposeA = *transposeAPtr;
    bool transposeB = *transposeBPtr;

    OP_CHECK_IF(transposeA,
        OP_LOGE(context, "transposeA=true is not supported. Only transA=false is implemented."),
        );

    return transposeB;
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

// ============================================================================
// Tiling 分发入口
// ============================================================================
static ge::graphStatus MatmulBf16TilingFunc(gert::TilingContext* context)
{
    MatmulPlatformInfo platformInfo;
    OP_CHECK_IF(FillPlatformInfoFromContext(context, platformInfo) != ge::GRAPH_SUCCESS,
        OP_LOGE(context, "FillPlatformInfo failed"), return ge::GRAPH_FAILED);

    uint64_t m = 0, n = 0, k = 0, batch = 1;
    OP_CHECK_IF(GetShapeFromContext(context, m, n, k, batch) != ge::GRAPH_SUCCESS,
        OP_LOGE(context, "GetShape failed"), return ge::GRAPH_FAILED);

    OP_CHECK_IF(GetWorkspaceSize(context) != ge::GRAPH_SUCCESS,
        OP_LOGE(context, "GetWorkspaceSize failed"), return ge::GRAPH_FAILED);

    bool transB = GetTransposeBFromContext(context);

    // transB=false 在 registry-invoke 路径不支持
    OP_CHECK_IF(!transB,
        OP_LOGE(context, "matmul_bf16: transB=false is not supported "
            "in registry-invoke mode. Only transB=true is available. "
            "For transB=false, use kernel-direct-invoke (<<<>>>)."),
        return ge::GRAPH_FAILED);

    // Tiling 使用 2D GEMM 的 M, N, K 计算（所有 batch 共享同一 tiling 策略）
    MatmulTilingSwatRegistry tilingEngine;
    tilingEngine.SetPlatformInfo(platformInfo);
    MatmulTilingData tilingData;
    tilingEngine.ComputeTiling(m, n, k, transB, tilingData);

    // 组装 MatmulBf16TilingData（扩展字段在 Blaze 公共字段之后）
    MatmulBf16TilingData finalTilingData;
    OP_CHECK_IF(memcpy_s(&finalTilingData, sizeof(MatmulTilingData), &tilingData, sizeof(MatmulTilingData)) != EOK,
        OP_LOGE(context, "memcpy_s for common fields failed"), return ge::GRAPH_FAILED);
    finalTilingData.transB = transB ? 1 : 0;
    // [迭代三] 写入 batch 维度
    finalTilingData.batch = static_cast<uint32_t>(batch);

    MatmulBf16TilingData* tilingPtr = context->GetTilingData<MatmulBf16TilingData>();
    OP_CHECK_NULL_WITH_CONTEXT(context, tilingPtr);
    OP_CHECK_IF(memcpy_s(tilingPtr, sizeof(MatmulBf16TilingData), &finalTilingData, sizeof(MatmulBf16TilingData)) != EOK,
        OP_LOGE(context, "memcpy_s failed"), return ge::GRAPH_FAILED);

    context->SetBlockDim(static_cast<int64_t>(tilingData.usedCoreNum));

    return ge::GRAPH_SUCCESS;
}

static ge::graphStatus TilingParseForMatmulBf16([[maybe_unused]] gert::TilingParseContext* context)
{
    return ge::GRAPH_SUCCESS;
}

struct MatmulBf16CompileInfo {};

IMPL_OP_OPTILING(MatmulBf16)
    .Tiling(MatmulBf16TilingFunc)
    .TilingParse<MatmulBf16CompileInfo>(TilingParseForMatmulBf16);

} // namespace optiling