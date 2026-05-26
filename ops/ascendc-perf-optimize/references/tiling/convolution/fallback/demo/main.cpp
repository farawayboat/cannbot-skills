/**
 * Conv2D Tiling Demo
 *
 * Replicates the tiling algorithm from:
 *   Conv2dBaseTiling::DoOpTiling()
 *   → GetTilingFromFastTiling()
 *     → Conv2dOpTilingSetShape()    — sets up shape/attr/type, decides M/HW-split
 *     → NumBlocksDecision()          — computes multi-core split
 *     → GetConv2dOpsTiling()         — fills runInfo, calls GetConv2dApiTiling()
 *       → Conv2dApiTilingSetShape()  — single-core shapes from numBlocks
 *       → conv2dApiTiling_.GetTiling() — the core API tiling algorithm
 *   → DoLibApiTiling()
 *     → SetTilingKey()              — computes tiling key from result
 */

#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <vector>
#include <algorithm>

#include "conv2d_v2_api_tiling.h"
#include "conv_api_tiling_util.h"   // AlignB, CeilDiv, CalcCommFactor

using namespace conv_tiling;
using namespace optiling;

// ---- Platform info ----
static PlatformInfo MakePlatformInfo() {
    PlatformInfo info;
    info.npuArch = NpuArch::DAV_3510;
    info.l1Size = 524288;
    info.l0ASize = 65536;
    info.l0BSize = 65536;
    info.l0CSize = 262144;
    info.ubSize = 262144;
    info.btSize = 4096;
    info.fbSize = 4096;
    info.aivPerAic = 2;
    return info;
}

static ConvDtype StrToDtype(const char* s) {
    if (strcmp(s, "fp16") == 0 || strcmp(s, "float16") == 0) return ConvDtype::FLOAT16;
    if (strcmp(s, "fp32") == 0 || strcmp(s, "float32") == 0) return ConvDtype::FLOAT32;
    if (strcmp(s, "bf16") == 0 || strcmp(s, "bfloat16") == 0) return ConvDtype::BFLOAT16;
    if (strcmp(s, "int8") == 0) return ConvDtype::INT8;
    if (strcmp(s, "int32") == 0) return ConvDtype::INT32;
    if (strcmp(s, "hf8") == 0 || strcmp(s, "hifloat8") == 0) return ConvDtype::HIFLOAT8;
    fprintf(stderr, "Unknown dtype: %s, defaulting to float16\n", s);
    return ConvDtype::FLOAT16;
}

static uint32_t DtypeSize(ConvDtype dt) {
    switch (dt) {
        case ConvDtype::FLOAT16: case ConvDtype::BFLOAT16: return 2;
        case ConvDtype::FLOAT32: case ConvDtype::INT32: return 4;
        case ConvDtype::INT8: case ConvDtype::HIFLOAT8:
        case ConvDtype::FLOAT8_E4M3FN: return 1;
        default: return 2;
    }
}

// ---- NumBlocks & split mode (replicates GetTilingSplitMode + NumBlocksDecision) ----

struct NumBlocksRes {
    uint32_t batchDim = 1;
    uint32_t mDim = 1;
    uint32_t nDim = 1;
    uint32_t hoDim = 1;
    uint32_t woDim = 1;
    uint32_t groupDim = 1;
};

// Pick a factor <= limit that divides `total`, preferring values close to sqrt.
static uint32_t PickFactor(uint32_t total, uint32_t limit) {
    if (limit == 0 || total == 0) return 1;
    uint32_t best = 1;
    for (uint32_t f = 1; f <= limit && f <= total; ++f) {
        if (total % f == 0) best = f;
    }
    return best;
}

// M-split: factorize batch × M × Co × groups  across aicoreNum
// ---- ConvCalcCommFactor: generates divisor-based factor lists ----
static void ConvCalcCommFactor(uint64_t num, uint32_t numMax, std::vector<uint32_t>& resList) {
    uint32_t sqrtMax = (uint32_t)sqrt((double)num);
    for (uint32_t i = 1; i <= sqrtMax; ++i) {
        if (num % i == 0) {
            if (i <= numMax) resList.push_back(i);
            uint32_t right = (uint32_t)(num / i);
            if (right != i && right <= numMax) resList.push_back(right);
        }
    }
    std::sort(resList.begin(), resList.end());
}

static void ConvNumBlocksFactorMix(uint32_t orgDim, std::vector<uint32_t>& inputRange,
                                    const std::vector<uint32_t>& mixRange) {
    std::vector<uint32_t> tmp;
    for (auto v : mixRange)
        if (v <= orgDim) tmp.push_back(v);
    std::set<uint32_t> merged(inputRange.begin(), inputRange.end());
    merged.insert(tmp.begin(), tmp.end());
    inputRange.assign(merged.begin(), merged.end());
}

// ---- Exact backtracking numBlocks (replicates CoreNumBlocksDecisionMsplitMode) ----

struct NumBlocksRanges {
    std::vector<uint32_t> aicNumRange, batchRange, mRange, nRange, hoRange, woRange, doRange, groupRange;
};

