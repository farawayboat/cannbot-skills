// Conv2D Group/Depthwise Tiling for 310P (dav-3510), FP16.
//
// OPT_GROUP + M_MODE + Preload path.
// Derived from conv2d_depthwise_group tiling with the conv-gen simplification.

#include "conv2d_tiling.h"

#include <algorithm>
#include <cstring>

static constexpr uint32_t L1_SIZE  = 512 * 1024;  // 512 KB (310P per-core)
static constexpr uint32_t L0A_SIZE =   64 * 1024;
static constexpr uint32_t L0B_SIZE =   64 * 1024;
static constexpr uint32_t L0C_SIZE =  256 * 1024;

static constexpr uint32_t N0                = CUBE_N0;
static constexpr uint32_t M0                = CUBE_M0;
static constexpr uint32_t K0                = CUBE_K0_FP16;
static constexpr uint32_t FMAP_DTYPE_SIZE   = 2;  // fp16
static constexpr uint32_t WEIGHT_DTYPE_SIZE = 2;
static constexpr uint32_t MAD_DTYPE_SIZE    = 4;  // fp32 accumulator in CL0

static uint32_t MaxHoSpan(uint32_t m, uint32_t wout)
{
    if (m == 0) return 0;
    return CeilDiv(m + wout - 1, wout);
}

static uint32_t InferHiL1(uint32_t hoL1, uint32_t orgHi, uint32_t kh,
                          uint32_t strideH, uint32_t dilationH)
{
    uint32_t dilatedKH = (kh - 1) * dilationH + 1;
    uint32_t hiL1 = (hoL1 - 1) * strideH + dilatedKH;
    return std::min(hiL1, orgHi);
}

static uint32_t CalcAL1Size(uint32_t hoL1, uint32_t orgHi, uint32_t orgWi,
                            uint32_t cinAligned, uint32_t kh,
                            uint32_t strideH, uint32_t dilationH, uint32_t pb)
{
    uint32_t hiL1 = InferHiL1(hoL1, orgHi, kh, strideH, dilationH);
    return hiL1 * orgWi * cinAligned * FMAP_DTYPE_SIZE * pb;
}

static uint32_t CalcBL1Size(uint32_t nBL1, uint32_t kBL1, uint32_t pb)
{
    return kBL1 * nBL1 * WEIGHT_DTYPE_SIZE * pb;
}

