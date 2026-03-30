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
 * \file new_op_tiling_data.h
 * \brief TilingData 结构体定义
 */

#ifndef NEW_OP_TILING_DATA_H
#define NEW_OP_TILING_DATA_H

#include <kernel_tiling/kernel_tiling.h>
// #include "mc2_tiling_struct.h" // 如有专用通信struct需求可补充

// 算子自身shape/类型/分块等业务相关信息
struct NewOpTilingInfo {
    int64_t totalLength;  // 总数据长度
    int64_t tileNum;      // 分块数量
    // ...可扩展其他与op密切相关的字段
};

// 通信相关算子统一增加通信配置：Mc2InitTiling & Mc2CcTiling
struct NewOpTilingData {
    Mc2InitTiling mc2InitTiling;   // 通信初始配置
    Mc2CcTiling mc2CcTiling;       // 通信分组/任务等
    NewOpTilingInfo newOpTilingInfo;          // 算子 shape、分块等主业务字段
};

#endif // NEW_OP_TILING_DATA_H