static void GetNumBlocksRangeCommon(NumBlocksRanges& r, uint32_t aicoreNum,
                                     uint64_t batch, uint64_t curCo, uint64_t groups,
                                     uint32_t n0) {
    ConvCalcCommFactor(aicoreNum, aicoreNum, r.aicNumRange);
    // batchRange
    ConvCalcCommFactor(batch, aicoreNum, r.batchRange);
    if (batch >= 2 * aicoreNum) {
        r.batchRange = r.aicNumRange;
    } else {
        ConvNumBlocksFactorMix((uint32_t)batch, r.batchRange, r.aicNumRange);
    }
    // nRange
    ConvCalcCommFactor(CeilDiv(curCo, n0), aicoreNum, r.nRange);
    r.nRange.push_back(1);
    // doRange (2D conv, dout=1)
    r.doRange.push_back(1);
    // groupRange
    ConvCalcCommFactor(groups, aicoreNum, r.groupRange);
    if (groups >= 2 * aicoreNum) {
        r.groupRange = r.aicNumRange;
    } else {
        ConvNumBlocksFactorMix((uint32_t)groups, r.groupRange, r.aicNumRange);
    }
    r.groupRange.push_back(1);
}

// Replicates CalcTotalCostMsplitMode
static uint64_t CalcTotalCostMsplit(uint32_t batchDim, uint32_t mDim, uint32_t nDim, uint32_t groupDim,
                                     uint64_t batch, uint64_t ho, uint64_t wo,
                                     uint64_t curCi, uint64_t curCo, uint64_t curGroups,
                                     uint64_t kh, uint64_t kw,
                                     uint32_t m0, uint32_t k0, uint32_t n0, bool optGroup) {
    uint64_t ci1 = CeilDiv(curCi, k0);
    uint64_t co1 = CeilDiv(curCo, n0);
    uint64_t m1 = CeilDiv(AlignB(ho * wo, m0), mDim);

    // loadFeatureMapCost
    uint64_t loadFMCost = CeilDiv(batch, batchDim) * CeilDiv(curGroups, groupDim) *
                          m1 * ci1 * k0;  // kd=1 for 2D, doDim=1

    // loadWeightCost
    uint64_t loadWtCost = CeilDiv(curGroups, groupDim) * ci1 * kh * kw * k0 * CeilDiv(batch, batchDim);
    if (!optGroup) {
        loadWtCost *= CeilDiv(co1 * n0, nDim);
    }

    // loadOutputCost
    uint64_t loadOutCost = CeilDiv(batch, batchDim) * CeilDiv(curGroups, groupDim) *
                           CeilDiv(co1 * n0, nDim) * m1;

    // cubeCalcCost
    uint64_t cubeCost = CeilDiv(batch, batchDim) * CeilDiv(curGroups, groupDim) *
                        CeilDiv(co1, nDim) * ci1 * kh * kw * m1;

    // bw coeff: NCHW format, non-opt-group → BW_COEFF=4, else 1
    uint32_t bwCoeff = (optGroup || curGroups > 1) ? 1u : 4u;
    return (loadFMCost + loadWtCost * bwCoeff + loadOutCost) / 128 + cubeCost;
}

static NumBlocksRes NumBlocksMsplit(uint32_t aicoreNum,
                                     uint64_t batch, uint64_t ho, uint64_t wo,
                                     uint64_t curCi, uint64_t curCo, uint64_t curGroups,
                                     uint64_t kh, uint64_t kw,
                                     uint32_t m0, uint32_t k0, uint32_t n0, bool optGroup) {
    NumBlocksRes nb;
    if (aicoreNum == 0) aicoreNum = 32;

    NumBlocksRanges r;
    GetNumBlocksRangeCommon(r, aicoreNum, batch, curCo, curGroups, n0);
    // mRange
    uint64_t m1 = CeilDiv(AlignB(ho * wo, m0), m0 > 0 ? m0 : 16);
    ConvCalcCommFactor(m1 > 0 ? m1 : 1, aicoreNum, r.mRange);
    ConvNumBlocksFactorMix((uint32_t)(m1 > 0 ? m1 : 1), r.mRange, r.aicNumRange);

    // Init: all dims = 1
    nb.batchDim = 1; nb.mDim = 1; nb.nDim = 1; nb.groupDim = 1;
    uint64_t minCost = CalcTotalCostMsplit(1, 1, 1, 1, batch, ho, wo, curCi, curCo, curGroups, kh, kw, m0, k0, n0, optGroup);

    // Backtracking search
    std::vector<std::vector<uint32_t>> ranges = {r.batchRange, r.mRange, r.nRange, r.groupRange};
    std::vector<uint32_t> sel(4, 0);

    // Non-recursive backtracking (4 nested loops since N=4)
    for (auto b : r.batchRange) {
        uint32_t p1 = b;
        if (p1 > aicoreNum) continue;
        for (auto m : r.mRange) {
            uint32_t p2 = p1 * m;
            if (p2 > aicoreNum) continue;
            for (auto n : r.nRange) {
                uint32_t p3 = p2 * n;
                if (p3 > aicoreNum) continue;
                for (auto g : r.groupRange) {
                    uint32_t total = p3 * g;
                    if (total > aicoreNum) continue;
                    uint64_t cost = CalcTotalCostMsplit(b, m, n, g, batch, ho, wo, curCi, curCo, curGroups, kh, kw, m0, k0, n0, optGroup);
                    if (cost < minCost) {
                        minCost = cost;
                        nb.batchDim = b; nb.mDim = m; nb.nDim = n; nb.groupDim = g;
                    }
                }
            }
        }
    }

    return nb;
}

