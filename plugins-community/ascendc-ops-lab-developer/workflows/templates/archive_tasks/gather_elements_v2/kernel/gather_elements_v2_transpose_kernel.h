<<<<<<< HEAD
=======
/*
 * Copyright (c) 2026 Huawei Technologies Co., Ltd.
 * This program is free software, you can redistribute it and/or modify it under the terms and conditions of
 * CANN Open Software License Agreement Version 2.0 (the "License").
 * Please refer to the License for details. You may not use this file except in compliance with the License.
 * THIS SOFTWARE IS PROVIDED ON AN "AS IS" BASIS, WITHOUT WARRANTIES OF ANY KIND, EITHER EXPRESS OR IMPLIED,
 * INCLUDING BUT NOT LIMITED TO NON-INFRINGEMENT, MERCHANTABILITY, OR FITNESS FOR A PARTICULAR PURPOSE.
 * See LICENSE in the root of the software repository for the full text of the License.
 */

>>>>>>> 9fba4bf (重构并合并 yangxiaojun0126 的 14 个提交)
#pragma once

#include "gather_elements_v2_common_kernel.h"

template <typename DataType>
class GatherElementsV2TransposeKernel : public GatherElementsV2CommonKernel<DataType> {
public:
    __aicore__ inline void Process()
    {
        if ASCEND_IS_AIV {
            const GatherElementsV2KernelTiling &tiling = this->Tiling();
            const int coreIdx = AscendC::GetBlockIdx() / AscendC::GetSubBlockNum();
            const int subBlockIdx = AscendC::GetSubBlockIdx();

            for (int localIdx = 0; localIdx < tiling.tasksPerCore; ++localIdx) {
                const int bx = coreIdx * tiling.tasksPerCore + localIdx;
                if (bx >= this->BlockCount()) {
                    continue;
                }

                const int rowBase = bx * tiling.blockM + subBlockIdx * tiling.subBlockM;
                for (int row = 0; row < this->SubBlockRows(); ++row) {
                    const int rowIdx = rowBase + row;
                    if (rowIdx < tiling.M) {
                        const int32_t xRowIdx = this->ResolveXRowFromMap(rowIdx);
                        this->ProcessGatherRow(rowIdx, xRowIdx);
                    }
                }
            }
        }
    }
};
