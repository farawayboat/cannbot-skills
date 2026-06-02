/**
 * \file test_tiling.cpp
 * \brief Standalone tiling test — compiles with g++, no SDK kernel dependency.
 *
 * Manually fills CompileInfo with typical Atlas A2 (dav-3510) values,
 * then runs ComputeTiling with various M/N/K shapes.
 */

#include <cassert>
#include <cstdio>
#include <cstdint>
#include <stdexcept>
#include <string>
#include <vector>

// Pull in tiling API
#include "dual_level_quant_batch_matmul_tiling.h"
#include "dual_level_quant_batch_matmul_tilingdata.h"

using namespace dual_level_quant_batch_matmul;

// ── Typical Atlas A2 (dav-3510) platform values ──
static CompileInfo MakeAtlasA2CompileInfo()
{
    CompileInfo ci;
    ci.aicNum = 32;
    ci.aivNum = 64;
    ci.ubSize = 262144;   // 256 KB
    ci.l1Size = 1048576;  // 1 MB
    ci.l0cSize = 65536;   // 64 KB
    ci.l0aSize = 32768;   // 32 KB
    ci.l0bSize = 32768;   // 32 KB
    return ci;
}

struct TestCase {
    std::string name;
    uint64_t m, n, k;
    bool hasBias;
    // Expected sanity constraints (not exact values, but invariants)
    bool expectSmallBlock;  // oriBlock < aicNum → AdjustBasicBlock path
};

static void PrintTilingData(const DualLevelQuantBatchMatmulBasicTilingData& td)
{
    printf("  l1BufferNum=%u hasBias=%s l2Cache=%u usedCoreNum=%u\n",
           td.l1BufferNum, td.hasBias ? "true" : "false",
           static_cast<uint32_t>(td.l2CacheDisable), td.usedCoreNum);
    printf("  mSize=%u nSize=%u kSize=%u\n", td.mSize, td.nSize, td.kSize);
    printf("  mL1Size=%u nL1Size=%u kL1Size=%u level0GroupSize=%u\n",
           td.mL1Size, td.nL1Size, td.kL1Size, td.level0GroupSize);
    printf("  mTailTile=%u nTailTile=%u mBaseTailSplitCnt=%u nBaseTailSplitCnt=%u\n",
           td.mTailTile, td.nTailTile, td.mBaseTailSplitCnt, td.nBaseTailSplitCnt);
    printf("  mTailMain=%u nTailMain=%u\n", td.mTailMain, td.nTailMain);
}

static bool ValidateTiling(const DualLevelQuantBatchMatmulBasicTilingData& td,
                           const MatmulInfo& info, const CompileInfo& ci)
{
    bool ok = true;

    // 1. usedCoreNum must be <= aicNum and > 0
    if (td.usedCoreNum == 0 || td.usedCoreNum > ci.aicNum) {
        printf("  [FAIL] usedCoreNum=%u out of range (0, %u]\n", td.usedCoreNum, ci.aicNum);
        ok = false;
    }

    // 2. baseM must be <= M and aligned to 64 (fp4 L1 align: 32 bytes * 2 elem/byte)
    if (td.mL1Size > info.mSize) {
        printf("  [FAIL] mL1Size=%u > mSize=%lu\n", td.mL1Size, (unsigned long)info.mSize);
        ok = false;
    }
    if (td.mL1Size % 64 != 0 && td.mL1Size != info.mSize) {
        printf("  [WARN] mL1Size=%u not aligned to 64 (may be clamped to M)\n", td.mL1Size);
    }

    // 3. baseN must be <= N and aligned to 16
    if (td.nL1Size > info.nSize) {
        printf("  [FAIL] nL1Size=%u > nSize=%lu\n", td.nL1Size, (unsigned long)info.nSize);
        ok = false;
    }
    if (td.nL1Size % 16 != 0 && td.nL1Size != info.nSize) {
        printf("  [WARN] nL1Size=%u not aligned to 16 (may be clamped to N)\n", td.nL1Size);
    }

    // 4. baseK must be aligned to 64 (MICROSCALE_GROUP_SIZE * MXFP_MULTI_BASE_SIZE)
    if (td.kL1Size % 64 != 0) {
        printf("  [FAIL] kL1Size=%u not aligned to 64\n", td.kL1Size);
        ok = false;
    }

    // 5. Shape fields must match input
    if (td.mSize != info.mSize || td.nSize != info.nSize || td.kSize != info.kSize) {
        printf("  [FAIL] shape mismatch: td=(%u,%u,%u) vs info=(%lu,%lu,%lu)\n",
               td.mSize, td.nSize, td.kSize,
               (unsigned long)info.mSize, (unsigned long)info.nSize, (unsigned long)info.kSize);
        ok = false;
    }

    // 6. hasBias must match
    if (td.hasBias != info.hasBias) {
        printf("  [FAIL] hasBias mismatch: td=%s vs info=%s\n",
               td.hasBias ? "true" : "false", info.hasBias ? "true" : "false");
        ok = false;
    }

    // 7. l1BufferNum must be 2 (double buffer)
    if (td.l1BufferNum != 2) {
        printf("  [FAIL] l1BufferNum=%u != 2\n", td.l1BufferNum);
        ok = false;
    }

    return ok;
}