static NumBlocksRes NumBlocksHWsplit(uint32_t aicoreNum,
                                      uint64_t batch, uint64_t ho, uint64_t wo,
                                      uint64_t curCi, uint64_t curCo, uint64_t curGroups,
                                      uint64_t kh, uint64_t kw,
                                      uint32_t n0, bool optGroup) {
    NumBlocksRes nb;
    if (aicoreNum == 0) aicoreNum = 32;

    NumBlocksRanges r;
    GetNumBlocksRangeCommon(r, aicoreNum, batch, curCo, curGroups, n0);
    // hoRange, woRange
    ConvCalcCommFactor(ho, aicoreNum, r.hoRange);
    ConvCalcCommFactor(wo, aicoreNum, r.woRange);
    ConvNumBlocksFactorMix((uint32_t)ho, r.hoRange, r.aicNumRange);
    ConvNumBlocksFactorMix((uint32_t)wo, r.woRange, r.aicNumRange);

    // Simplified cost for HW split: maximize core utilization
    uint32_t bestTotal = 1;
    uint64_t bestWaste = UINT64_MAX;
    uint32_t bestBatch = 1, bestHo = 1, bestWo = 1, bestN = 1, bestG = 1;

    for (auto b : r.batchRange) {
        uint32_t p1 = b;
        if (p1 > aicoreNum) continue;
        for (auto h : r.hoRange) {
            uint32_t p2 = p1 * h;
            if (p2 > aicoreNum) continue;
            for (auto w_ : r.woRange) {
                uint32_t p3 = p2 * w_;
                if (p3 > aicoreNum) continue;
                for (auto n : r.nRange) {
                    uint32_t p4 = p3 * n;
                    if (p4 > aicoreNum) continue;
                    for (auto g : r.groupRange) {
                        uint32_t total = p4 * g;
                        if (total > aicoreNum) continue;
                        uint64_t waste = aicoreNum - total;
                        if (total > bestTotal || (total == bestTotal && waste < bestWaste)) {
                            bestTotal = total;
                            bestWaste = waste;
                            bestBatch = b; bestHo = h; bestWo = w_; bestN = n; bestG = g;
                        }
                    }
                }
            }
        }
    }

    nb.batchDim = bestBatch; nb.hoDim = bestHo; nb.woDim = bestWo;
    nb.nDim = bestN; nb.groupDim = bestG;
    return nb;
}

// Simplified GetTilingSplitMode: user-specified or default M-split
static bool DecideMSplit(uint32_t outputOrder) {
    if (outputOrder == 0) return false;  // explicit HW-mode
    return true;  // default: M-split
}

// ---- TilingKey (replicates SetTilingKey) ----

struct TilingKeyPara {
    uint64_t fmpTiling = 2;
    uint64_t weightTiling = 2;
    uint64_t l1PingPong = 0;
    uint64_t l0PingPong = 0;
    uint64_t outputOrder = 0;
    uint64_t iterOrder = 0;
    uint64_t groupType = 0;
    uint64_t enableSmallChannel = 0;
    uint64_t weightUbTrans = 0;
    uint64_t fmapCopyMode = 0;
    uint64_t innerBatch = 0;
    uint64_t disContinuous = 0;
};

