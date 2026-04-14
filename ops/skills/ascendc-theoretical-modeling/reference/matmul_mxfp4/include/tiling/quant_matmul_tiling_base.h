/**
 * Base class for tiling — standalone version.
 * Replaces PlatformAscendCManager with configurable defaults.
 */

#ifndef QUANT_MATMUL_TILING_BASE_H
#define QUANT_MATMUL_TILING_BASE_H

#include <algorithm>
#include <cstdint>
#include <cstdio>

#include "host_utils/common_utils.h"
#include "quant_matmul_tiling_common.h"
#include "quant_matmul_tiling_data.h"

template <DataType aDataType, DataType bDataType>
class QuantMatmulTilingBase {
public:
    QuantMatmulTilingBase() = default;
    virtual ~QuantMatmulTilingBase() = default;

    void SetPlatformInfo(const QuantMatmulPlatformInfo& info)
    {
        platformInfoOverride_ = info;
        usePlatformOverride_ = true;
    }

    void GetTilingData(uint64_t m, uint64_t n, uint64_t k, QuantMatmulTilingData& tilingData)
    {
        args_ = {};
        platformInfo_ = {};
        runInfo_ = {};

        InitCompileInfo();
        InitShapeArgs(m, n, k);
        DoOpTiling(tilingData);
        PrintTilingData(tilingData);
    }

protected:
    QuantMatmulArgs args_{};
    QuantMatmulPlatformInfo platformInfo_{};
    QuantMatmulRunInfo runInfo_{};

    virtual const char* TilingName() const = 0;
    virtual void DoOpTiling(QuantMatmulTilingData& tilingData) = 0;

private:
    bool usePlatformOverride_{false};
    QuantMatmulPlatformInfo platformInfoOverride_{};

    void PrintTilingData(const QuantMatmulTilingData& tilingData) const
    {
        printf("[QuantMatmul Strategy]\n");
        printf("  strategy           : %s\n", TilingName());
        printf("[QuantMatmul Tiling Data]\n");
        printf("  usedCoreNum        : %u\n", tilingData.usedCoreNum);
        printf("  m                  : %u\n", tilingData.m);
        printf("  n                  : %u\n", tilingData.n);
        printf("  k                  : %u\n", tilingData.k);
        printf("  baseM              : %u\n", tilingData.baseM);
        printf("  baseN              : %u\n", tilingData.baseN);
        printf("  baseK              : %u\n", tilingData.baseK);
        printf("  scaleKL1           : %u\n", tilingData.scaleKL1);
        printf("  mTailTile          : %u\n", tilingData.mTailTile);
        printf("  nTailTile          : %u\n", tilingData.nTailTile);
        printf("  mBaseTailSplitCnt  : %u\n", tilingData.mBaseTailSplitCnt);
        printf("  nBaseTailSplitCnt  : %u\n", tilingData.nBaseTailSplitCnt);
        printf("  mTailMain          : %u\n", tilingData.mTailMain);
        printf("  nTailMain          : %u\n", tilingData.nTailMain);
        printf("  stepK              : %u\n", tilingData.stepK);
        printf("  nBufferNum         : %u\n", tilingData.nBufferNum);
        printf("  dbL0c              : %u\n", tilingData.dbL0c);
    }

    void InitCompileInfo()
    {
        if (usePlatformOverride_) {
            platformInfo_ = platformInfoOverride_;
            return;
        }

        // Ascend950PR_9589 (from Ascend950PR_9589.ini)
        platformInfo_.aicNum = 32;
        platformInfo_.aivNum = 64;
        platformInfo_.ubSize = 253952;    // ~248 KB
        platformInfo_.l1Size = 524288;    // 512 KB
        platformInfo_.l0aSize = 65536;    // 64 KB
        platformInfo_.l0bSize = 65536;    // 64 KB
        platformInfo_.l0cSize = 262144;   // 256 KB
        platformInfo_.l2Size = 134217728; // 128 MB
        platformInfo_.btSize = 4096;
    }

    void InitShapeArgs(uint64_t m, uint64_t n, uint64_t k)
    {
        args_.m = m;
        args_.n = n;
        args_.k = k;
    }
};

#endif // QUANT_MATMUL_TILING_BASE_H
