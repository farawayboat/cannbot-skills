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
 * \file new_op.h
 * \brief Kernel 类定义，包含函数声明、结构定义、逻辑实现
 */

#ifndef NEW_OP_H
#define NEW_OP_H

#include "kernel_operator.h"
#include "kernel_tiling/kernel_tiling.h"
#include "new_op_tiling_data.h"
#include "new_op_tiling_key.h"

namespace NsNewOp {

using namespace AscendC;

constexpr int32_t BUFFER_NUM = 2;

// TODO: 定义 Kernel 类
template <typename T>
class NewOp
{
public:
    // 默认构造函数，__aicore__ 表示该函数在 AI Core 上运行
    __aicore__ inline NewOp(){};

    // 初始化函数，用于设置输入输出地址和 Tiling 切分信息计算
    __aicore__ inline void Init(GM_ADDR x, GM_ADDR y, const NewOpTilingData* tilingData);
    // 主处理函数，执行数据拷贝和计算
    __aicore__ inline void Process();

private:
    // 数据从 GM 拷贝到 LM 的函数
    __aicore__ inline void CopyIn(int32_t progress);
    // 数据从 LM 拷贝到 GM 的函数
    __aicore__ inline void CopyOut(int32_t progress);
    // 执行计算的函数
    __aicore__ inline void Compute(const int32_t dataLength);

private:
    // 管道对象，用于管理数据流（拷贝和计算的流水线）
    TPipe pipe;
    // 输入队列 X，从 GM 拷贝到 LM，BUFFER_NUM=2 开启 double buff 达到流水并行
    TQue<QuePosition::VECIN, BUFFER_NUM> inputQueueX;
    // 输出队列 Y，从 LM 拷贝到 GM
    TQue<QuePosition::VECOUT, BUFFER_NUM> outputQueueY;

    // 输入 X 的 GM 地址
    GlobalTensor<T> inputGMX;
    // 输出 Y 的 GM 地址
    GlobalTensor<T> outputGMY;

    // 总数据长度（每个核处理的部分）
    int64_t blockLength_ = 0;
    // 每个 block 被划分多少块
    int64_t tileNum_ = 0;
    // 每个 tile 处理数据长度
    uint32_t tileLength_ = 0;
};

template <typename T>
__aicore__ inline void NewOp<T>::Init(GM_ADDR x, GM_ADDR y, const NewOpTilingData* tilingData)
{
    // 3.1 初始化成员变量
    blockLength_ = tilingData->totalLength / AscendC::GetBlockNum();
    tileNum_ = tilingData->tileNum;
    tileLength_ = blockLength_ / tileNum_ / BUFFER_NUM;

    // 3.2 初始化 GM 地址
    inputGMX.SetGlobalBuffer((__gm__ T*)x + blockLength_ * AscendC::GetBlockIdx(), blockLength_);
    outputGMY.SetGlobalBuffer((__gm__ T*)y + blockLength_ * AscendC::GetBlockIdx(), blockLength_);

    // 3.3 初始化队列长度
    pipe.InitBuffer(inputQueueX, BUFFER_NUM, tileLength_ * sizeof(T));
    pipe.InitBuffer(outputQueueY, BUFFER_NUM, tileLength_ * sizeof(T));
}

template <typename T>
__aicore__ inline void NewOp<T>::CopyIn(int32_t progress)
{
    // 数据从 GM 搬入 LM
    AscendC::LocalTensor<T> xLocal = inputQueueX.AllocTensor<T>();
    AscendC::DataCopy(xLocal, inputGMX[progress * tileLength_], tileLength_);
    inputQueueX.EnQue(xLocal);
}

template <typename T>
__aicore__ inline void NewOp<T>::CopyOut(int32_t progress)
{
    // 数据从 LM 搬出到 GM
    AscendC::LocalTensor<T> yLocal = outputQueueY.DeQue<T>();
    AscendC::DataCopy(outputGMY[progress * tileLength_], yLocal, tileLength_);
    outputQueueY.FreeTensor(yLocal);
}

template <typename T>
__aicore__ inline void NewOp<T>::Compute(int32_t progress)
{
    // TODO: 实现计算逻辑
    AscendC::LocalTensor<T> xLocal = inputQueueX.DeQue<T>();
    AscendC::LocalTensor<T> yLocal = outputQueueY.AllocTensor<T>();

    // 示例：复制输入到输出
    AscendC::DataCopy(yLocal, xLocal, tileLength_);

    outputQueueY.EnQue<T>(yLocal);
    inputQueueX.FreeTensor(xLocal);
}

template <typename T>
__aicore__ inline void NewOp<T>::Process()
{
    // 计算当前核处理数据循环次数
    int32_t loopCount = tileNum_ * BUFFER_NUM;
    for (int32_t i = 0; i < loopCount; i++) {
        CopyIn(i);      // 数据搬入
        Compute(i);     // 计算
        CopyOut(i);     // 数据搬出
    }
}

} // namespace NsNewOp
#endif // NEW_OP_H