static TilingKeyPara ComputeTilingKey(TConv2DTiling& t, const NumBlocksRes& nb,
                                       int64_t ci, int64_t curCo, int64_t kh, int64_t kw,
                                       ConvDtype weightDtype, bool groupsActive, bool optGroup, bool mSplit) {
    TilingKeyPara kp;
    uint32_t n0 = 16;
    ConvDtype fmapDtype = weightDtype;
    uint32_t k0 = CUBE_MKN_TAB.GetMKN(weightDtype, MKN_K_INDEX);
    uint32_t m0 = CUBE_MKN_TAB.GetMKN(fmapDtype, MKN_M_INDEX);

    // --- fmpTiling ---
    if (!groupsActive) {
        uint64_t ci1 = CeilDiv((uint64_t)ci, (uint64_t)k0);
        uint64_t fmpKSize = ci1 * (uint64_t)kh * (uint64_t)kw * k0;
        bool kAL1Full = (t.get_kAL1() == fmpKSize);

        if (mSplit) {
            bool m1Full = (t.get_innerBatch() == 1)
                ? (t.get_singleCoreHo() <= t.get_hoL1())
                : (t.get_innerBatch() == t.get_singleCoreBatch());
            bool m0Full = (t.get_hoL1() == t.get_hoL0());
            if (kAL1Full && m1Full)       kp.fmpTiling = 0;
            else if (!kAL1Full && m1Full && m0Full) kp.fmpTiling = 1;
            else                           kp.fmpTiling = 2;
        } else {
            bool hoFull = (t.get_singleCoreHo() <= t.get_hoL1());
            bool woFull = (t.get_singleCoreWo() <= t.get_woL1() &&
                !(CeilDiv(t.get_singleCoreWo(), t.get_woL0()) > 1 &&
                  t.get_singleCoreWo() % m0 > 0 && t.get_hoL0() > 1));
            bool ho0Full = (t.get_hoL1() == t.get_hoL0());
            bool wo0Full = (t.get_woL1() == t.get_woL0());
            if (kAL1Full && hoFull && woFull)        kp.fmpTiling = 0;
            else if (!kAL1Full && hoFull && ho0Full && woFull && wo0Full) kp.fmpTiling = 1;
            else                                      kp.fmpTiling = 2;
        }
    }

    // --- weightTiling ---
    if (!groupsActive) {
        uint64_t ci1 = CeilDiv((uint64_t)ci, (uint64_t)k0);
        uint64_t weightKSize = ci1 * (uint64_t)kh * (uint64_t)kw * k0;
        uint64_t singleCoreNSize = AlignB(CeilDiv(AlignB((uint64_t)curCo, n0), nb.nDim), n0);
        bool kBL1Full = (t.get_kBL1() == weightKSize);
        bool nBL1Full = (t.get_nBL1() == singleCoreNSize);
        if (kBL1Full && nBL1Full)          kp.weightTiling = 0;
        else if (!kBL1Full && t.get_nL0() == singleCoreNSize) kp.weightTiling = 1;
        else                               kp.weightTiling = 2;
    }

    // --- ping-pong ---
    uint64_t l1Pb = (t.get_pBufferFlag() & 0x18) >> 3;
    kp.l1PingPong = (groupsActive && (l1Pb == 2 || l1Pb == 3)) ? 3UL : (groupsActive ? 0UL : l1Pb);
    kp.l0PingPong = t.get_pBufferFlag() & 0x03;
    kp.outputOrder = mSplit ? 1UL : 0UL;
    kp.iterOrder = t.get_iterateMNOrder();
    kp.groupType = optGroup ? 2UL : (groupsActive ? 1UL : 0UL);  // OPT_GROUP=2, ORI_GROUP=1, NORMAL=0
    kp.weightUbTrans = (t.get_bUbNStep() > 0 && t.get_bUbKStep() > 0) ? 1UL : 0UL;
    kp.fmapCopyMode = (t.get_khUb() > 0 && t.get_kwUb() > 0) ? 1UL : 0UL;
    if (t.get_innerBatch() > 1)
        kp.innerBatch = (kh == 1 && kw == 1) ? 1UL : 2UL;
    else
        kp.innerBatch = 0;

    return kp;
}

// ---- Printing ----

static const char* FTS(uint64_t v) { switch(v){case 0:return "FULLLOAD_AL1";case 1:return "ONLY_M_FULLLOAD";default:return "OTHER";} }
static const char* WTS(uint64_t v) { switch(v){case 0:return "FULLLOAD_BL1";case 1:return "ONLY_N_FULLLOAD";default:return "OTHER";} }
static const char* LPS(uint64_t v) { switch(v){case 0:return "ALL_CLOSE";case 1:return "AL1/BL0_OPEN";case 2:return "BL1/AL0_OPEN";case 3:return "ALL_OPEN";default:return "?";} }
static const char* LOS(uint64_t v) { switch(v){case 0:return "ALL_CLOSE";case 1:return "AL0_OPEN";case 2:return "BL0_OPEN";case 3:return "ALL_OPEN";default:return "?";} }

static void PrintNumBlocks(const NumBlocksRes& nb, bool mSplit) {
    printf("\n========== Multi-Core NumBlocks ==========\n");
    printf("  Split mode: %s\n", mSplit ? "M-split" : "HW-split");
    if (mSplit)
        printf("  batchDim=%-4u mDim=%-4u nDim=%-4u groupDim=%-4u\n", nb.batchDim, nb.mDim, nb.nDim, nb.groupDim);
    else
        printf("  batchDim=%-4u hoDim=%-4u woDim=%-4u nDim=%-4u groupDim=%-4u\n",
               nb.batchDim, nb.hoDim, nb.woDim, nb.nDim, nb.groupDim);
    uint32_t total = mSplit
        ? nb.batchDim * nb.mDim * nb.nDim * nb.groupDim
        : nb.batchDim * nb.hoDim * nb.woDim * nb.nDim * nb.groupDim;
    printf("  Total blocks: %u\n", total);
}

static void PrintTilingKey(const TilingKeyPara& kp) {
    printf("\n========== TilingKey Parameters ==========\n");
    printf("  fmpTiling       =%2lu (%s)\n", kp.fmpTiling, FTS(kp.fmpTiling));
    printf("  weightTiling    =%2lu (%s)\n", kp.weightTiling, WTS(kp.weightTiling));
    printf("  l1PingPong      =%2lu (%s)\n", kp.l1PingPong, LPS(kp.l1PingPong));
    printf("  l0PingPong      =%2lu (%s)\n", kp.l0PingPong, LOS(kp.l0PingPong));
    printf("  outputOrder     =%2lu (%s)\n", kp.outputOrder, kp.outputOrder?"M-mode":"HW-mode");
    printf("  iterOrder       =%2lu (%s)\n", kp.iterOrder, kp.iterOrder?"N_FIRST":"M_FIRST");
    printf("  groupType       =%2lu (%s)\n", kp.groupType, kp.groupType==0?"NORMAL":(kp.groupType==1?"ORI_GROUP":"OPT_GROUP"));
    printf("  enableSmallCh   =%2lu  weightUbTrans=%2lu (%s)\n", kp.enableSmallChannel, kp.weightUbTrans, kp.weightUbTrans?"OPEN":"CLOSE");
    printf("  fmapCopyMode    =%2lu (%s)  innerBatch=%2lu (%s)\n",
           kp.fmapCopyMode, kp.fmapCopyMode?"DMA":"LOAD3D",
           kp.innerBatch, kp.innerBatch==0?"SINGLE":(kp.innerBatch==1?"1x1_MULTI":"MULTI"));
}

