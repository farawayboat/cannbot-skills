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
#ifndef KERNEL_COMMON_H
#define KERNEL_COMMON_H

__aicore__ inline uint32_t CeilDiv32(uint32_t a, uint32_t b)
{
<<<<<<< HEAD
=======
    if (b == 0) { return 0; }
>>>>>>> 9fba4bf (重构并合并 yangxiaojun0126 的 14 个提交)
    return (a + b - 1) / b;
}

template<typename T>
__aicore__ inline void CopyTiling(T *tiling, GM_ADDR tilingGM)
{
    int32_t *ptr = reinterpret_cast<int32_t *>(tiling);
    auto tiling32 = reinterpret_cast<__gm__ int32_t *>(tilingGM);
    for (size_t i = 0; i < sizeof(T) / sizeof(int32_t); ++i, ++ptr) {
        *ptr = *(tiling32 + i);
    }
}

#endif // KERNEL_COMMON_H
