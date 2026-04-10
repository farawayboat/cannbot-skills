/**
* Copyright (c) 2026 Huawei Technologies Co., Ltd.
* This program is free software, you can redistribute it and/or modify it under the terms and conditions of
* CANN Open Software License Agreement Version 2.0 (the "License").
* Please refer to the License for details. You may not use this file except in compliance with the License.
* THIS SOFTWARE IS PROVIDED ON AN "AS IS" BASIS, WITHOUT WARRANTIES OF ANY KIND, EITHER EXPRESS OR IMPLIED,
* INCLUDING BUT NOT LIMITED TO NON-INFRINGEMENT, MERCHANTABILITY, OR FITNESS FOR A PARTICULAR PURPOSE.
* See LICENSE in the root of the software repository for the full text of the License.
*/

#include "kernel_operator.h"

constexpr int32_t BUFFER_NUM = 2;

class KernelSoftmaxV4 {
public:
    __aicore__ inline KernelSoftmaxV4() {}

    __aicore__ inline void Init(GM_ADDR x, GM_ADDR y,
                                int64_t totalRows, int64_t dimLength, int64_t dimLengthAlign,
                                int64_t formerNum, int64_t formerLength, int64_t tailLength)
    {
        int64_t blockIdx = AscendC::GetBlockIdx();
        int64_t rowOffset;

        if (blockIdx < formerNum) {
            this->blockRows = formerLength;
            rowOffset = formerLength * blockIdx;
        } else {
            this->blockRows = tailLength;
            int64_t tailIdx = blockIdx - formerNum;
            rowOffset = formerLength * formerNum + tailLength * tailIdx;
        }

        xGm.SetGlobalBuffer((__gm__ half *)x + rowOffset * dimLengthAlign,
                             this->blockRows * dimLengthAlign);
        yGm.SetGlobalBuffer((__gm__ half *)y + rowOffset * dimLengthAlign,
                             this->blockRows * dimLengthAlign);

        this->dimLength = dimLength;
        this->dimLengthAlign = dimLengthAlign;

        pipe.InitBuffer(inQueueX, BUFFER_NUM, dimLengthAlign * sizeof(half));
        pipe.InitBuffer(outQueueY, BUFFER_NUM, dimLengthAlign * sizeof(half));
        pipe.InitBuffer(fp32InBuf, dimLengthAlign * sizeof(float));
        pipe.InitBuffer(fp32OutBuf, dimLengthAlign * sizeof(float));
        pipe.InitBuffer(maxBuf, dimLengthAlign * sizeof(float));
        pipe.InitBuffer(sumBuf, 32);
        pipe.InitBuffer(backupBuf, dimLengthAlign * sizeof(float));
    }

    __aicore__ inline void Process()
    {
        for (int64_t row = 0; row < this->blockRows; ++row) {
            CopyIn(row);
            Compute(row);
            CopyOut(row);
        }
    }

private:
    __aicore__ inline void CopyIn(int64_t row)
    {
        AscendC::LocalTensor<half> xLocal = inQueueX.AllocTensor<half>();
        AscendC::DataCopy(xLocal, xGm[row * this->dimLengthAlign], this->dimLengthAlign);
        inQueueX.EnQue(xLocal);
    }

    __aicore__ inline void Compute(int64_t row)
    {
        AscendC::LocalTensor<half> xLocal = inQueueX.DeQue<half>();
        AscendC::LocalTensor<half> yLocal = outQueueY.AllocTensor<half>();

        AscendC::LocalTensor<float> fp32In = fp32InBuf.Get<float>();
        AscendC::LocalTensor<float> fp32Out = fp32OutBuf.Get<float>();
        AscendC::LocalTensor<float> maxVal = maxBuf.Get<float>();
        AscendC::LocalTensor<float> sumVal = sumBuf.Get<float>();
        AscendC::LocalTensor<float> backup = backupBuf.Get<float>();

        int32_t dimLen = static_cast<int32_t>(this->dimLength);
        int32_t dimLenAlign = static_cast<int32_t>(this->dimLengthAlign);

        // Step 1: 升精度 fp16/bf16 -> fp32
        AscendC::Cast(fp32In, xLocal, AscendC::RoundMode::CAST_NONE, dimLenAlign);

        // Step 2: ReduceMax 求最大值 (Level 2 API)
        // ReduceMax(dst, src, sharedTmpBuffer, count, calIndex)
        AscendC::ReduceMax<float>(maxVal, fp32In, backup, dimLen, false);
        float maxV = maxVal.GetValue(0);

        // Step 3: Sub: x - max (使用 Duplicate + Sub)
        AscendC::LocalTensor<float> scalarBuf = backupBuf.Get<float>();
        AscendC::Duplicate(scalarBuf, maxV, 1);
        AscendC::Sub(fp32In, fp32In, scalarBuf, dimLenAlign);

        // Step 4: Exp: exp(x - max)
        AscendC::Exp(fp32In, fp32In, dimLenAlign);

        // Step 5: ReduceSum 求和 (Level 2 API)
        // ReduceSum(dst, src, sharedTmpBuffer, count)
        AscendC::ReduceSum<float, true>(sumVal, fp32In, backup, dimLen);
        float sumV = sumVal.GetValue(0);

        // Step 6: Div: exp / sum (使用 Duplicate + Div)
        AscendC::Duplicate(scalarBuf, sumV, 1);
        AscendC::Div(fp32Out, fp32In, scalarBuf, dimLenAlign);

        // Step 7: 降精度 fp32 -> fp16/bf16
        AscendC::Cast(yLocal, fp32Out, AscendC::RoundMode::CAST_ROUND, dimLenAlign);

        inQueueX.FreeTensor(xLocal);
        outQueueY.EnQue<half>(yLocal);
    }

    __aicore__ inline void CopyOut(int64_t row)
    {
        AscendC::LocalTensor<half> yLocal = outQueueY.DeQue<half>();
        AscendC::DataCopy(yGm[row * this->dimLengthAlign], yLocal, this->dimLengthAlign);
        outQueueY.FreeTensor(yLocal);
    }

private:
    AscendC::TPipe pipe;
    AscendC::TQue<AscendC::TPosition::VECIN, BUFFER_NUM> inQueueX;
    AscendC::TQue<AscendC::TPosition::VECOUT, BUFFER_NUM> outQueueY;
    AscendC::TBuf<AscendC::TPosition::VECCALC> fp32InBuf;
    AscendC::TBuf<AscendC::TPosition::VECCALC> fp32OutBuf;
    AscendC::TBuf<AscendC::TPosition::VECCALC> maxBuf;
    AscendC::TBuf<AscendC::TPosition::VECCALC> sumBuf;
    AscendC::TBuf<AscendC::TPosition::VECCALC> backupBuf;
    AscendC::GlobalTensor<half> xGm, yGm;
    int64_t blockRows;
    int64_t dimLength;
    int64_t dimLengthAlign;
};

extern "C" __global__ __aicore__ void softmax_v4(GM_ADDR x, GM_ADDR y,
                                                  int64_t totalRows, int64_t dimLength,
                                                  int64_t dimLengthAlign,
                                                  int64_t formerNum, int64_t formerLength,
                                                  int64_t tailLength)
{
    KernelSoftmaxV4 op;
    op.Init(x, y, totalRows, dimLength, dimLengthAlign,
            formerNum, formerLength, tailLength);
    op.Process();
}