static void PrintTilingData(TConv2DTiling& t) {
    printf("\n========== Single-Core Tiling Result ==========\n");
    printf("  orgShape:    Hi=%-6lu Wi=%-6lu Ho=%-6lu Wo=%-6lu Ci=%-6u Co=%-6u HixWi=%lu\n",
           t.get_orgHi(), t.get_orgWi(), t.get_orgHo(), t.get_orgWo(),
           t.get_orgCi(), t.get_orgCo(), t.get_orgHixWi());
    printf("  singleCore:  batch=%-4lu Ho=%-6lu Wo=%-6u Ci=%-6u Co=%-6u\n",
           t.get_singleCoreBatch(), t.get_singleCoreHo(), t.get_singleCoreWo(),
           t.get_singleCoreCi(), t.get_singleCoreCo());
    printf("  L1 tiling:   hoL1=%-6u woL1=%-6u kAL1=%-6u kBL1=%-6u khL1=%-4u kwL1=%-4u nBL1=%-6u\n",
           t.get_hoL1(), t.get_woL1(), t.get_kAL1(), t.get_kBL1(),
           t.get_khL1(), t.get_kwL1(), t.get_nBL1());
    printf("  L0 tiling:   hoL0=%-6u woL0=%-6u kL0=%-6u  nL0=%-6u\n",
           t.get_hoL0(), t.get_woL0(), t.get_kL0(), t.get_nL0());
    printf("  UB tiling:   bUbNStep=%-4u bUbKStep=%-4u khUb=%-4u kwUb=%-4u\n",
           t.get_bUbNStep(), t.get_bUbKStep(), t.get_khUb(), t.get_kwUb());
    printf("  M/K/N step:  mStep=%-6u kStep=%-6u nStep=%-6u innerBatch=%-4u\n",
           t.get_mStep(), t.get_kStep(), t.get_nStep(), t.get_innerBatch());
    printf("  Buffer:      pBufferFlag=%u aL1SpaceSize=%-8u multiNBL1=%u\n",
           t.get_pBufferFlag(), t.get_aL1SpaceSize(), t.get_multiNBL1());
    printf("  Kernel:      kH=%-4u kW=%-4u kernelHxkW=%u kernelHxkWxKD=%u\n",
           t.get_kernelH(), t.get_kernelW(),
           t.get_kernelHxkernelW(), t.get_kernelHxkernelWxkernelD());
    printf("  Stride/pad:  strideH=%-4u strideW=%-4u dilH=%-4u dilW=%-4u\n",
           t.get_strideH(), t.get_strideW(), t.get_dilationH(), t.get_dilationW());
    printf("               padTop=%-4u padBottom=%-4u padLeft=%-4u padRight=%-4u\n",
           t.get_padTop(), t.get_padBottom(), t.get_padLeft(), t.get_padRight());
    printf("  FMAP/WT:     fmapKStride=%-6u weightKStride=%-6u nL1DivBlockSize=%u\n",
           t.get_fmapKStride(), t.get_weightKStride(), t.get_nL1DivBlockSize());
    printf("  Cin/Cout:    cinAInCore=%-4u cinATail=%-4u cinBInCore=%-4u cinBTail=%-4u\n",
           t.get_cinAInCore(), t.get_cinATailInCore(), t.get_cinBInCore(), t.get_cinBTailInCore());
    printf("               cinOffGM=%-8u coutOffBlock=%-6u\n",
           t.get_cinOffsetBlockInGM(), t.get_coutOffsetBlock());
    printf("  Groups:      groups=%-4u enlarge=%-4u singleCoreGroups=%-4u singleCoreGroupOpt=%-4u\n",
           t.get_groups(), t.get_enlarge(), t.get_singleCoreGroups(), t.get_singleCoreGroupOpt());
    printf("  Flags:       iterMNOrder=%-2u biasFull=%-2u fixpFull=%-2u hf32En=%-2u hf32Trans=%-2u\n",
           t.get_iterateMNOrder(), t.get_biasFullLoadFlag(), t.get_fixpParamsFullLoadFlag(),
           t.get_hf32Enable(), t.get_hf32TransMode());
    printf("               hasBias=%-2u hasScale=%-2u dualOut=%-2u\n",
           t.get_hasBias(), t.get_hasScale(), t.get_dualOutput());
    printf("               offsetx=%-4d roundMode=%-4d\n",
           t.get_offsetx(), t.get_roundMode());
    printf("  Quant:       quantMode0=%-2u reluMode0=%-2u clipMode0=%-2u quantMode1=%-2u reluMode1=%-2u clipMode1=%-2u\n",
           t.get_quantMode0(), t.get_reluMode0(), t.get_clipMode0(),
           t.get_quantMode1(), t.get_reluMode1(), t.get_clipMode1());
    printf("  unionDataXt: %lu\n", t.get_unionDataXt());
}

