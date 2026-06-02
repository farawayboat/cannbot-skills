/**
 * Copyright (c) 2026 Huawei Technologies Co., Ltd.
 * This program is free software, you can redistribute it and/or modify it under the terms and conditions of
 * CANN Open Software License Agreement Version 2.0 (the "License").
 */

/*!
 * \file dual_level_quant_batch_matmul_tiling.cpp
 * \brief Standalone tiling computation — core math extracted verbatim from
 *        adaptive_sliding_window_tiling.cpp, with framework glue replaced.
 *
 * Tiling math: zero modification. All formulas, branches, alignment, ceil/floor
 * are preserved exactly as in the original.
 */

#include "dual_level_quant_batch_matmul_tiling.h"

#include <algorithm>
#include <cstdio>
#include <memory>
#include <stdexcept>

#ifndef STUB_FILL_COMPILE_INFO
#include "platform/platform_ascendc.h"
#endif

// Host-side math utilities (same as Ops::Base in kernel local_deps.h, but for regular C++ compilation)
namespace ops {
template <typename T>
inline constexpr T CeilDiv(T a, T b) { return (a + b - 1) / b; }
template <typename T>
inline constexpr T CeilAlign(T a, T b) { return CeilDiv(a, b) * b; }
template <typename T>
inline constexpr T FloorAlign(T a, T b) { return (a / b) * b; }
} // namespace ops

namespace dual_level_quant_batch_matmul {

// ── Constants (verbatim from adaptive_sliding_window_tiling.cpp) ──

constexpr uint64_t CUBE_BLOCK = 16;
constexpr uint64_t L1_ALIGN_SIZE = 32;
constexpr uint64_t L2_ALIGN_SIZE = 128;
constexpr uint64_t MICROSCALE_GROUP_SIZE = 32;
constexpr uint64_t MXFP_MULTI_BASE_SIZE = 2;
constexpr uint64_t MXFP_DIVISOR_SIZE = MICROSCALE_GROUP_SIZE * MXFP_MULTI_BASE_SIZE;
constexpr uint64_t L0_SPLIT_NUM = 2;
constexpr uint64_t BASEM_BASEN_RATIO = 2;
constexpr uint32_t DOUBLE_CORE_NUM = 2;

constexpr uint32_t BASIC_BLOCK_SIZE_16 = 16;
constexpr uint32_t BASIC_BLOCK_SIZE_32 = 32;
constexpr uint32_t BASIC_BLOCK_SIZE_128 = 128;
constexpr uint32_t BASIC_BLOCK_SIZE_256 = 256;
constexpr uint32_t BASIC_BLOCK_SIZE_512 = 512;
constexpr uint32_t BASIC_BLOCK_SIZE_1024 = 1024;

constexpr uint32_t CORE_NUM_HALF = 2;
constexpr uint32_t DB_SIZE = 2;

constexpr uint64_t WINDOW_LEN = 4;
constexpr uint64_t MTE2_CACHELINE_SIZE = 256;
constexpr uint64_t LOAD_BALANCE_THRESHOLD = 1792;
constexpr uint64_t BASEK_LIMIT = 4095;

// ── fp4-specific size helpers (replacing ge::DataType-dependent originals) ──
// Original: GetShapeWithDataType(size, ge::DT_FLOAT4_E2M1) → size * 2
// Original: GetSizeWithDataType(shape, ge::DT_FLOAT4_E2M1) → (shape + 1) / 2

template <typename T>
inline T GetShapeWithDataType_Fp4(T size)
{
    // fp4: 1 byte holds 2 elements. Given a byte count, returns element count.
    return size + size;
}

template <typename T>
inline T GetSizeWithDataType_Fp4(T shape)
{
    // fp4: given an element count, returns byte count.
    return (shape + 1) >> 1;
}

// ── Sliding window state (verbatim from original struct) ──

struct AdaptiveSlidingWindow {
    uint64_t baseM = 0;
    uint64_t baseN = 0;
    uint64_t baseK = 0;
    uint64_t mBlockCnt = 0;
    uint64_t nBlockCnt = 0;
    uint64_t totalBlockCnt = 0;
    uint64_t mTail = 0;
    uint64_t nTail = 0;
    uint64_t singleWinM = 0;
    uint64_t singleWinN = 0;
    uint64_t totalWinCnt = 0;
    uint64_t tailWinBlockCnt = 0;
    uint64_t mTailTile = 1;
    uint64_t nTailTile = 1;
    uint64_t mBaseTailSplitCnt = 1;
    uint64_t nBaseTailSplitCnt = 1;
    uint64_t mTailMain = 0;
    uint64_t nTailMain = 0;
    bool useTailWinLogic = true;
};

// ── Internal helper (verbatim from original) ──

template <typename F>
void AdjustMNCoreRatio(
    uint64_t& xCore, uint64_t& yCore, uint64_t& baseX, uint64_t& baseY, uint64_t baseAlignNum, uint64_t aicNum,
    F&& updateFunc)
{
    while (baseX >= baseY * BASEM_BASEN_RATIO && xCore < aicNum / CORE_NUM_HALF && baseX != baseAlignNum) {
        xCore = xCore * DOUBLE_CORE_NUM;
        yCore = aicNum / xCore;
        updateFunc();
    }
}

// ── Tiling implementation class ──

class TilingASW {
public:
    TilingASW(const MatmulInfo& info, const CompileInfo& compile)
        : info_(info), compile_(compile) {}

