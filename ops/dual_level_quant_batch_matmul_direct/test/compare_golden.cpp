/**
 * Compare CPU golden with NPU-aware golden to diagnose the mismatch.
 *
 * Tests two hypotheses:
 * 1. Host generates x2 in ND format, kernel expects NZ format
 * 2. The "NZ golden" (using ND data interpreted as NZ) matches NPU output
 *
 * Build: g++ -O2 -std=c++17 -o compare_golden compare_golden.cpp -lm
 * Run:   ./compare_golden
 */

#include <algorithm>
#include <cassert>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <random>
#include <vector>

constexpr uint64_t M = 256;
constexpr uint64_t N = 256;
constexpr uint64_t K = 512;
constexpr uint64_t C0 = 64;  // fp4 C0 size (ONE_BLK_SIZE * 2 = 64 elements)
constexpr uint64_t BLOCK_CUBE = 16;

static const float kFp4E2M1Values[] = {0.0f, 0.5f, 1.0f, 1.5f, 2.0f, 3.0f, 4.0f, 6.0f};

// ── Same data generation as main.asc ──
void GenerateFp4x2Matrix(std::vector<uint8_t>& packed, uint64_t rows, uint64_t cols, std::mt19937& rng)
{
    uint64_t colsAligned = (cols + 1) / 2 * 2;
    packed.resize(rows * colsAligned / 2, 0);
    std::uniform_int_distribution<int> dist(0, 7);
    for (uint64_t r = 0; r < rows; ++r) {
        for (uint64_t c = 0; c < cols; c += 2) {
            uint8_t hi = static_cast<uint8_t>(dist(rng));
            uint8_t lo = (c + 1 < cols) ? static_cast<uint8_t>(dist(rng)) : 0;
            packed[r * colsAligned / 2 + c / 2] = (hi << 4) | lo;
        }
    }
}

float GetFp4Val(const std::vector<uint8_t>& packed, uint64_t cols, uint64_t r, uint64_t c)
{
    uint64_t colsAligned = (cols + 1) / 2 * 2;
    uint8_t byte = packed[r * colsAligned / 2 + c / 2];
    uint8_t nibble = (c % 2 == 0) ? (byte >> 4) : (byte & 0x0F);
    return kFp4E2M1Values[nibble & 0x07];
}

// ── Golden: y = x1 @ x2^T, both in ND format ──
void ComputeGoldenND(
    const std::vector<uint8_t>& x1Packed, const std::vector<uint8_t>& x2Packed,
    std::vector<float>& yOut, uint64_t m, uint64_t n, uint64_t k)
{
    yOut.resize(m * n, 0.0f);
    for (uint64_t i = 0; i < m; ++i) {
        for (uint64_t j = 0; j < n; ++j) {
            float sum = 0.0f;
            for (uint64_t p = 0; p < k; ++p) {
                float x1Val = GetFp4Val(x1Packed, k, i, p);
                float x2Val = GetFp4Val(x2Packed, k, j, p);
                sum += x1Val * x2Val;
            }
            yOut[i * n + j] = sum;
        }
    }
}

// ── Convert ND to NZ format ──
// ND: [rows, cols] row-major, fp4x2 packed
// NZ: [cols/C0, rows_aligned, C0] where rows_aligned = CeilAlign(rows, BLOCK_CUBE)
void ConvertNdToNz(
    const std::vector<uint8_t>& ndPacked, std::vector<uint8_t>& nzPacked,
    uint64_t rows, uint64_t cols)
{
    uint64_t rowsAligned = ((rows + BLOCK_CUBE - 1) / BLOCK_CUBE) * BLOCK_CUBE;
    uint64_t kBlocks = cols / C0;
    uint64_t nzBytes = kBlocks * rowsAligned * C0 / 2;
    nzPacked.resize(nzBytes, 0);

    for (uint64_t r = 0; r < rows; ++r) {
        for (uint64_t c = 0; c < cols; ++c) {
            // ND position
            uint64_t ndColsAligned = (cols + 1) / 2 * 2;
            uint8_t ndByte = ndPacked[r * ndColsAligned / 2 + c / 2];
            uint8_t ndNibble = (c % 2 == 0) ? (ndByte >> 4) : (ndByte & 0x0F);

            // NZ position: [c/C0, r, c%C0]
            uint64_t kb = c / C0;
            uint64_t nzIdx = kb * rowsAligned * C0 + r * C0 + (c % C0);
            uint8_t& nzByte = nzPacked[nzIdx / 2];
            if (nzIdx % 2 == 0) {
                nzByte = (nzByte & 0x0F) | (ndNibble << 4);
            } else {
                nzByte = (nzByte & 0xF0) | ndNibble;
            }
        }
    }
}

