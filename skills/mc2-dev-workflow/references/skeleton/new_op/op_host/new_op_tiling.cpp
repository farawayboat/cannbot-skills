/**
 * Copyright (c) 2025 Huawei Technologies Co., Ltd.
 * This program is free software, you can redistribute it and/or modify it under the terms and conditions of
 * CANN Open Software License Agreement Version 2.0 (the "License").
 * Please refer to the License for details. You may not use this file except in compliance with the License.
 * THIS SOFTWARE IS PROVIDED ON AN "AS IS" BASIS, WITHOUT WARRANTIES OF ANY KIND, EITHER EXPRESS OR IMPLIED,
 * INCLUDING BUT NOT LIMITED TO NON-INFRINGEMENT, MERCHANTABILITY, OR FITNESS FOR A PARTICULAR PURPOSE.
 * See LICENSE in the root of the software repository for the full text of the License.
 */

/*!
 * \file new_op_tiling.cpp
 * \brief Host 侧 Tiling 实现
 */

#include "log/log.h"
#include "util/math_util.h"
#include "tiling_base/tiling_util.h"
#include "tiling_base/tiling_templates_registry.h"
#include "../op_kernel/new_op_tiling_data.h"
#include "../op_kernel/new_op_tiling_key.h"

namespace optiling {

using namespace Ops::Transformer::OpTiling;

// TODO: 定义常量
const uint32_t BLOCK_DIM = 8;
const uint32_t WS_SYS_SIZE = 16U * 1024U * 1024U;

struct NewOpCompileInfo {};

// 获取平台信息
static ge::graphStatus GetPlatformInfo(gert::TilingContext* context, uint64_t& ubSize, int64_t& coreNum)
{
    fe::PlatFormInfos* platformInfoPtr = context->GetPlatformInfo();
    OP_CHECK_NULL_WITH_CONTEXT(context, platformInfoPtr);
    auto ascendcPlatform = platform_ascendc::PlatformAscendC(platformInfoPtr);
    coreNum = ascendcPlatform.GetCoreNumAiv();
    OP_CHECK_IF(coreNum == 0, OP_LOGE(context, "coreNum is 0"), return ge::GRAPH_FAILED);
    ascendcPlatform.GetCoreMemSize(platform_ascendc::CoreMemType::UB, ubSize);
    OP_CHECK_IF(ubSize == 0, OP_LOGE(context, "ubSize is 0"), return ge::GRAPH_FAILED);
    return ge::GRAPH_SUCCESS;
}

// TODO: 获取 shape 和属性信息
static ge::graphStatus GetShapeAttrsInfo(gert::TilingContext* context, int64_t& totalLength, ge::DataType& dataType)
{
    auto inputX = context->GetInputShape(0);
    OP_CHECK_NULL_WITH_CONTEXT(context, inputX);
    auto inputShapeX = EnsureNotScalar(inputX->GetStorageShape());

    totalLength = inputShapeX.GetShapeSize();

    auto inputDesc = context->GetInputDesc(0);
    OP_CHECK_NULL_WITH_CONTEXT(context, inputDesc);
    dataType = inputDesc->GetDataType();

    return ge::GRAPH_SUCCESS;
}

// Tiling 主入口
static ge::graphStatus NewOpTilingFunc(gert::TilingContext* context)
{
    // 1. 获取平台信息
    uint64_t ubSize;
    int64_t coreNum;
    OP_CHECK_IF(
        GetPlatformInfo(context, ubSize, coreNum) != ge::GRAPH_SUCCESS,
        OP_LOGE(context, "GetPlatformInfo error"),
        return ge::GRAPH_FAILED);

    // 2. 获取 shape、属性信息
    int64_t totalLength;
    ge::DataType dataType;
    OP_CHECK_IF(
        GetShapeAttrsInfo(context, totalLength, dataType) != ge::GRAPH_SUCCESS,
        OP_LOGE(context, "GetShapeAttrsInfo error"),
        return ge::GRAPH_FAILED);

    // 3. 设置 workspace
    size_t* currentWorkspace = context->GetWorkspaceSizes(1);
    OP_CHECK_NULL_WITH_CONTEXT(context, currentWorkspace);
    currentWorkspace[0] = WS_SYS_SIZE;

    // 4. 设置 TilingData
    NewOpTilingData* tiling = context->GetTilingData<NewOpTilingData>();
    OP_CHECK_NULL_WITH_CONTEXT(context, tiling);
    OP_CHECK_IF(
        memset_s(tiling, sizeof(NewOpTilingData), 0, sizeof(NewOpTilingData)) != EOK,
        OP_LOGE(context, "set tiling data error"),
        return ge::GRAPH_FAILED);
    tiling->totalLength = totalLength;

    // 5. 设置 BlockDim
    context->SetBlockDim(coreNum);

    // 6. 设置 TilingKey（强烈推荐：所有 kernel dispatch 相关参数均参数化，避免魔数和硬分支！）
    // 请严格参照 op_kernel/new_op_tiling_key.h 中 ASCENDC_TPL_ARGS_DECL 宏参数顺序及命名：
    // - DTYPE_X, DTYPE_Y, DTYPE_Z, LAYOUT, BATCH, IS_SPLIT, ...
    // 详细说明见: ../op_kernel/new_op_tiling_key.h 以及 SKILL.md （含链接至官方CANN宏参数文档）

    int dtype_x = ...;    // 填充：从 context->GetInputDesc(0)->GetDataType() 等获取（见 header 参数声明）
    int dtype_y = ...;    // 例如：context->GetInputDesc(1)->GetDataType()，或结合属性/推断得到
    int dtype_z = ...;    // context->GetOutputDesc(0)->GetDataType()
    int layout = ...;     // context->GetInputDesc(0)->GetFormat()，或由 shape 信息推断
    uint32_t batch = ...; // context->GetInputShape(0)->GetDim(0) 等
    bool is_split = ...;  // 如支持 split/分块，结合属性或 shape 判断，否则填默认值
    // ...如有更多 kernel dispatch 相关参数，依次添加，并确保与 header 保持一致顺序

    // 推荐：所有参数均作为 GET_TPL_TILING_KEY(...) 的 arguments，顺序/命名与 header 完全对应
    uint64_t tilingKey = GET_TPL_TILING_KEY(dtype_x, dtype_y, dtype_z, layout, batch, is_split /*, ...*/);
    context->SetTilingKey(tilingKey);

    // [自动化与人工开发说明]:
    // 1. 严格保证参数顺序与 new_op_tiling_key.h → ASCENDC_TPL_ARGS_DECL 中一致
    // 2. 各参数含义/归集方式参见 SKILL.md 及 https://www.hiascend.com/document/detail/zh/CANNCommunityEdition/900beta1/opdevg/Ascendcopdevg/atlas_ascendc_10_00025.html
    // 3. 新增 kernel 分支策略，务必新增/调整 TilingKey 参数和 header 一致

    return ge::GRAPH_SUCCESS;
}

static ge::graphStatus TilingParseForNewOp([[maybe_unused]] gert::TilingParseContext* context)
{
    return ge::GRAPH_SUCCESS;
}

// Tiling 注册
IMPL_OP_OPTILING(NewOp)
    .Tiling(NewOpTilingFunc)
    .TilingParse<NewOpCompileInfo>(TilingParseForNewOp);

} // namespace optiling
