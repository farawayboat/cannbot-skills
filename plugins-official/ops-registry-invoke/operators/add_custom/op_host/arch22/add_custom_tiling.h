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
 * \file add_custom_tiling.h
 * \brief AddCustom Tiling 数据结构头文件（Host 侧）
 *
 * 供 op_host 侧 tiling 实现引用，与 op_kernel 侧 add_custom_tiling_data.h 定义一致。
 * Host 侧通过 GetTilingData<AddCustomTilingData>() 获取 TilingData 空间。
 */

#ifndef ADD_CUSTOM_TILING_H
#define ADD_CUSTOM_TILING_H

#include "../../op_kernel/arch22/add_custom_tiling_data.h"

#endif // ADD_CUSTOM_TILING_H
