/**
 * CPU Golden Test for dual_level_quant_batch_matmul
 *
 * Mirrors the exact data generation and golden computation from main.asc.
 * Compiles with g++ and runs on CPU — no NPU required.
 *
 * This test:
 *   1. Generates fp4x2_e2m1 packed inputs (same seed, same distribution as main.asc)
 *   2. Generates level0 (float32) and level1 (e8m0) scale tensors
 *   3. Dequantizes: x_dequant = fp4_val * level0_scale * 2^(level1_scale - 127)
 *   4. Computes y = x1_dequant @ x2_dequant^T  (matmul)
 *   5. Outputs bf16/fp16 golden results
 *   6. Cross-validates against a naive reference
 *
 * Build: g++ -O2 -std=c++17 -o golden_test golden_test.cpp -lm
 * Run:   ./golden_test
 */

#include <algorithm>
#include <cassert>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <random>
#include <vector>

// ── Problem shape (same as main.asc) ──
constexpr uint64_t M = 256;
constexpr uint64_t N = 256;
constexpr uint64_t K = 512;
constexpr uint64_t LEVEL0_GROUP_SIZE = 512;
constexpr uint64_t LEVEL1_GROUP_SIZE = 32;
constexpr bool HAS_BIAS = false;

// ── fp4 e2m1 representable values (unsigned magnitude) ──
static const float kFp4E2M1Values[] = {0.0f, 0.5f, 1.0f, 1.5f, 2.0f, 3.0f, 4.0f, 6.0f};

// ── BFloat16 helpers ──
struct BFloat16 {
    uint16_t bits;
};

uint16_t FloatToBf16Bits(float value)
{
    uint32_t bits = 0;
    std::memcpy(&bits, &value, sizeof(bits));
    const uint32_t lsb = (bits >> 16) & 1U;
    const uint32_t roundingBias = 0x7FFFU + lsb;
    return static_cast<uint16_t>((bits + roundingBias) >> 16);
}

float Bf16BitsToFloat(uint16_t bits)
{
    const uint32_t value = static_cast<uint32_t>(bits) << 16;
    float result = 0.0f;
    std::memcpy(&result, &value, sizeof(result));
    return result;
}

// ── Float16 helpers (IEEE 754 half) ──
struct Float16 {
    uint16_t bits;
};

// Simple float -> fp16 conversion (handles normal range)
uint16_t FloatToFp16Bits(float value)
{
    uint32_t fbits = 0;
    std::memcpy(&fbits, &value, sizeof(fbits));
    uint32_t sign = (fbits >> 16) & 0x8000;
    int32_t exp = ((fbits >> 23) & 0xFF) - 127 + 15;
    uint32_t mantissa = (fbits >> 13) & 0x03FF;

    if (exp <= 0) {
        // subnormal or zero
        if (exp < -10) return static_cast<uint16_t>(sign);
        mantissa = (mantissa | 0x0400) >> (1 - exp);
        return static_cast<uint16_t>(sign | mantissa);
    } else if (exp >= 31) {
        return static_cast<uint16_t>(sign | 0x7C00); // inf
    }
    return static_cast<uint16_t>(sign | (exp << 10) | mantissa);
}

float Fp16BitsToFloat(uint16_t bits)
{
    uint32_t sign = (bits & 0x8000) << 16;
    uint32_t exp = (bits >> 10) & 0x1F;
    uint32_t mantissa = bits & 0x03FF;

    if (exp == 0) {
        if (mantissa == 0) {
            float result = 0.0f;
            uint32_t s = sign;
            std::memcpy(&result, &s, sizeof(result));
            return result;
        }
        // subnormal
        while (!(mantissa & 0x0400)) {
            mantissa <<= 1;
            exp -= 1;
        }
        exp += 1;
        mantissa &= 0x03FF;
    }
    uint32_t fbits = sign | ((exp - 15 + 127) << 23) | (mantissa << 13);
    float result = 0.0f;
    std::memcpy(&result, &fbits, sizeof(result));
    return result;
}

// ── Data generation (identical to main.asc) ──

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

void DequantFp4x2ToFloat(const std::vector<uint8_t>& packed, std::vector<float>& out, uint64_t rows, uint64_t cols)
{
    uint64_t colsAligned = (cols + 1) / 2 * 2;
    out.resize(rows * cols);
    for (uint64_t r = 0; r < rows; ++r) {
        for (uint64_t c = 0; c < cols; ++c) {
            uint8_t byte = packed[r * colsAligned / 2 + c / 2];
            uint8_t nibble = (c % 2 == 0) ? (byte >> 4) : (byte & 0x0F);
            out[r * cols + c] = kFp4E2M1Values[nibble & 0x07];
        }
    }
}