    DualLevelQuantBatchMatmulBasicTilingData Compute()
    {
        if (!CalcBasicBlock()) {
            throw std::runtime_error("CalcBasicBlock failed: inappropriate basicBlock");
        }

        win_.mBlockCnt = ops::CeilDiv(info_.mSize, win_.baseM);
        win_.nBlockCnt = ops::CeilDiv(info_.nSize, win_.baseN);
        win_.totalBlockCnt = win_.mBlockCnt * win_.nBlockCnt;
        win_.mTail = info_.mSize - (win_.mBlockCnt - 1) * win_.baseM;
        win_.nTail = info_.nSize - (win_.nBlockCnt - 1) * win_.baseN;
        win_.totalWinCnt = ops::CeilDiv(win_.totalBlockCnt, static_cast<uint64_t>(compile_.aicNum));
        win_.tailWinBlockCnt = (win_.totalBlockCnt) % compile_.aicNum;

        if (win_.useTailWinLogic) {
            CalcTailBasicBlock();
        }

        LoadBalanceDataReset();
        OptimizeEdgeBasicBlock();

        return BuildTilingData();
    }

private:
    MatmulInfo info_;
    CompileInfo compile_;
    AdaptiveSlidingWindow win_;
    uint32_t usedCoreNum_ = 1;

    // ── CalcBasicBlock (verbatim math) ──
    bool CalcBasicBlock()
    {
        // baseM=256, baseN=256, baseK=512 for fp4
        win_.baseM = std::min(info_.mSize, static_cast<uint64_t>(BASIC_BLOCK_SIZE_256));
        win_.baseM = ops::CeilAlign(win_.baseM, GetShapeWithDataType_Fp4(L1_ALIGN_SIZE));
        win_.baseN = std::min(info_.nSize, static_cast<uint64_t>(BASIC_BLOCK_SIZE_256));
        win_.baseN = ops::CeilAlign(win_.baseN, CUBE_BLOCK);
        win_.baseK = ops::CeilAlign(
            std::min(info_.kSize, static_cast<uint64_t>(BASIC_BLOCK_SIZE_512)), MXFP_DIVISOR_SIZE);

        uint64_t oriBlock = ops::CeilDiv(info_.mSize, win_.baseM) * ops::CeilDiv(info_.nSize, win_.baseN);
        bool isSmallBlock = oriBlock < compile_.aicNum;
        if (isSmallBlock) {
            AdjustBasicBlock();
        }
        return true;
    }