static void PrintRunInfo(uint64_t hin, uint64_t win, uint64_t hout, uint64_t wout,
                          uint32_t batch, uint32_t cin, uint32_t cout,
                          uint32_t kh, uint32_t kw,
                          uint32_t strideH, uint32_t strideW,
                          uint32_t dilationH, uint32_t dilationW,
                          uint32_t padTop, uint32_t padLeft,
                          const NumBlocksRes& nb, bool mSplit, uint32_t groups, bool hasBias) {
    printf("\n========== RunInfo (for kernel dispatch) ==========\n");
    printf("  hin=%lu win=%lu hout=%lu wout=%lu\n", hin, win, hout, wout);
    printf("  batch=%u cin=%u cout=%u kh=%u kw=%u\n", batch, cin, cout, kh, kw);
    printf("  stride=%ux%u dilation=%ux%u padTop=%u padLeft=%u groups=%u\n",
           strideH, strideW, dilationH, dilationW, padTop, padLeft, groups);
    printf("  hasBias=%u\n", hasBias ? 1u : 0u);
    if (mSplit)
        printf("  numBlocks: batch=%u m=%u n=%u group=%u\n",
               nb.batchDim, nb.mDim, nb.nDim, nb.groupDim);
    else
        printf("  numBlocks: batch=%u ho=%u wo=%u n=%u group=%u\n",
               nb.batchDim, nb.hoDim, nb.woDim, nb.nDim, nb.groupDim);
}

static void PrintUsage(const char* prog) {
    printf("Usage: %s [options]\n\n", prog);
    printf("Options:\n");
    printf("  -n BATCH    -c CIN    -h HEIGHT  -w WIDTH\n");
    printf("  -co COUT    -kh KH    -kw KW\n");
    printf("  -sh SH      -sw SW    -pt PT -pb PB -pl PL -pr PR\n");
    printf("  -dh DH      -dw DW    -g GROUPS\n");
    printf("  -t DTYPE    fp16/fp32/bf16/int8 (default: fp16)\n");
    printf("  -m ORDER    0=HW-mode, 1=M-mode, 2=auto (default: 1)\n");
    printf("  -cores N    AI cores (default: 32)\n");
}

// ---- main ----

