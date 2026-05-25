#ifndef CONV2D_TILING_H
#define CONV2D_TILING_H

#include "conv2d_tiling_data.h"

static constexpr uint32_t BLOCK_SIZE = 32;
static constexpr uint32_t CUBE_K0_FP16 = 16;
static constexpr uint32_t CUBE_N0 = 16;
static constexpr uint32_t CUBE_M0 = 16;

constexpr uint32_t CeilDiv(uint32_t a, uint32_t b) { return (a + b - 1) / b; }
constexpr uint32_t AlignUp(uint32_t a, uint32_t b) { return CeilDiv(a, b) * b; }

void ComputeConv2DGroupTiling(const Conv2DParams& params,
                              Conv2DTilingData& tiling,
                              uint32_t coreNum);

constexpr uint32_t ConstMin(uint32_t a, uint32_t b) { return a < b ? a : b; }

constexpr uint32_t ConstMaxHoSpan(uint32_t m, uint32_t wout)
{
    if (m == 0) return 0;
    return CeilDiv(m + wout - 1, wout);
}

constexpr uint32_t ConstInferHiL1(uint32_t hoL1, uint32_t orgHi, uint32_t kh,
                                   uint32_t strideH, uint32_t dilationH)
{
    uint32_t dilatedKH = (kh - 1) * dilationH + 1;
    uint32_t hiL1 = (hoL1 - 1) * strideH + dilatedKH;
    return hiL1 < orgHi ? hiL1 : orgHi;
}

constexpr uint32_t ConstCalcAL1Size(uint32_t hoL1, uint32_t orgHi, uint32_t orgWi,
                                     uint32_t cinAligned, uint32_t kh,
                                     uint32_t strideH, uint32_t dilationH, uint32_t pb)
{
    uint32_t hiL1 = ConstInferHiL1(hoL1, orgHi, kh, strideH, dilationH);
    return hiL1 * orgWi * cinAligned * 2 * pb;
}

constexpr uint32_t ConstCalcBL1Size(uint32_t nBL1, uint32_t kBL1, uint32_t pb)
{
    return kBL1 * nBL1 * 2 * pb;
}