// Get fp4 value from NZ packed data
float GetFp4ValNz(const std::vector<uint8_t>& nzPacked, uint64_t rowsAligned, uint64_t n, uint64_t k)
{
    uint64_t kb = k / C0;
    uint64_t nzIdx = kb * rowsAligned * C0 + n * C0 + (k % C0);
    uint8_t byte = nzPacked[nzIdx / 2];
    uint8_t nibble = (nzIdx % 2 == 0) ? (byte >> 4) : (byte & 0x0F);
    return kFp4E2M1Values[nibble & 0x07];
}

// ── NPU-aware golden: x1 in ND, x2 in ND but interpreted as NZ by kernel ──
// The kernel reads x2 ND data using NZ addressing.
// For NZ index (n, k), the kernel reads from ND byte offset that corresponds to
// NZ layout [K/C0, N_aligned, C0].
void ComputeNpuAwareGolden(
    const std::vector<uint8_t>& x1Packed, const std::vector<uint8_t>& x2NdPacked,
    std::vector<float>& yOut, uint64_t m, uint64_t n, uint64_t k)
{
    yOut.resize(m * n, 0.0f);
    uint64_t nAligned = ((n + BLOCK_CUBE - 1) / BLOCK_CUBE) * BLOCK_CUBE;

    for (uint64_t i = 0; i < m; ++i) {
        for (uint64_t j = 0; j < n; ++j) {
            float sum = 0.0f;
            for (uint64_t p = 0; p < k; ++p) {
                float x1Val = GetFp4Val(x1Packed, k, i, p);

                // Kernel reads x2 using NZ addressing on ND data
                // NZ index: (j, p) → linear NZ index = (p/C0) * nAligned * C0 + j * C0 + (p % C0)
                uint64_t kb = p / C0;
                uint64_t nzLinearIdx = kb * nAligned * C0 + j * C0 + (p % C0);

                // Convert NZ linear index to ND (row, col) in the x2 ND buffer
                // ND is [N, K] packed: row = nzLinearIdx / K, col = nzLinearIdx % K
                uint64_t ndRow = nzLinearIdx / k;
                uint64_t ndCol = nzLinearIdx % k;

                float x2Val = 0.0f;
                if (ndRow < n && ndCol < k) {
                    x2Val = GetFp4Val(x2NdPacked, k, ndRow, ndCol);
                }
                sum += x1Val * x2Val;
            }
            yOut[i * n + j] = sum;
        }
    }
}

// ── Proper NZ golden: x1 in ND, x2 converted to NZ ──
void ComputeProperNzGolden(
    const std::vector<uint8_t>& x1Packed, const std::vector<uint8_t>& x2NzPacked,
    std::vector<float>& yOut, uint64_t m, uint64_t n, uint64_t k)
{
    yOut.resize(m * n, 0.0f);
    uint64_t nAligned = ((n + BLOCK_CUBE - 1) / BLOCK_CUBE) * BLOCK_CUBE;

    for (uint64_t i = 0; i < m; ++i) {
        for (uint64_t j = 0; j < n; ++j) {
            float sum = 0.0f;
            for (uint64_t p = 0; p < k; ++p) {
                float x1Val = GetFp4Val(x1Packed, k, i, p);
                float x2Val = GetFp4ValNz(x2NzPacked, nAligned, j, p);
                sum += x1Val * x2Val;
            }
            yOut[i * n + j] = sum;
        }
    }
}