void GenerateLevel0Scale(std::vector<float>& scale, uint64_t outerDim, uint64_t k, uint64_t groupSize)
{
    uint64_t groups = (k + groupSize - 1) / groupSize;
    scale.resize(outerDim * groups, 1.0f);
}

void GenerateLevel1Scale(std::vector<uint8_t>& scale, uint64_t outerDim, uint64_t k, uint64_t groupSize)
{
    uint64_t pairs = (k + 2 * groupSize - 1) / (2 * groupSize);
    scale.resize(outerDim * pairs * 2, 127); // 127 = identity (2^0)
}

// ── Golden computation with full MX dequantization ──
//
// Full formula:
//   x1_dequant[m][k] = fp4_decode(x1[m][k]) * x1_l0scale[m][k/l0GroupSize] * 2^(x1_l1scale[m][k/(2*l1GroupSize), k%2] - 127)
//   x2_dequant[n][k] = fp4_decode(x2[n][k]) * x2_l0scale[n][k/l0GroupSize] * 2^(x2_l1scale[n][k/(2*l1GroupSize), k%2] - 127)
//   y[m][n] = sum_k(x1_dequant[m][k] * x2_dequant[n][k])
//
// With identity scales (l0=1.0, l1=127), this simplifies to y = x1 @ x2^T

void ComputeGoldenFullDequant(
    const std::vector<uint8_t>& x1Packed, const std::vector<uint8_t>& x2Packed,
    const std::vector<float>& x1L0Scale, const std::vector<uint8_t>& x1L1Scale,
    const std::vector<float>& x2L0Scale, const std::vector<uint8_t>& x2L1Scale,
    std::vector<float>& yOut,
    uint64_t m, uint64_t n, uint64_t k,
    uint64_t l0GroupSize, uint64_t l1GroupSize)
{
    yOut.resize(m * n, 0.0f);

    uint64_t kAligned = (k + 1) / 2 * 2;
    uint64_t l0Groups = (k + l0GroupSize - 1) / l0GroupSize;
    uint64_t l1Pairs = (k + 2 * l1GroupSize - 1) / (2 * l1GroupSize);

    for (uint64_t i = 0; i < m; ++i) {
        for (uint64_t j = 0; j < n; ++j) {
            float sum = 0.0f;
            for (uint64_t p = 0; p < k; ++p) {
                // Dequant x1[i][p]
                uint8_t byte1 = x1Packed[i * kAligned / 2 + p / 2];
                uint8_t nibble1 = (p % 2 == 0) ? (byte1 >> 4) : (byte1 & 0x0F);
                float fp4Val1 = kFp4E2M1Values[nibble1 & 0x07];
                float l0s1 = x1L0Scale[i * l0Groups + p / l0GroupSize];
                uint64_t l1Idx1 = i * l1Pairs * 2 + (p / (2 * l1GroupSize)) * 2 + (p % (2 * l1GroupSize) < l1GroupSize ? 0 : 1);
                float l1s1 = std::pow(2.0f, static_cast<float>(x1L1Scale[l1Idx1]) - 127.0f);
                float x1Val = fp4Val1 * l0s1 * l1s1;

                // Dequant x2[j][p]
                uint8_t byte2 = x2Packed[j * kAligned / 2 + p / 2];
                uint8_t nibble2 = (p % 2 == 0) ? (byte2 >> 4) : (byte2 & 0x0F);
                float fp4Val2 = kFp4E2M1Values[nibble2 & 0x07];
                float l0s2 = x2L0Scale[j * l0Groups + p / l0GroupSize];
                uint64_t l1Idx2 = j * l1Pairs * 2 + (p / (2 * l1GroupSize)) * 2 + (p % (2 * l1GroupSize) < l1GroupSize ? 0 : 1);
                float l1s2 = std::pow(2.0f, static_cast<float>(x2L1Scale[l1Idx2]) - 127.0f);
                float x2Val = fp4Val2 * l0s2 * l1s2;

                sum += x1Val * x2Val;
            }
            yOut[i * n + j] = sum;
        }
    }
}

// ── Simplified golden (same as main.asc: no scale) ──
void ComputeGoldenSimple(
    const std::vector<float>& x1Float, const std::vector<float>& x2Float,
    std::vector<float>& yOut, uint64_t m, uint64_t n, uint64_t k)
{
    yOut.resize(m * n, 0.0f);
    for (uint64_t i = 0; i < m; ++i) {
        for (uint64_t j = 0; j < n; ++j) {
            float sum = 0.0f;
            for (uint64_t p = 0; p < k; ++p) {
                sum += x1Float[i * k + p] * x2Float[j * k + p];
            }
            yOut[i * n + j] = sum;
        }
    }
}

// ── Comparison ──
struct CompareResult {
    size_t totalElems;
    size_t mismatchCount;
    float maxAbsErr;
    float meanAbsErr;
    float maxRelErr;
};

