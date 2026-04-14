/**
 * Standalone tiling generator for MXFP4 quantized matmul.
 *
 * Extracts the host-side tiling logic from the matmul_recipes sample and
 * runs it without CANN device dependencies. Hardware parameters default to
 * Atlas 800T A2 (Ascend 910B) and can be overridden via command-line flags.
 *
 * Usage:
 *   ./tiling_gen <M> <N> <K> [--aic-num <n>] [--l1-size <bytes>]
 *                              [--l0a-size <bytes>] [--l0b-size <bytes>]
 *                              [--l0c-size <bytes>] [--ub-size <bytes>]
 */

#include <cstdint>
#include <cstdlib>
#include <cstring>
#include <iostream>
#include <stdexcept>
#include <string>

#include "tiling/quant_matmul_mx_tiling_swat.h"
#include "tiling/quant_matmul_mx_tiling_a_full_load.h"

namespace {

uint64_t ParseUint64(const char* s, const char* name)
{
    std::string val(s);
    if (val.empty() || val.find_first_not_of("0123456789") != std::string::npos) {
        throw std::invalid_argument(std::string(name) + " must be a positive integer");
    }
    uint64_t v = std::stoull(val);
    if (v == 0UL) {
        throw std::invalid_argument(std::string(name) + " must be > 0");
    }
    return v;
}

void PrintUsage(const char* prog)
{
    std::cerr << "Usage: " << prog << " <M> <N> <K> [options]\n"
              << "Options:\n"
              << "  --aic-num  <n>      AIC core count  (default 20)\n"
              << "  --l1-size  <bytes>  L1 size per core (default 1048576)\n"
              << "  --l0a-size <bytes>  L0A size         (default 65536)\n"
              << "  --l0b-size <bytes>  L0B size         (default 65536)\n"
              << "  --l0c-size <bytes>  L0C size         (default 131072)\n"
              << "  --ub-size  <bytes>  UB size          (default 196608)\n";
}

} // namespace

int main(int argc, char* argv[])
{
    if (argc < 4) {
        PrintUsage(argv[0]);
        return 1;
    }

    uint64_t M = 0, N = 0, K = 0;
    try {
        M = ParseUint64(argv[1], "M");
        N = ParseUint64(argv[2], "N");
        K = ParseUint64(argv[3], "K");
    } catch (const std::exception& e) {
        std::cerr << e.what() << "\n";
        PrintUsage(argv[0]);
        return 1;
    }

    if (K % 2 != 0) {
        std::cerr << "ERROR: K must be an even number\n";
        return 1;
    }

    QuantMatmulPlatformInfo platInfo;
    platInfo.aicNum = 32;
    platInfo.aivNum = 64;
    platInfo.ubSize = 253952;
    platInfo.l1Size = 524288;
    platInfo.l0aSize = 65536;
    platInfo.l0bSize = 65536;
    platInfo.l0cSize = 262144;
    platInfo.l2Size = 134217728;
    platInfo.btSize = 4096;

    for (int i = 4; i < argc; i += 2) {
        if (i + 1 >= argc) {
            std::cerr << "Missing value for " << argv[i] << "\n";
            return 1;
        }
        uint64_t v = ParseUint64(argv[i + 1], argv[i]);
        if (std::strcmp(argv[i], "--aic-num") == 0)       platInfo.aicNum = v;
        else if (std::strcmp(argv[i], "--l1-size") == 0)  platInfo.l1Size = v;
        else if (std::strcmp(argv[i], "--l0a-size") == 0) platInfo.l0aSize = v;
        else if (std::strcmp(argv[i], "--l0b-size") == 0) platInfo.l0bSize = v;
        else if (std::strcmp(argv[i], "--l0c-size") == 0) platInfo.l0cSize = v;
        else if (std::strcmp(argv[i], "--ub-size") == 0)  platInfo.ubSize = v;
        else {
            std::cerr << "Unknown option: " << argv[i] << "\n";
            PrintUsage(argv[0]);
            return 1;
        }
    }

    std::cout << "========================================\n";
    std::cout << "  MXFP4 Tiling Generator (Standalone)\n";
    std::cout << "========================================\n";
    std::cout << "Input shape: M=" << M << ", N=" << N << ", K=" << K << "\n";
    std::cout << "Platform:    aicNum=" << platInfo.aicNum
              << ", L1=" << platInfo.l1Size
              << ", L0A=" << platInfo.l0aSize
              << ", L0B=" << platInfo.l0bSize
              << ", L0C=" << platInfo.l0cSize
              << ", UB=" << platInfo.ubSize << "\n\n";

    // --- SWAT strategy ---
    std::cout << "--- [1] SWAT (streaming, no full load) ---\n";
    {
        QuantMatmulTilingData tilingSwat;
        QuantMatmulTilingSwat<DataType::FP4, DataType::FP4> swatEngine;
        swatEngine.SetPlatformInfo(platInfo);
        swatEngine.GetTilingData(M, N, K, tilingSwat);
    }

    // --- A-Full-Load strategy ---
    std::cout << "\n--- [2] A-Full-Load ---\n";
    {
        QuantMatmulTilingData tilingAFL;
        QuantMatmulTilingAFullLoad<DataType::FP4, DataType::FP4> aflEngine;
        aflEngine.SetPlatformInfo(platInfo);
        try {
            aflEngine.GetTilingData(M, N, K, tilingAFL);
        } catch (const std::exception& e) {
            std::cout << "  A-Full-Load not applicable for this shape: " << e.what() << "\n";
        }
    }

    return 0;
}