    // ── AdjustBasicBlock (verbatim math) ──
    void AdjustBasicBlock()
    {
        // For fp4 with transA=false, transB=true:
        uint64_t baseMAlignNum = CUBE_BLOCK; // !transA
        uint64_t baseNAlignNum = CUBE_BLOCK; // transB
        uint64_t baseKAlignNum = GetShapeWithDataType_Fp4(L2_ALIGN_SIZE); // !(transA && !transB) → L2 path

        uint64_t mMaxtile = ops::CeilDiv(info_.mSize, baseMAlignNum);
        uint64_t nMaxtile = ops::CeilDiv(info_.nSize, baseNAlignNum);
        uint64_t tempBaseM = win_.baseM;
        uint64_t tempBaseN = win_.baseN;

        if (mMaxtile * nMaxtile >= compile_.aicNum || (!info_.transA && info_.transB)) {
            uint64_t mCore = ops::CeilDiv(info_.mSize, win_.baseM);
            uint64_t nCore = ops::CeilDiv(info_.nSize, win_.baseN);
            if (mMaxtile < nMaxtile || (mMaxtile == nMaxtile && baseNAlignNum == CUBE_BLOCK)) {
                tempBaseM = ops::CeilAlign(ops::CeilDiv(info_.mSize, mCore), baseMAlignNum);
                mCore = ops::CeilDiv(info_.mSize, tempBaseM);
                nCore = compile_.aicNum / mCore;
                tempBaseN = ops::CeilAlign(ops::CeilDiv(info_.nSize, nCore), baseNAlignNum);
            } else {
                tempBaseN = ops::CeilAlign(ops::CeilDiv(info_.nSize, nCore), baseNAlignNum);
                nCore = ops::CeilDiv(info_.nSize, tempBaseN);
                mCore = compile_.aicNum / nCore;
                tempBaseM = ops::CeilAlign(ops::CeilDiv(info_.mSize, mCore), baseMAlignNum);
            }

            auto updateFunc = [&]() {
                tempBaseM = ops::CeilAlign(ops::CeilDiv(info_.mSize, mCore), baseMAlignNum);
                tempBaseN = ops::CeilAlign(ops::CeilDiv(info_.nSize, nCore), baseNAlignNum);
                mCore = ops::CeilDiv(info_.mSize, static_cast<uint64_t>(tempBaseM));
                nCore = ops::CeilDiv(info_.nSize, static_cast<uint64_t>(tempBaseN));
            };
            AdjustMNCoreRatio(
                nCore, mCore, tempBaseN, tempBaseM, baseNAlignNum,
                static_cast<uint64_t>(compile_.aicNum), updateFunc);
            AdjustMNCoreRatio(
                mCore, nCore, tempBaseM, tempBaseN, baseMAlignNum,
                static_cast<uint64_t>(compile_.aicNum), updateFunc);

            uint64_t kValueAlign = ops::CeilAlign(static_cast<uint64_t>(info_.kSize), baseKAlignNum);
            uint64_t kValueMax = GetShapeWithDataType_Fp4(compile_.l0aSize / DB_SIZE) /
                                 std::max(tempBaseM, tempBaseN) / L0_SPLIT_NUM;
            if (kValueMax >= baseKAlignNum) {
                win_.baseM = tempBaseM;
                win_.baseN = tempBaseN;
                kValueMax = ops::FloorAlign(kValueMax, baseKAlignNum);
                win_.baseK = std::min(kValueAlign, kValueMax);
                win_.baseK = win_.baseK > BASEK_LIMIT ? win_.baseK / CORE_NUM_HALF : win_.baseK;
                win_.useTailWinLogic = false;
            }
        }
    }

    // ── CalcTailBasicBlock (verbatim math) ──
    void CalcTailBasicBlock()
    {
        if (win_.tailWinBlockCnt == 0UL) {
            return;
        }

        uint64_t mTile = 1UL;
        uint64_t nTile = 1UL;
        auto& preSplitValid = win_.mTail >= win_.nTail ? mTile : nTile;
        auto& secSplitValid = win_.mTail >= win_.nTail ? nTile : mTile;

        uint64_t preSplit = 1UL;
        uint64_t secSplit = 1UL;
        while (CalUsedCoreNum(preSplit + 1, secSplit) <= compile_.aicNum) {
            preSplit += 1UL;
            if (!IsInvalidWeightNzTailSplit(preSplit, true)) {
                preSplitValid = preSplit;
            }
            if (CalUsedCoreNum(preSplit, secSplit + 1) <= compile_.aicNum) {
                secSplit += 1UL;
                if (!IsInvalidWeightNzTailSplit(secSplit, false)) {
                    secSplitValid = secSplit;
                }
            }
        }
        win_.mTailTile = mTile;
        win_.nTailTile = nTile;
    }