void ComputeConv2DGroupTiling(const Conv2DParams& params,
                              Conv2DTilingData& tiling,
                              uint32_t coreNum)
{
    std::memset(&tiling, 0, sizeof(tiling));

    uint32_t hout = (params.hin + params.padTop + params.padBottom -
                     params.dilationH * (params.kh - 1) - 1) / params.strideH + 1;
    uint32_t wout = (params.win + params.padLeft + params.padRight -
                     params.dilationW * (params.kw - 1) - 1) / params.strideW + 1;

    uint32_t ciPerGroup = params.cin / params.groups;
    uint32_t coPerGroup = params.cout / params.groups;

    // OPT_GROUP: pack ENLARGE groups into K dimension.
    // Choose enlarge = 16 (one block) for depthwise (ciPerGroup=1).
    uint32_t enlarge = 16;
    if (params.groups < enlarge) enlarge = params.groups;

    uint32_t cinOpt  = ciPerGroup * enlarge;
    uint32_t coutOpt = coPerGroup * enlarge;
    uint32_t groupOpt = CeilDiv(params.groups, enlarge);

    uint32_t cinAligned  = AlignUp(cinOpt, K0);
    uint32_t coutAligned = AlignUp(coutOpt, N0);

    uint32_t M = hout * wout;

    // --- Basic shape info ---
    tiling.convRunInfo.hin  = params.hin;
    tiling.convRunInfo.win  = params.win;
    tiling.convRunInfo.hout = hout;
    tiling.convRunInfo.wout = wout;
    tiling.convRunInfo.batch = params.batch;
    tiling.convRunInfo.cin   = params.cin;
    tiling.convRunInfo.cout  = params.cout;
    tiling.convRunInfo.kh = params.kh;
    tiling.convRunInfo.kw = params.kw;
    tiling.convRunInfo.strideH   = params.strideH;
    tiling.convRunInfo.strideW   = params.strideW;
    tiling.convRunInfo.dilationH = params.dilationH;
    tiling.convRunInfo.dilationW = params.dilationW;
    tiling.convRunInfo.padTop    = params.padTop;
    tiling.convRunInfo.padLeft   = params.padLeft;
    tiling.convApiTiling.padTop    = params.padTop;
    tiling.convApiTiling.padBottom = params.padBottom;
    tiling.convApiTiling.padLeft   = params.padLeft;
    tiling.convApiTiling.padRight  = params.padRight;

    tiling.convApiTiling.orgHi    = params.hin;
    tiling.convApiTiling.orgWi    = params.win;
    tiling.convApiTiling.orgHo    = hout;
    tiling.convApiTiling.orgWo    = wout;
    tiling.convApiTiling.orgHixWi = (uint64_t)params.hin * params.win;
    tiling.convApiTiling.orgCi = params.cin;
    tiling.convApiTiling.orgCo = params.cout;

    // --- Group params ---
    tiling.convRunInfo.groups     = params.groups;
    tiling.convRunInfo.enlarge    = enlarge;
    tiling.convRunInfo.cinOpt     = cinOpt;
    tiling.convRunInfo.coutOpt    = coutOpt;
    tiling.convRunInfo.groupOpt   = groupOpt;
    // ciPerGroup: computed at runtime: cin/groups
    // coPerGroup: computed at runtime: cout/groups

    // --- Multi-core split: batch * groupOpt * M ---
    // OPT_GROUP M_MODE NCHW: blockIdx = batchDim * groupDim * hoDim
    // Pack multiple groupOpt per core for multi-groupOpt support.
    uint32_t mAligned = AlignUp(M, M0);
    uint32_t groupOptPerCore = (groupOpt >= 2) ? 2U : 1U;
    tiling.convApiTiling.singleCoreGroupOpt = groupOptPerCore;
    uint32_t groupDimVal = CeilDiv(groupOpt, groupOptPerCore);
    uint32_t batchDim = std::min(params.batch, coreNum / groupDimVal);
    if (batchDim == 0) batchDim = 1;
    uint32_t totalBlocks = batchDim * groupDimVal;

    uint32_t mDim = 1;
    if (totalBlocks < coreNum) {
        mDim = std::min(coreNum / totalBlocks, CeilDiv(mAligned, M0));
        if (mDim == 0) mDim = 1;
    }
    totalBlocks *= mDim;
    uint32_t usedCores = std::min(totalBlocks, coreNum);

    // usedCoreNum computed at runtime
    tiling.convRunInfo.batchDim = batchDim;
    tiling.convRunInfo.groupDim = groupDimVal;
    tiling.convRunInfo.nDim  = 1;
    tiling.convRunInfo.hoDim = mDim;
    tiling.convRunInfo.woDim = 1;

    uint32_t singleCoreM = AlignUp(CeilDiv(M, mDim), M0);
    if (singleCoreM > mAligned) singleCoreM = mAligned;

    tiling.convApiTiling.singleCoreBatch = 1;
    // singleCoreBatchCount computed at runtime
    tiling.convApiTiling.singleCoreHo     = singleCoreM;
    tiling.convApiTiling.singleCoreHo    = singleCoreM;
    tiling.convApiTiling.singleCoreWo    = wout;
    tiling.convApiTiling.singleCoreCi    = cinOpt;
    tiling.convApiTiling.singleCoreCo    = coutOpt;

    // --- L0 Tiling ---
    uint32_t kTotal = cinAligned * params.kh * params.kw;

    uint32_t nL0 = std::min(coutAligned, (uint32_t)N0);
    uint32_t mL0Max_A = L0A_SIZE / (K0 * FMAP_DTYPE_SIZE);
    uint32_t mL0Max_C = L0C_SIZE / (nL0 * MAD_DTYPE_SIZE);
    uint32_t mL0Max   = std::min(mL0Max_A, mL0Max_C);
    uint32_t mL0 = std::min(singleCoreM, AlignUp(std::min(mL0Max, singleCoreM), M0));
    if (mL0 == 0) mL0 = M0;

    uint32_t kL0Max_A = L0A_SIZE / (AlignUp(mL0, M0) * FMAP_DTYPE_SIZE);
    uint32_t kL0Max_B = L0B_SIZE / (AlignUp(nL0, N0) * WEIGHT_DTYPE_SIZE);
    uint32_t kL0Max   = std::min(kL0Max_A, kL0Max_B);
    uint32_t kL0 = std::min(AlignUp(kTotal, K0), AlignUp(std::min(kL0Max, kTotal), K0));
    if (kL0 == 0) kL0 = K0;

    while (mL0 > M0) {
        uint32_t al0 = AlignUp(mL0, M0) * AlignUp(kL0, K0) * FMAP_DTYPE_SIZE;
        uint32_t bl0 = AlignUp(kL0, K0) * AlignUp(nL0, N0) * WEIGHT_DTYPE_SIZE;
        uint32_t cl0 = AlignUp(mL0, M0) * AlignUp(nL0, N0) * MAD_DTYPE_SIZE;
        if (al0 <= L0A_SIZE && bl0 <= L0B_SIZE && cl0 <= L0C_SIZE) break;
        mL0 -= M0;
    }

    tiling.convApiTiling.hoL0  = mL0;
    tiling.convApiTiling.kL0  = kL0;
    tiling.convApiTiling.nL0  = nL0;
    tiling.convApiTiling.woL0 = wout;

    // --- L1 Tiling ---
    // OPT_GROUP + Preload → FULLLOAD_BL1, AL1 pingpong open.
    uint32_t kernelHxW = params.kh * params.kw;
    uint32_t kAL1 = cinAligned * kernelHxW;
    uint32_t kBL1 = cinAligned * kernelHxW;
    uint32_t nBL1 = coutAligned;

    uint32_t weightSize = CalcBL1Size(nBL1, kBL1, 1);
    uint32_t remainL1 = (L1_SIZE > weightSize) ? (L1_SIZE - weightSize) : 0;

    uint32_t mAL1 = singleCoreM;
    uint32_t pbAL1 = 2;  // AL1 pingpong open

    while (mAL1 > mL0) {
        uint32_t hoL1 = MaxHoSpan(mAL1, wout);
        if (hoL1 == 0) hoL1 = 1;
        uint32_t aL1 = CalcAL1Size(hoL1, params.hin, params.win, cinAligned,
                                    params.kh, params.strideH, params.dilationH, pbAL1);
        if (aL1 <= remainL1) break;
        mAL1 -= mL0;
    }
    if (mAL1 < mL0) mAL1 = mL0;
    if (mAL1 > singleCoreM) mAL1 = singleCoreM;
    mAL1 = AlignUp(mAL1, M0);

    uint32_t hoL1 = MaxHoSpan(mAL1, wout);
    if (hoL1 == 0) hoL1 = 1;
    if (hoL1 > hout) hoL1 = hout;

    tiling.convApiTiling.hoL1 = mAL1;
    tiling.convApiTiling.woL1 = wout;
    tiling.convApiTiling.kAL1 = kAL1;
    tiling.convApiTiling.kBL1 = kBL1;
    tiling.convApiTiling.nBL1 = nBL1;
    tiling.convApiTiling.multiNBL1 = CeilDiv(nBL1, nL0);

    // PingPong: AL1 open (bit0), BL1 closed; all L0 open.
    tiling.convApiTiling.pBufferFlag = 0x0F;  // AL1+BL1+AL0+BL0 double-buffered, CL0 single

    // --- Derived values ---
    tiling.convApiTiling.cinAInCore     = cinAligned;
    tiling.convApiTiling.cinATailInCore = cinAligned;
    tiling.convApiTiling.mStep          = CeilDiv(mL0, M0);
    tiling.convApiTiling.kStep          = CeilDiv(kL0, K0);
    tiling.convApiTiling.nStep          = CeilDiv(nL0, N0);
    tiling.convApiTiling.fmapKStride    = tiling.convApiTiling.mStep;
    tiling.convApiTiling.weightKStride  = 1;
    tiling.convApiTiling.nL1DivBlockSize = nBL1 / (BLOCK_SIZE / FMAP_DTYPE_SIZE);
    tiling.convApiTiling.cinOffsetBlockInGM = cinOpt * params.hin * params.win;
    tiling.convApiTiling.coutOffsetBlock = ciPerGroup * kernelHxW;

    uint32_t hiAL1 = InferHiL1(hoL1, params.hin, params.kh,
                                params.strideH, params.dilationH);
    tiling.convApiTiling.aL1SpaceSize = hiAL1 * params.win * cinAligned * FMAP_DTYPE_SIZE;

    tiling.convApiTiling.kernelH   = params.kh;
    tiling.convApiTiling.kernelW   = params.kw;
    tiling.convApiTiling.kernelHxkernelW = kernelHxW;

    // L0 pingpong tiling: double-buffered L0A/L0B queues.
    // Each L0 queue uses 2x memory for two slots. Search for (mL0, kL0)
    // maximizing mL0 to reduce M iterations, while staying within L0 limits.
    // Require kL0 >= 3*K0 for cube efficiency.
    {
        constexpr uint32_t PP = 2;  // pingpong factor: 2 slots per queue
        constexpr uint32_t MIN_KL0 = 3 * K0;
        uint32_t kTotalAligned = AlignUp(kTotal, K0);

        mL0 = M0;
        kL0 = K0;
        for (uint32_t tryK = kTotalAligned; tryK >= MIN_KL0; tryK -= K0) {
            uint32_t maxM = (L0A_SIZE / (PP * FMAP_DTYPE_SIZE)) / tryK;
            maxM = (maxM / M0) * M0;  // align down to M0
            if (maxM > singleCoreM) maxM = (singleCoreM / M0) * M0;
            if (maxM >= M0 && maxM > mL0) {
                mL0 = maxM;
                kL0 = tryK;
            }
        }

        tiling.convApiTiling.hoL0 = mL0;
        tiling.convApiTiling.kL0 = kL0;

        tiling.convApiTiling.hoL1 = mAL1;
        uint32_t hoL1Fix = MaxHoSpan(mAL1, wout);
        if (hoL1Fix == 0) hoL1Fix = 1;
        if (hoL1Fix > hout) hoL1Fix = hout;

        tiling.convApiTiling.mStep = CeilDiv(mL0, M0);
        tiling.convApiTiling.kStep = CeilDiv(kL0, K0);

        uint32_t hiAL1Fix = InferHiL1(hoL1Fix, params.hin, params.kh,
            params.strideH, params.dilationH);
        tiling.convApiTiling.aL1SpaceSize = hiAL1Fix * params.win * cinAligned * FMAP_DTYPE_SIZE;
    }

    tiling.convApiTiling.iterateMNOrder = 0;  // M first
    // outputOrder fixed to 1 (M_MODE)
    tiling.convRunInfo.hasBias        = 1;
    // tilingKey unused
}
