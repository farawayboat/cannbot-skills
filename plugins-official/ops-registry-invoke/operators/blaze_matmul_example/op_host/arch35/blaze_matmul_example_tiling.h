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
 * \file blaze_matmul_example_tiling.h
 * \brief BlazeMatmulExample 算子 Host 侧 Tiling 数据结构定义（arch35 架构）
 *
 * 引用 kernel 侧的 TilingData 定义，避免重复定义导致类型冲突。
 */

#ifndef _BLAZE_MATMUL_EXAMPLE_TILING_H_
#define _BLAZE_MATMUL_EXAMPLE_TILING_H_

#include "../../op_kernel/arch35/blaze_matmul_example_tiling_data.h"

#endif