    uint32_t CalUsedCoreNum(uint32_t mTile, uint32_t nTile)
    {
        return mTile * nTile * static_cast<uint32_t>(win_.tailWinBlockCnt);
    }

    uint32_t CalBlockDim()
    {
        if (win_.totalWinCnt > 1UL || win_.tailWinBlockCnt == 0UL) {
            return compile_.aicNum;
        }
        return static_cast<uint32_t>(win_.tailWinBlockCnt * win_.mTailTile * win_.nTailTile);
    }

    // ── IsInvalidWeightNzTailSplit (verbatim, hardcoded for NZ format) ──
    bool IsInvalidWeightNzTailSplit(uint64_t splitCnt, bool isPreSplit) const
    {
        // x2Format is always FRACTAL_NZ for this operator
        if ((isPreSplit && win_.mTail >= win_.nTail) || (!isPreSplit && win_.mTail < win_.nTail)) {
            return false;
        }
        uint64_t tailN = win_.baseN / splitCnt;
        return tailN % GetShapeWithDataType_Fp4(L1_ALIGN_SIZE) != 0;
    }

    // ── LoadBalanceDataReset ──
    void LoadBalanceDataReset()
    {
        win_.mBaseTailSplitCnt = 1UL;
        win_.nBaseTailSplitCnt = 1UL;
        win_.mTailMain = 0UL;
        win_.nTailMain = 0UL;
    }

    // ── OptimizeEdgeBasicBlock (verbatim math) ──
    bool OptimizeEdgeBasicBlock()
    {
        uint64_t mCore = ops::CeilDiv(info_.mSize, win_.baseM);
        uint64_t nCore = ops::CeilDiv(info_.nSize, win_.baseN);
        if (mCore == 1UL || nCore == 1UL) {
            return true;
        }

        uint64_t mBaseTail = static_cast<uint64_t>(info_.mSize % win_.baseM);
        uint64_t nBaseTail = static_cast<uint64_t>(info_.nSize % win_.baseN);

        // isMxfp4: always true for fp4 + e8m0 level1 scale + groupSize 32
        bool isMxfp4 = (info_.level1GroupSize == MICROSCALE_GROUP_SIZE);
        bool balanceAfterFixp = info_.kSize < static_cast<uint64_t>(BASIC_BLOCK_SIZE_1024);
        bool isInnerAxisAlign = GetSizeWithDataType_Fp4(info_.kSize) % MTE2_CACHELINE_SIZE == 0UL;

        if (mBaseTail > 0UL && !info_.transA &&
            (isInnerAxisAlign || (info_.mSize >= LOAD_BALANCE_THRESHOLD && !isMxfp4))) {
            if (!GetOuterMAxisTailCnt(win_.mBaseTailSplitCnt, win_.mTailMain)) {
                return false;
            }
        }
        if (nBaseTail > 0UL && info_.transB && !balanceAfterFixp &&
            (isInnerAxisAlign || (info_.nSize >= LOAD_BALANCE_THRESHOLD))) {
            if (!GetOuterNAxisTailCnt(win_.nBaseTailSplitCnt, win_.nTailMain)) {
                return false;
            }
        }
        return true;
    }