int main()
{
    CompileInfo ci = MakeAtlasA2CompileInfo();
    printf("=== Atlas A2 CompileInfo ===\n");
    printf("  aicNum=%u aivNum=%u ubSize=%lu l1Size=%lu\n",
           ci.aicNum, ci.aivNum, (unsigned long)ci.ubSize, (unsigned long)ci.l1Size);
    printf("  l0aSize=%lu l0bSize=%lu l0cSize=%lu\n\n",
           (unsigned long)ci.l0aSize, (unsigned long)ci.l0bSize, (unsigned long)ci.l0cSize);

    std::vector<TestCase> tests = {
        // Case 1: Large shape — full tiles, multi-window
        {"Large square (M=4096, N=4096, K=8192)", 4096, 4096, 8192, false, false},
        // Case 2: Small M — triggers AdjustBasicBlock
        {"Small M (M=64, N=4096, K=4096)", 64, 4096, 4096, false, true},
        // Case 3: Non-aligned M — tail tile optimization
        {"Non-aligned M (M=300, N=2048, K=1024)", 300, 2048, 1024, false, false},
        // Case 4: Very small shape — single tile
        {"Tiny (M=16, N=16, K=128)", 16, 16, 128, false, true},
        // Case 5: Large K — baseK clamping
        {"Large K (M=1024, N=1024, K=16384)", 1024, 1024, 16384, false, false},
        // Case 6: With bias
        {"With bias (M=512, N=512, K=2048)", 512, 512, 2048, true, false},
        // Case 7: Tall matrix — M >> N
        {"Tall (M=8192, N=128, K=4096)", 8192, 128, 4096, false, false},
        // Case 8: Wide matrix — N >> M
        {"Wide (M=128, N=8192, K=4096)", 128, 8192, 4096, false, false},
    };

    int pass = 0;
    int fail = 0;
    for (const auto& tc : tests) {
        printf("─── Test: %s ───\n", tc.name.c_str());

        MatmulInfo info;
        info.mSize = tc.m;
        info.nSize = tc.n;
        info.kSize = tc.k;
        info.hasBias = tc.hasBias;

        try {
            auto td = ComputeTiling(info, ci);
            PrintTilingData(td);
            if (ValidateTiling(td, info, ci)) {
                printf("  [PASS]\n\n");
                pass++;
            } else {
                printf("  [FAIL] validation error\n\n");
                fail++;
            }
        } catch (const std::exception& e) {
            printf("  [FAIL] exception: %s\n\n", e.what());
            fail++;
        }
    }

    printf("=== Summary: %d passed, %d failed, %d total ===\n", pass, fail, pass + fail);
    return fail > 0 ? 1 : 0;
}