int main(int argc, char* argv[]) {
    int64_t batch=1, ci=64, hi=56, wi=56, co=64, kh=3, kw=3;
    int64_t sh=1, sw=1, pt=1, pb=1, pl=1, pr=1, dh=1, dw=1, groups=1;
    const char* dtypeStr = "fp16";
    int32_t orderArg = 1;
    uint32_t aicoreNum = 32;

    for (int i = 1; i < argc; i++) {
        if (strcmp(argv[i], "--help") == 0) { PrintUsage(argv[0]); return 0; }
        else if (strcmp(argv[i], "-n")   == 0 && i+1<argc) batch = atol(argv[++i]);
        else if (strcmp(argv[i], "-c")   == 0 && i+1<argc) ci = atol(argv[++i]);
        else if (strcmp(argv[i], "-h")   == 0 && i+1<argc) hi = atol(argv[++i]);
        else if (strcmp(argv[i], "-w")   == 0 && i+1<argc) wi = atol(argv[++i]);
        else if (strcmp(argv[i], "-co")  == 0 && i+1<argc) co = atol(argv[++i]);
        else if (strcmp(argv[i], "-kh")  == 0 && i+1<argc) kh = atol(argv[++i]);
        else if (strcmp(argv[i], "-kw")  == 0 && i+1<argc) kw = atol(argv[++i]);
        else if (strcmp(argv[i], "-sh")  == 0 && i+1<argc) sh = atol(argv[++i]);
        else if (strcmp(argv[i], "-sw")  == 0 && i+1<argc) sw = atol(argv[++i]);
        else if (strcmp(argv[i], "-pt")  == 0 && i+1<argc) pt = atol(argv[++i]);
        else if (strcmp(argv[i], "-pb")  == 0 && i+1<argc) pb = atol(argv[++i]);
        else if (strcmp(argv[i], "-pl")  == 0 && i+1<argc) pl = atol(argv[++i]);
        else if (strcmp(argv[i], "-pr")  == 0 && i+1<argc) pr = atol(argv[++i]);
        else if (strcmp(argv[i], "-dh")  == 0 && i+1<argc) dh = atol(argv[++i]);
        else if (strcmp(argv[i], "-dw")  == 0 && i+1<argc) dw = atol(argv[++i]);
        else if (strcmp(argv[i], "-g")   == 0 && i+1<argc) groups = atol(argv[++i]);
        else if (strcmp(argv[i], "-t")   == 0 && i+1<argc) dtypeStr = argv[++i];
        else if (strcmp(argv[i], "-m")   == 0 && i+1<argc) orderArg = atoi(argv[++i]);
        else if (strcmp(argv[i], "-cores")==0 && i+1<argc) aicoreNum = (uint32_t)atol(argv[++i]);
    }

    int64_t ho = (hi + pt + pb - dh*(kh-1) - 1) / sh + 1;
    int64_t wo = (wi + pl + pr - dw*(kw-1) - 1) / sw + 1;
    if (ho <= 0 || wo <= 0) { fprintf(stderr, "Invalid output size\n"); return 1; }

    ConvDtype dtype = StrToDtype(dtypeStr);
    ConvDtype outDtype = (dtype == ConvDtype::INT8) ? ConvDtype::FLOAT16 : dtype;
    ConvDtype biasDtype = (dtype == ConvDtype::INT8) ? ConvDtype::INT32 : dtype;
    uint32_t m0 = CUBE_MKN_TAB.GetMKN(dtype, MKN_M_INDEX);
    uint32_t n0 = CUBE_MKN_TAB.GetMKN(dtype, MKN_N_INDEX);
    uint32_t k0 = CUBE_MKN_TAB.GetMKN(dtype, MKN_K_INDEX);
    uint64_t mSize = ho * wo;
    bool groupsActive = (groups > 1);

    // Per-group dimensions (ori-group defaults)
    int64_t curCi = groupsActive ? ci / groups : ci;
    int64_t curCo = groupsActive ? co / groups : co;

    // Compute opt-group params and decide group type (replicates GetGroupsInfo + EnableOptGroup)
    bool optGroup = false;
    int64_t enlargeVal = 0, cinOpt = 0, coutOpt = 0, groupOptVal = 0;
    if (groupsActive) {
        ConvOriGroupInfo oriInfo;
        oriInfo.ciPerGroup = (uint64_t)(ci / groups);
        oriInfo.coPerGroup = (uint64_t)(co / groups);
        oriInfo.groups = (uint64_t)groups;
        oriInfo.weightDtype = dtype;

        Conv2dTiling tmpTiling(MakePlatformInfo());  // just for CalcOptGroupParams
        ConvOptGroupInfo optInfo;
        tmpTiling.CalcOptGroupParams(oriInfo, optInfo);

        // Check if opt-group weight fits in UB
        uint32_t wdtSize = DtypeSize(dtype);
        uint64_t ubRequired = AlignB(optInfo.cinOpt, k0) * (uint64_t)kh * (uint64_t)kw *
                              AlignB(optInfo.coutOpt, n0) * 2 * wdtSize;
        if (optInfo.enlarge > 1 && ubRequired <= 262144 - 256) {
            optGroup = true;
            enlargeVal = (int64_t)optInfo.enlarge;
            cinOpt = (int64_t)optInfo.cinOpt;
            coutOpt = (int64_t)optInfo.coutOpt;
            groupOptVal = (int64_t)optInfo.groupOpt;
            curCi = cinOpt;
            curCo = coutOpt;
        }
    }

    // === Step 1: Decide split mode (replicates GetTilingSplitMode) ===
    bool mSplit = DecideMSplit((uint32_t)orderArg);

    // === Step 2: NumBlocks decision (replicates CoreNumBlocksDecisionMsplit/HWsplit) ===
    NumBlocksRes nb;
    uint64_t nbGroups = optGroup ? (uint64_t)groupOptVal : (groupsActive ? (uint64_t)groups : 1);
    if (mSplit) {
        nb = NumBlocksMsplit(aicoreNum, (uint64_t)batch, (uint64_t)ho, (uint64_t)wo,
                              (uint64_t)curCi, (uint64_t)curCo, nbGroups,
                              (uint64_t)kh, (uint64_t)kw,
                              m0, k0, n0, optGroup);
    } else {
        nb = NumBlocksHWsplit(aicoreNum, (uint64_t)batch, (uint64_t)ho, (uint64_t)wo,
                               (uint64_t)curCi, (uint64_t)curCo, nbGroups,
                               (uint64_t)kh, (uint64_t)kw,
                               n0, optGroup);
    }

    // === Step 3: Compute single-core shapes (replicates Conv2dApiTilingSetShape) ===
    // These formulas are EXACTLY from Conv2dApiTilingSetShape()
    int64_t singleCoreCo = (int64_t)AlignB(CeilDiv(AlignB((uint64_t)curCo, n0), nb.nDim), n0);
    int64_t singleCoreBatch = (int64_t)CeilDiv((uint64_t)batch, nb.batchDim);
    int64_t singleCoreHo, singleCoreWo, singleCoreM;

    if (mSplit) {
        singleCoreM = (int64_t)CeilDiv(AlignB((uint64_t)mSize, m0), nb.mDim);
    } else {
        singleCoreHo = (int64_t)CeilDiv((uint64_t)ho, nb.hoDim);
        singleCoreWo = (int64_t)CeilDiv((uint64_t)wo, nb.woDim);
    }

    // Group conv single-core params (replicates Conv2dApiTilingSetShape group section)
    int32_t enlarge = 0;
    int64_t sGroups = 0, sGroupOpt = 0;
    if (optGroup) {
        sGroups = enlargeVal;           // singleGroups = enlarge
        sGroupOpt = (int64_t)CeilDiv((uint64_t)groupOptVal, nb.groupDim);
        enlarge = (int32_t)enlargeVal;
    } else if (groupsActive) {
        sGroupOpt = (int64_t)CeilDiv((uint64_t)curCo, nb.groupDim);
        sGroups = 1;
        enlarge = 1;
    }

    printf("=== Conv2D Tiling Demo ===\n");
    printf("Shape:  N=%ld C=%ld H=%ld W=%ld  Co=%ld Kh=%ld Kw=%ld  Ho=%ld Wo=%ld\n",
           batch, ci, hi, wi, co, kh, kw, ho, wo);
    printf("Attrs:  stride=%ldx%ld pad=%ld/%ld/%ld/%ld dil=%ldx%ld groups=%ld  dtype=%s  cores=%u\n",
           sh, sw, pt, pb, pl, pr, dh, dw, groups, dtypeStr, aicoreNum);
    printf("Group:  %s", groupsActive ? (optGroup ? "OPT_GROUP" : "ORI_GROUP") : "NORMAL");
    if (optGroup) printf("  enlarge=%ld cinOpt=%ld coutOpt=%ld groupOpt=%ld", enlargeVal, cinOpt, coutOpt, groupOptVal);
    printf("\nSplit:  %s  m0=%u n0=%u k0=%u\n", mSplit ? "M-split" : "HW-split", m0, n0, k0);

    PrintNumBlocks(nb, mSplit);

    printf("\n--- singleCore shapes (Conv2dApiTilingSetShape) ---\n");
    if (mSplit)
        printf("  singleCoreM=%ld  singleCoreCo=%ld  singleCoreBatch=%ld  curCi=%ld\n",
               singleCoreM, singleCoreCo, singleCoreBatch, curCi);
    else
        printf("  singleCoreHo=%ld  singleCoreWo=%ld  singleCoreCo=%ld  singleCoreBatch=%ld  curCi=%ld\n",
               singleCoreHo, singleCoreWo, singleCoreCo, singleCoreBatch, curCi);

    // === Step 4: Setup tiling engine (replicates Conv2dOpTilingSetShape) ===
    Conv2dTiling tiling(MakePlatformInfo());
    tiling.SetNodeType("Conv2DTilingDemo");

    // Shapes (matching Conv2dOpTilingSetShape) — orgWeightShape uses curCo for BBmode
    tiling.SetOrgWeightShape(curCo, kh, kw);
    tiling.SetOrgFmapShape(ci, hi, wi);
    tiling.SetSingleWeightShape(curCi, kh, kw);

    // Output shape per split mode
    if (mSplit) {
        tiling.SetSingleOutputShape(singleCoreCo, singleCoreM, singleCoreBatch);
        tiling.SetOutputOrder(1);
    } else {
        tiling.SetSingleOutputShape(singleCoreCo, singleCoreHo, singleCoreWo, singleCoreBatch);
        tiling.SetOutputOrder(0);
    }

    // Types
    tiling.SetWeightType(TPosition::GM, ConvFormat::NCHW, dtype);
    tiling.SetFmapType(TPosition::GM, ConvFormat::NCHW, dtype);
    tiling.SetOutputType(TPosition::CO1, ConvFormat::NCHW, outDtype);
    tiling.SetBiasType(TPosition::GM, ConvFormat::ND, biasDtype);

    // Attrs
    tiling.SetPadding((int32_t)pt, (int32_t)pb, (int32_t)pl, (int32_t)pr);
    tiling.SetDilation((int32_t)dh, (int32_t)dw);
    tiling.SetStride((int32_t)sh, (int32_t)sw);

    // Groups
    if (groupsActive) {
        tiling.SetGroups((int32_t)groups);
        tiling.SetOptGroupParams(enlarge, sGroups, sGroupOpt);
    }

    // === Step 5: Run API tiling (replicates GetConv2dApiTiling) ===
    TConv2DTiling tilingData;
    int64_t ret = tiling.GetTiling(tilingData);
    if (ret != 0) {
        fprintf(stderr, "\nERROR: Tiling failed with code %ld\n", ret);
        return 1;
    }

    // Print single-core tiling result
    PrintTilingData(tilingData);

    // === Step 6: RunInfo (replicates GetConv2dOpsTiling setter) ===
    PrintRunInfo((uint64_t)hi, (uint64_t)wi, (uint64_t)ho, (uint64_t)wo,
                 (uint32_t)batch, (uint32_t)ci, (uint32_t)co,
                 (uint32_t)kh, (uint32_t)kw,
                 (uint32_t)sh, (uint32_t)sw, (uint32_t)dh, (uint32_t)dw,
                 (uint32_t)pt, (uint32_t)pl,
                 nb, mSplit, (uint32_t)groups, true);

    // === Step 7: TilingKey (replicates SetTilingKey) ===
    TilingKeyPara kp = ComputeTilingKey(tilingData, nb, ci, curCo, kh, kw,
                                         dtype, groupsActive, optGroup, mSplit);
    PrintTilingKey(kp);

    // === BlockDim (replicates PostTiling) ===
    uint32_t blockDim = mSplit
        ? nb.batchDim * nb.mDim * nb.nDim * nb.groupDim
        : nb.batchDim * nb.nDim * nb.hoDim * nb.woDim * nb.groupDim;
    printf("\n  BlockDim (for kernel dispatch): %u\n", blockDim);
    printf("\nTiling completed successfully!\n");
    return 0;
}