    // ── GetOuterMAxisTailCnt (verbatim math) ──
    bool GetOuterMAxisTailCnt(uint64_t& baseTailSplitCnt, uint64_t& tailMain)
    {
        if (info_.mSize == 0UL) {
            throw std::runtime_error("Input size of the M-axis is zero.");
        }
        uint64_t mCnt = ops::CeilDiv(info_.mSize, win_.baseM);
        uint64_t mTailSize = info_.mSize % win_.baseM;
        uint64_t baseTailCntMax = std::min((win_.baseM - mTailSize) / BASIC_BLOCK_SIZE_16, mCnt);
        uint64_t windowSize = std::min(WINDOW_LEN, mCnt);
        uint64_t mainWindowNum = mCnt / windowSize - 1UL;
        uint64_t tailWindowSize = mCnt - mainWindowNum * windowSize;
        uint64_t perfRes = (mainWindowNum + 1UL) * win_.baseM;
        uint64_t mergeWindowNum = 1UL;

        for (uint64_t mergeLen = tailWindowSize - 1UL; mergeLen < baseTailCntMax;
             mergeLen += windowSize, ++mergeWindowNum) {
            uint64_t newTailMain = ops::CeilAlign(
                ops::CeilDiv((mergeLen * win_.baseM + mTailSize), mergeLen + 1UL),
                static_cast<uint64_t>(BASIC_BLOCK_SIZE_16));
            if (mainWindowNum + 1UL < mergeWindowNum) {
                throw std::runtime_error("Subtraction underflow in GetOuterMAxisTailCnt.");
            }
            uint64_t curPerf = (mainWindowNum + 1UL - mergeWindowNum) * win_.baseM + mergeWindowNum * newTailMain;
            if (curPerf <= perfRes) {
                perfRes = curPerf;
                tailMain = newTailMain;
                baseTailSplitCnt = mergeLen + 1UL;
            }
        }
        return true;
    }

    // ── GetOuterNAxisTailCnt (verbatim math) ──
    bool GetOuterNAxisTailCnt(uint64_t& baseTailSplitCnt, uint64_t& tailMain)
    {
        uint64_t baseN = win_.baseN;
        uint64_t nCnt = ops::CeilDiv(info_.nSize, baseN);
        uint64_t mCnt = ops::CeilDiv(info_.mSize, win_.baseM);
        uint64_t nTail = info_.nSize % baseN;
        uint64_t totalWindows = ops::CeilDiv<uint64_t>(nCnt * mCnt, compile_.aicNum);

        if (nCnt == 0UL) {
            throw std::runtime_error("nCnt is zero in GetOuterNAxisTailCnt.");
        }
        uint64_t mainWindows = ops::CeilDiv<uint64_t>(
            (nCnt - 1UL) * mCnt + mCnt % compile_.aicNum, compile_.aicNum);

        if (compile_.aicNum == 0UL) {
            throw std::runtime_error("aicNum is 0.");
        }
        if (nCnt * mCnt <= compile_.aicNum ||
            (mCnt % compile_.aicNum == 0UL && (nCnt % WINDOW_LEN == 0UL || WINDOW_LEN % nCnt == 0UL))) {
            mainWindows = totalWindows;
        }
        if (totalWindows < mainWindows) {
            throw std::runtime_error("Subtraction underflow: totalWindows - mainWindows.");
        }
        uint64_t tailWindows = totalWindows - mainWindows;
        uint64_t perfRes = mainWindows * baseN + tailWindows * nTail;

        uint64_t baseTailCntMax = std::min((baseN - nTail) / BASIC_BLOCK_SIZE_16, nCnt);
        for (uint64_t mergeLen = 1UL; mergeLen < baseTailCntMax; ++mergeLen) {
            uint64_t newTailMain = 0UL;
            uint64_t curPerf = CalculateCurrentPerf(mergeLen, nTail, mCnt, nCnt, newTailMain);
            if (curPerf < perfRes) {
                perfRes = curPerf;
                tailMain = newTailMain;
                baseTailSplitCnt = mergeLen + 1UL;
            }
        }
        return true;
    }

    // ── CalculateCurrentPerf (verbatim math) ──
    uint64_t CalculateCurrentPerf(
        uint64_t mergeLen, uint64_t nTail, uint64_t mCnt, uint64_t nCnt, uint64_t& newTailMain)
    {
        uint64_t totalWindows = ops::CeilDiv<uint64_t>(nCnt * mCnt, compile_.aicNum);
        newTailMain = ops::CeilAlign(
            ops::CeilDiv((mergeLen * win_.baseN + nTail), mergeLen + 1UL),
            static_cast<uint64_t>(BASIC_BLOCK_SIZE_16));
        if (win_.baseN < newTailMain) {
            return static_cast<uint64_t>(-1);
        }
        uint64_t newTailLast = mergeLen * (win_.baseN - newTailMain) + nTail;
        uint64_t newMainRound = 0UL;
        uint64_t newTailRound = 0UL;

        if (mergeLen < nCnt - 1UL) {
            newMainRound = ops::CeilDiv<uint64_t>(
                (nCnt - 1UL - mergeLen) * mCnt + (mergeLen + 1UL) * mCnt % compile_.aicNum, compile_.aicNum);
        }
        if (mergeLen > 0UL) {
            if (totalWindows < newMainRound) {
                return static_cast<uint64_t>(-1);
            }
            newTailRound = std::min(
                ops::CeilDiv<uint64_t>(mergeLen * mCnt + mCnt % compile_.aicNum, compile_.aicNum),
                totalWindows - newMainRound);
        }

        if (totalWindows < newMainRound + newTailRound) {
            return static_cast<uint64_t>(-1);
        }
        return newMainRound * win_.baseN + newTailRound * newTailMain +
               (totalWindows - newMainRound - newTailRound) * newTailLast;
    }