CompareResult CompareFloats(
    const char* name,
    const std::vector<float>& actual, const std::vector<float>& expected,
    float atol)
{
    CompareResult cr{};
    cr.totalElems = actual.size();
    double sumAbsErr = 0.0;
    for (size_t i = 0; i < actual.size(); ++i) {
        float err = std::fabs(actual[i] - expected[i]);
        sumAbsErr += err;
        cr.maxAbsErr = std::max(cr.maxAbsErr, err);
        if (expected[i] != 0.0f) {
            float relErr = err / std::fabs(expected[i]);
            cr.maxRelErr = std::max(cr.maxRelErr, relErr);
        }
        if (err > atol) {
            cr.mismatchCount++;
        }
    }
    cr.meanAbsErr = static_cast<float>(sumAbsErr / actual.size());
    return cr;
}

// ── Dump sample data ──
void DumpSample(const char* name, const std::vector<float>& data, uint64_t rows, uint64_t cols, int maxRows = 4, int maxCols = 8)
{
    printf("\n--- %s (first %dx%d of %lux%lu) ---\n", name, maxRows, maxCols, rows, cols);
    for (int r = 0; r < std::min(static_cast<int>(rows), maxRows); ++r) {
        printf("  [%2d]", r);
        for (int c = 0; c < std::min(static_cast<int>(cols), maxCols); ++c) {
            printf(" %8.2f", data[r * cols + c]);
        }
        printf("\n");
    }
}

void DumpFp4Sample(const char* name, const std::vector<uint8_t>& packed, uint64_t rows, uint64_t cols, int maxRows = 4, int maxCols = 8)
{
    uint64_t colsAligned = (cols + 1) / 2 * 2;
    printf("\n--- %s fp4 (first %dx%d of %lux%lu) ---\n", name, maxRows, maxCols, rows, cols);
    for (int r = 0; r < std::min(static_cast<int>(rows), maxRows); ++r) {
        printf("  [%2d]", r);
        for (int c = 0; c < std::min(static_cast<int>(cols), maxCols); ++c) {
            uint8_t byte = packed[r * colsAligned / 2 + c / 2];
            uint8_t nibble = (c % 2 == 0) ? (byte >> 4) : (byte & 0x0F);
            printf(" %8.1f", kFp4E2M1Values[nibble & 0x07]);
        }
        printf("\n");
    }
}

