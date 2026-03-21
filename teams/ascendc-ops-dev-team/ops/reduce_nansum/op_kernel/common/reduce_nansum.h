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
 * \file reduce_nansum.h
 * \brief ReduceNansum 主头文件 — 包含所有分支的 Kernel 实现
 */
#ifndef REDUCE_NANSUM_H
#define REDUCE_NANSUM_H

#include "reduce_nansum_ar_fullload.h"
#include "reduce_nansum_ar_colsplit.h"
#include "reduce_nansum_ara_fullload.h"
#include "reduce_nansum_ara_rowsplit.h"

#endif // REDUCE_NANSUM_H