void CompareResults(const char* name, const std::vector<float>& actual,
                    const std::vector<float>& expected, float atol)
{
    size_t mismatches = 0;
    float maxAbsErr = 0.0f;
    double sumAbsErr = 0.0;
    for (size_t i = 0; i < actual.size(); ++i) {
        float err = std::fabs(actual[i] - expected[i]);
        sumAbsErr += err;
        maxAbsErr = std::max(maxAbsErr, err);
        if (err > atol) mismatches++;
    }
    printf("  %s: total=%zu, mismatches(atol=%.1f)=%zu, maxAbsErr=%.1f, meanAbsErr=%.3f\n",
           name, actual.size(), atol, mismatches, maxAbsErr, sumAbsErr / actual.size());
}

int main()
{
    printf("=== Diagnosing dual_level_quant_batch_matmul mismatch ===\n");
    printf("Shape: M=%lu, N=%lu, K=%lu, C0=%lu, BLOCK_CUBE=%lu\n", M, N, K, C0, BLOCK_CUBE);

    std::mt19937 rng(42);
    std::vector<uint8_t> x1Packed, x2NdPacked;
    GenerateFp4x2Matrix(x1Packed, M, K, rng);
    GenerateFp4x2Matrix(x2NdPacked, N, K, rng);

    // Convert x2 from ND to NZ
    std::vector<uint8_t> x2NzPacked;
    ConvertNdToNz(x2NdPacked, x2NzPacked, N, K);

    // Compute three goldens
    printf("\n[1] Computing ND golden (y = x1 @ x2^T, both ND)...\n");
    std::vector<float> yNdGolden;
    ComputeGoldenND(x1Packed, x2NdPacked, yNdGolden, M, N, K);

    printf("[2] Computing NPU-aware golden (x2 ND data interpreted as NZ)...\n");
    std::vector<float> yNpuAwareGolden;
    ComputeNpuAwareGolden(x1Packed, x2NdPacked, yNpuAwareGolden, M, N, K);

    printf("[3] Computing proper NZ golden (x2 converted to NZ)...\n");
    std::vector<float> yProperNzGolden;
    ComputeProperNzGolden(x1Packed, x2NzPacked, yProperNzGolden, M, N, K);

    // Cross-validate
    printf("\n--- Cross-validation ---\n");
    CompareResults("ND golden vs proper NZ golden", yNdGolden, yProperNzGolden, 1e-3f);
    CompareResults("ND golden vs NPU-aware golden", yNdGolden, yNpuAwareGolden, 1.0f);

    // Print samples
    printf("\n--- Sample comparison (first 4x8) ---\n");
    printf("  [i,j]    ND_golden   NPU_aware   Proper_NZ\n");
    for (int i = 0; i < 4; ++i) {
        for (int j = 0; j < 8; ++j) {
            size_t idx = i * N + j;
            printf("  [%d,%d]    %8.2f   %8.2f   %8.2f\n",
                   i, j, yNdGolden[idx], yNpuAwareGolden[idx], yProperNzGolden[idx]);
        }
    }

    // NPU output from actual run (bf16, first 10 values from mismatch log)
    float npuBf16First10[] = {2512, 2544, 2592, 2720, 2480, 2544, 2720, 2512, 2608, 2528};
    float ndGoldenFirst10[10];
    float npuAwareFirst10[10];
    for (int i = 0; i < 10; ++i) {
        ndGoldenFirst10[i] = yNdGolden[i];
        npuAwareFirst10[i] = yNpuAwareGolden[i];
    }

    printf("\n--- NPU output vs golden models (first 10 elements) ---\n");
    printf("  [idx]   NPU_bf16   ND_golden   NPU_aware   |NPU-ND|   |NPU-aware|\n");
    for (int i = 0; i < 10; ++i) {
        float errNd = std::fabs(npuBf16First10[i] - ndGoldenFirst10[i]);
        float errAware = std::fabs(npuBf16First10[i] - npuAwareFirst10[i]);
        printf("  [%2d]    %7.0f    %8.2f   %8.2f    %6.1f     %7.1f\n",
               i, npuBf16First10[i], ndGoldenFirst10[i], npuAwareFirst10[i], errNd, errAware);
    }

    printf("\n=== Conclusion ===\n");
    printf("If |NPU - NPU_aware| << |NPU - ND_golden|, the root cause is:\n");
    printf("  Host generates x2 in ND format, but kernel expects NZ format.\n");
    printf("  Fix: convert x2 to NZ format before H2D copy.\n");

    return 0;
}