    // ── Build output tiling data ──
    DualLevelQuantBatchMatmulBasicTilingData BuildTilingData()
    {
        usedCoreNum_ = CalBlockDim();

        DualLevelQuantBatchMatmulBasicTilingData td;
        td.l1BufferNum = DB_SIZE;
        td.hasBias = info_.hasBias;
        td.l2CacheDisable = L2CacheMode::L2_CACHE_DEFAULT;
        td.usedCoreNum = usedCoreNum_;
        td.mSize = static_cast<uint32_t>(info_.mSize);
        td.nSize = static_cast<uint32_t>(info_.nSize);
        td.kSize = static_cast<uint32_t>(info_.kSize);
        td.mL1Size = static_cast<uint32_t>(win_.baseM);
        td.nL1Size = static_cast<uint32_t>(win_.baseN);
        td.kL1Size = static_cast<uint32_t>(win_.baseK);
        td.level0GroupSize = static_cast<uint32_t>(info_.level0GroupSize);

        td.mTailTile = static_cast<uint32_t>(win_.mTailTile);
        td.nTailTile = static_cast<uint32_t>(win_.nTailTile);
        td.mBaseTailSplitCnt = static_cast<uint32_t>(win_.mBaseTailSplitCnt);
        td.nBaseTailSplitCnt = static_cast<uint32_t>(win_.nBaseTailSplitCnt);
        td.mTailMain = static_cast<uint32_t>(win_.mTailMain);
        td.nTailMain = static_cast<uint32_t>(win_.nTailMain);

        printf("[Tiling] M=%u N=%u K=%u, baseM=%u baseN=%u baseK=%u, usedCoreNum=%u\n",
               td.mSize, td.nSize, td.kSize, td.mL1Size, td.nL1Size, td.kL1Size, td.usedCoreNum);
        printf("[Tiling] mTailTile=%u nTailTile=%u mBaseTailSplitCnt=%u nBaseTailSplitCnt=%u mTailMain=%u nTailMain=%u\n",
               td.mTailTile, td.nTailTile, td.mBaseTailSplitCnt, td.nBaseTailSplitCnt, td.mTailMain, td.nTailMain);

        return td;
    }
};

// ── Public API ──

#ifndef STUB_FILL_COMPILE_INFO
CompileInfo FillCompileInfo()
{
    auto ascendcPlatform = platform_ascendc::PlatformAscendCManager::GetInstance();
    CompileInfo ci;
    ci.aicNum = ascendcPlatform->GetCoreNumAic();
    ci.aivNum = ascendcPlatform->GetCoreNumAiv();
    ascendcPlatform->GetCoreMemSize(platform_ascendc::CoreMemType::L0_A, ci.l0aSize);
    ascendcPlatform->GetCoreMemSize(platform_ascendc::CoreMemType::L0_B, ci.l0bSize);
    ascendcPlatform->GetCoreMemSize(platform_ascendc::CoreMemType::L0_C, ci.l0cSize);
    ascendcPlatform->GetCoreMemSize(platform_ascendc::CoreMemType::L1, ci.l1Size);
    ascendcPlatform->GetCoreMemSize(platform_ascendc::CoreMemType::UB, ci.ubSize);
    return ci;
}
#endif

DualLevelQuantBatchMatmulBasicTilingData ComputeTiling(
    const MatmulInfo& info, const CompileInfo& compile)
{
    TilingASW tiling(info, compile);
    return tiling.Compute();
}

} // namespace dual_level_quant_batch_matmul