// ── Main ──
int main()
{
    printf("====================================================\n");
    printf("  CPU Golden Test: dual_level_quant_batch_matmul\n");
    printf("  Shape: M=%lu, N=%lu, K=%lu\n", M, N, K);
    printf("  Level0 GroupSize=%lu, Level1 GroupSize=%lu\n", LEVEL0_GROUP_SIZE, LEVEL1_GROUP_SIZE);
    printf("  HasBias=%d\n", HAS_BIAS);
    printf("====================================================\n");

    // 1. Generate inputs (same seed=42 as main.asc)
    std::mt19937 rng(42);

    std::vector<uint8_t> x1Packed, x2Packed;
    GenerateFp4x2Matrix(x1Packed, M, K, rng);
    GenerateFp4x2Matrix(x2Packed, N, K, rng);

    printf("\n[1] Input data generated:\n");
    printf("    x1 packed: %zu bytes (%lu x %lu fp4 elements)\n", x1Packed.size(), M, K);
    printf("    x2 packed: %zu bytes (%lu x %lu fp4 elements)\n", x2Packed.size(), N, K);

    // 2. Generate scales
    std::vector<float> x1L0Scale, x2L0Scale;
    std::vector<uint8_t> x1L1Scale, x2L1Scale;
    GenerateLevel0Scale(x1L0Scale, M, K, LEVEL0_GROUP_SIZE);
    GenerateLevel0Scale(x2L0Scale, N, K, LEVEL0_GROUP_SIZE);
    GenerateLevel1Scale(x1L1Scale, M, K, LEVEL1_GROUP_SIZE);
    GenerateLevel1Scale(x2L1Scale, N, K, LEVEL1_GROUP_SIZE);

    printf("    x1_l0_scale: %zu floats (identity=1.0)\n", x1L0Scale.size());
    printf("    x1_l1_scale: %zu bytes  (identity=e8m0=127)\n", x1L1Scale.size());
    printf("    x2_l0_scale: %zu floats (identity=1.0)\n", x2L0Scale.size());
    printf("    x2_l1_scale: %zu bytes  (identity=e8m0=127)\n", x2L1Scale.size());

    // 3. Dequantize for simple golden
    std::vector<float> x1Float, x2Float;
    DequantFp4x2ToFloat(x1Packed, x1Float, M, K);
    DequantFp4x2ToFloat(x2Packed, x2Float, N, K);

    DumpFp4Sample("x1", x1Packed, M, K);
    DumpFp4Sample("x2", x2Packed, N, K);

    // 4. Compute simplified golden (same as main.asc)
    printf("\n[2] Computing simplified golden (y = x1 @ x2^T, no scale)...\n");
    std::vector<float> ySimple;
    ComputeGoldenSimple(x1Float, x2Float, ySimple, M, N, K);

    // 5. Compute full dequant golden (with MX scales)
    printf("[3] Computing full MX dequant golden...\n");
    std::vector<float> yFullDequant;
    ComputeGoldenFullDequant(x1Packed, x2Packed, x1L0Scale, x1L1Scale, x2L0Scale, x2L1Scale,
                             yFullDequant, M, N, K, LEVEL0_GROUP_SIZE, LEVEL1_GROUP_SIZE);

    // 6. Cross-validate: simplified vs full dequant
    // With identity scales (l0=1.0, l1=127→2^0=1.0), they should be identical
    printf("\n[4] Cross-validation: simplified golden vs full MX dequant golden\n");
    printf("    (With identity scales, these should match exactly)\n");
    CompareResult cr = CompareFloats("simple vs full", ySimple, yFullDequant, 1e-6f);
    printf("    Total elements: %zu\n", cr.totalElems);
    printf("    Mismatches (atol=1e-6): %zu\n", cr.mismatchCount);
    printf("    Max abs error: %e\n", cr.maxAbsErr);
    printf("    Mean abs error: %e\n", cr.meanAbsErr);
    printf("    Max rel error: %e\n", cr.maxRelErr);

    // 7. Show golden output samples
    DumpSample("y_golden (bf16 output)", yFullDequant, M, N, 4, 8);

    // 8. Convert to bf16 and fp16 and show quantization error
    printf("\n[5] BFloat16 quantization analysis:\n");
    std::vector<float> yBf16RoundTrip(M * N);
    float maxBf16Err = 0.0f;
    for (size_t i = 0; i < M * N; ++i) {
        uint16_t bf16Bits = FloatToBf16Bits(yFullDequant[i]);
        yBf16RoundTrip[i] = Bf16BitsToFloat(bf16Bits);
        float err = std::fabs(yFullDequant[i] - yBf16RoundTrip[i]);
        maxBf16Err = std::max(maxBf16Err, err);
    }
    CompareResult bf16Cr = CompareFloats("bf16 roundtrip", yBf16RoundTrip, yFullDequant, 0.0f);
    printf("    BF16 roundtrip max abs error: %e\n", bf16Cr.maxAbsErr);
    printf("    BF16 roundtrip mean abs error: %e\n", bf16Cr.meanAbsErr);

    printf("\n[6] Float16 quantization analysis:\n");
    std::vector<float> yFp16RoundTrip(M * N);
    for (size_t i = 0; i < M * N; ++i) {
        uint16_t fp16Bits = FloatToFp16Bits(yFullDequant[i]);
        yFp16RoundTrip[i] = Fp16BitsToFloat(fp16Bits);
    }
    CompareResult fp16Cr = CompareFloats("fp16 roundtrip", yFp16RoundTrip, yFullDequant, 0.0f);
    printf("    FP16 roundtrip max abs error: %e\n", fp16Cr.maxAbsErr);
    printf("    FP16 roundtrip mean abs error: %e\n", fp16Cr.meanAbsErr);

    // 9. Show statistics
    float yMin = *std::min_element(yFullDequant.begin(), yFullDequant.end());
    float yMax = *std::max_element(yFullDequant.begin(), yFullDequant.end());
    double yMean = 0.0;
    for (auto v : yFullDequant) yMean += v;
    yMean /= yFullDequant.size();

    printf("\n[7] Output statistics:\n");
    printf("    Min: %f\n", yMin);
    printf("    Max: %f\n", yMax);
    printf("    Mean: %f\n", yMean);
    printf("    Elements: %zu\n", yFullDequant.size());

    // 10. Summary
    printf("\n====================================================\n");
    if (cr.mismatchCount == 0) {
        printf("  PASS: Simplified golden == Full dequant golden\n");
        printf("  (identity scales correctly produce identical results)\n");
    } else {
        printf("  FAIL: %zu mismatches between simplified and full golden\n", cr.mismatchCount);
    }
    printf("====================================================\n");

    printf("\nNOTE: To test the actual NPU kernel, run on a machine with NPU access:\n");
    printf("  source /home/m30064046/20260422/cann/set_env.sh\n");
    printf("  ./dual_level_quant_batch_matmul_direct\n");
    printf("The built-in golden in main.asc uses the same simplified formula (no scale).\n");
    printf("With identity scales, both golden methods produce identical fp32 results.\n");
    printf("The NPU kernel's actual precision depends on hardware fp4 dequant + cube unit behavior.\n");

    return (cr.mismatchCount == 0) ? 0 : 1;
}