constexpr Conv2DTilingData ComputeConstexprTiling(Conv2DParams p, uint32_t coreNum)
{
    constexpr uint32_t L1_SIZE  = 512 * 1024;
    constexpr uint32_t L0A_SIZE =   64 * 1024;
    constexpr uint32_t L0B_SIZE =   64 * 1024;
    constexpr uint32_t L0C_SIZE =  256 * 1024;
    constexpr uint32_t N0 = CUBE_N0;
    constexpr uint32_t M0 = CUBE_M0;
    constexpr uint32_t K0 = CUBE_K0_FP16;
    constexpr uint32_t FMAP_DTYPE_SIZE   = 2;
    constexpr uint32_t WEIGHT_DTYPE_SIZE = 2;
    constexpr uint32_t MAD_DTYPE_SIZE    = 4;

    Conv2DTilingData t{};

    uint32_t hout = (p.hin + p.padTop + p.padBottom -
                     p.dilationH * (p.kh - 1) - 1) / p.strideH + 1;
    uint32_t wout = (p.win + p.padLeft + p.padRight -
                     p.dilationW * (p.kw - 1) - 1) / p.strideW + 1;

    uint32_t ciPerGroup = p.cin / p.groups;
    uint32_t coPerGroup = p.cout / p.groups;

    uint32_t enlarge = 16;
    if (p.groups < enlarge) enlarge = p.groups;

    uint32_t cinOpt  = ciPerGroup * enlarge;
    uint32_t coutOpt = coPerGroup * enlarge;
    uint32_t groupOpt = CeilDiv(p.groups, enlarge);

    uint32_t cinAligned  = AlignUp(cinOpt, K0);
    uint32_t coutAligned = AlignUp(coutOpt, N0);

    uint32_t M = hout * wout;

    t.convRunInfo.hin = p.hin; t.convRunInfo.win = p.win; t.convRunInfo.hout = hout; t.convRunInfo.wout = wout;
    t.convRunInfo.batch = p.batch; t.convRunInfo.cin = p.cin; t.convRunInfo.cout = p.cout;
    t.convRunInfo.kh = p.kh; t.convRunInfo.kw = p.kw;
    t.convRunInfo.strideH = p.strideH; t.convRunInfo.strideW = p.strideW;
    t.convRunInfo.dilationH = p.dilationH; t.convRunInfo.dilationW = p.dilationW;
    t.convRunInfo.padTop = p.padTop; t.convRunInfo.padLeft = p.padLeft;
    t.convApiTiling.padTop = p.padTop; t.convApiTiling.padBottom = p.padBottom;
    t.convApiTiling.padLeft = p.padLeft; t.convApiTiling.padRight = p.padRight;

    t.convApiTiling.orgHi = p.hin; t.convApiTiling.orgWi = p.win;
    t.convApiTiling.orgHo = hout; t.convApiTiling.orgWo = wout;
    t.convApiTiling.orgHixWi = (uint64_t)p.hin * p.win;
    t.convApiTiling.orgCi = p.cin; t.convApiTiling.orgCo = p.cout;

    t.convRunInfo.groups = p.groups; t.convRunInfo.enlarge = enlarge;
    t.convRunInfo.cinOpt = cinOpt; t.convRunInfo.coutOpt = coutOpt;
    t.convRunInfo.groupOpt = groupOpt;

    uint32_t mAligned = AlignUp(M, M0);
    uint32_t groupOptPerCore = (groupOpt >= 2) ? 2U : 1U;
    t.convApiTiling.singleCoreGroupOpt = groupOptPerCore;
    uint32_t groupDimVal = CeilDiv(groupOpt, groupOptPerCore);
    uint32_t batchDim = ConstMin(p.batch, coreNum / groupDimVal);
    if (batchDim == 0) batchDim = 1;
    uint32_t totalBlocks = batchDim * groupDimVal;

    uint32_t mDim = 1;
    if (totalBlocks < coreNum) {
        mDim = ConstMin(coreNum / totalBlocks, CeilDiv(mAligned, M0));
        if (mDim == 0) mDim = 1;
    }
    totalBlocks *= mDim;
    uint32_t usedCores = ConstMin(totalBlocks, coreNum);

    t.convRunInfo.batchDim = batchDim;
    t.convRunInfo.groupDim = groupDimVal; t.convRunInfo.nDim = 1;
    t.convRunInfo.hoDim = mDim; t.convRunInfo.woDim = 1;

    uint32_t singleCoreM = AlignUp(CeilDiv(M, mDim), M0);
    if (singleCoreM > mAligned) singleCoreM = mAligned;

    t.convApiTiling.singleCoreBatch = 1;
    t.convApiTiling.singleCoreHo = singleCoreM;
    t.convApiTiling.singleCoreWo = wout;
    t.convApiTiling.singleCoreCi = cinOpt; t.convApiTiling.singleCoreCo = coutOpt;

    uint32_t kTotal = cinAligned * p.kh * p.kw;

    uint32_t nL0 = ConstMin(coutAligned, N0);
    uint32_t mL0Max_A = L0A_SIZE / (K0 * FMAP_DTYPE_SIZE);
    uint32_t mL0Max_C = L0C_SIZE / (nL0 * MAD_DTYPE_SIZE);
    uint32_t mL0Max   = ConstMin(mL0Max_A, mL0Max_C);
    uint32_t mL0 = ConstMin(singleCoreM, AlignUp(ConstMin(mL0Max, singleCoreM), M0));
    if (mL0 == 0) mL0 = M0;

    uint32_t kL0Max_A = L0A_SIZE / (AlignUp(mL0, M0) * FMAP_DTYPE_SIZE);
    uint32_t kL0Max_B = L0B_SIZE / (AlignUp(nL0, N0) * WEIGHT_DTYPE_SIZE);
    uint32_t kL0Max   = ConstMin(kL0Max_A, kL0Max_B);
    uint32_t kL0 = ConstMin(AlignUp(kTotal, K0), AlignUp(ConstMin(kL0Max, kTotal), K0));
    if (kL0 == 0) kL0 = K0;

    while (mL0 > M0) {
        uint32_t al0 = AlignUp(mL0, M0) * AlignUp(kL0, K0) * FMAP_DTYPE_SIZE;
        uint32_t bl0 = AlignUp(kL0, K0) * AlignUp(nL0, N0) * WEIGHT_DTYPE_SIZE;
        uint32_t cl0 = AlignUp(mL0, M0) * AlignUp(nL0, N0) * MAD_DTYPE_SIZE;
        if (al0 <= L0A_SIZE && bl0 <= L0B_SIZE && cl0 <= L0C_SIZE) break;
        mL0 -= M0;
    }

    t.convApiTiling.hoL0 = mL0; t.convApiTiling.kL0 = kL0; t.convApiTiling.nL0 = nL0;
    uint32_t hoL0Span = ConstMaxHoSpan(mL0, wout) > 0 ? ConstMaxHoSpan(mL0, wout) : 1;
    t.convApiTiling.woL0 = wout;

    uint32_t kernelHxW = p.kh * p.kw;
    uint32_t kAL1 = cinAligned * kernelHxW;
    uint32_t kBL1 = cinAligned * kernelHxW;
    uint32_t nBL1 = coutAligned;

    uint32_t weightSize = ConstCalcBL1Size(nBL1, kBL1, 1);
    uint32_t remainL1 = (L1_SIZE > weightSize) ? (L1_SIZE - weightSize) : 0;

    uint32_t mAL1 = singleCoreM;
    uint32_t pbAL1 = 2;

    while (mAL1 > mL0) {
        uint32_t hoL1 = ConstMaxHoSpan(mAL1, wout);
        if (hoL1 == 0) hoL1 = 1;
        uint32_t aL1 = ConstCalcAL1Size(hoL1, p.hin, p.win, cinAligned,
                                         p.kh, p.strideH, p.dilationH, pbAL1);
        if (aL1 <= remainL1) break;
        mAL1 -= mL0;
    }
    if (mAL1 < mL0) mAL1 = mL0;
    if (mAL1 > singleCoreM) mAL1 = singleCoreM;
    mAL1 = AlignUp(mAL1, M0);

    uint32_t hoL1 = ConstMaxHoSpan(mAL1, wout);
    if (hoL1 == 0) hoL1 = 1;
    if (hoL1 > hout) hoL1 = hout;

    t.convApiTiling.hoL1 = mAL1; t.convApiTiling.woL1 = wout;
    t.convApiTiling.kAL1 = kAL1; t.convApiTiling.kBL1 = kBL1; t.convApiTiling.nBL1 = nBL1;
    t.convApiTiling.multiNBL1 = CeilDiv(nBL1, nL0);
    t.convApiTiling.pBufferFlag = 0x0F;

    t.convApiTiling.cinAInCore     = cinAligned;
    t.convApiTiling.cinATailInCore = cinAligned;
    t.convApiTiling.mStep          = CeilDiv(mL0, M0);
    t.convApiTiling.kStep          = CeilDiv(kL0, K0);
    t.convApiTiling.nStep          = CeilDiv(nL0, N0);
    t.convApiTiling.fmapKStride    = t.convApiTiling.mStep;
    t.convApiTiling.weightKStride  = 1;
    t.convApiTiling.nL1DivBlockSize = nBL1 / (BLOCK_SIZE / FMAP_DTYPE_SIZE);
    t.convApiTiling.cinOffsetBlockInGM = cinOpt * p.hin * p.win;
    t.convApiTiling.coutOffsetBlock = ciPerGroup * kernelHxW;

    uint32_t hiAL1 = ConstInferHiL1(hoL1, p.hin, p.kh, p.strideH, p.dilationH);
    t.convApiTiling.aL1SpaceSize = hiAL1 * p.win * cinAligned * FMAP_DTYPE_SIZE;

    t.convApiTiling.kernelH = p.kh; t.convApiTiling.kernelW = p.kw; t.convApiTiling.kernelHxkernelW = kernelHxW;

    // L0 pingpong search
    {
        constexpr uint32_t PP = 2;
        constexpr uint32_t MIN_KL0 = 3 * K0;
        uint32_t kTotalAligned = AlignUp(kTotal, K0);

        mL0 = M0; kL0 = K0;
        for (uint32_t tryK = kTotalAligned; tryK >= MIN_KL0; tryK -= K0) {
            uint32_t maxM = (L0A_SIZE / (PP * FMAP_DTYPE_SIZE)) / tryK;
            maxM = (maxM / M0) * M0;
            if (maxM > singleCoreM) maxM = (singleCoreM / M0) * M0;
            if (maxM >= M0 && maxM > mL0) {
                mL0 = maxM;
                kL0 = tryK;
            }
        }

        t.convApiTiling.hoL0 = mL0; t.convApiTiling.kL0 = kL0;

        t.convApiTiling.hoL1 = mAL1;
        uint32_t hoL1Fix = ConstMaxHoSpan(mAL1, wout);
        if (hoL1Fix == 0) hoL1Fix = 1;
        if (hoL1Fix > hout) hoL1Fix = hout;

        t.convApiTiling.mStep = CeilDiv(mL0, M0);
        t.convApiTiling.kStep = CeilDiv(kL0, K0);

        uint32_t hiAL1Fix = ConstInferHiL1(hoL1Fix, p.hin, p.kh,
            p.strideH, p.dilationH);
        t.convApiTiling.aL1SpaceSize = hiAL1Fix * p.win * cinAligned * FMAP_DTYPE_SIZE;
    }

    t.convApiTiling.iterateMNOrder = 0;
    t.convRunInfo.hasBias        = 1;

    return t;
}

#endif  // CONV2D_TILING_H
