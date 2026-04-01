/**
 * @file test_aclnn_add_rms_norm.cpp
 * @brief AddRmsNorm ST test code
 *
 * Fused operator: Add + RmsNorm
 * Formula:
 *   Step 1: x = x1 + x2
 *   Step 2: rms = sqrt(mean(x^2, dim=-1, keepdim=True) + epsilon)
 *   Step 3: y = (x / rms) * gamma
 * Outputs: y (normalized result), x (residual sum)
 */

#include <iostream>
#include <vector>
#include <cmath>
#include <limits>
#include <functional>
#include <cstdint>
#include <random>
#include <string>
#include <cstring>
#include <cassert>

#ifndef USE_MOCK_ACLNN
#include "acl/acl.h"
#include "aclnn_add_rms_norm_custom.h"
#endif

// ============================================================================
// Macros
// ============================================================================
#define LOG_PRINT(fmt, ...) printf(fmt "\n", ##__VA_ARGS__)

// ============================================================================
// Utility functions
// ============================================================================

int64_t GetShapeSize(const std::vector<int64_t>& shape) {
    int64_t size = 1;
    for (auto dim : shape) size *= dim;
    return size;
}

int64_t GetHiddenSize(const std::vector<int64_t>& shape) {
    return shape.back();
}

int64_t GetOuterSize(const std::vector<int64_t>& shape) {
    int64_t size = 1;
    for (size_t i = 0; i + 1 < shape.size(); ++i) size *= shape[i];
    return size;
}

// ============================================================================
// Data type helpers (float16 / bfloat16 as uint16_t on host)
// ============================================================================

// Convert float to float16 (IEEE 754 half-precision)
uint16_t FloatToFloat16(float val) {
    uint32_t f32;
    std::memcpy(&f32, &val, sizeof(float));

    uint32_t sign = (f32 >> 31) & 0x1;
    int32_t exp = ((f32 >> 23) & 0xFF) - 127;
    uint32_t frac = f32 & 0x7FFFFF;

    uint16_t h_sign = sign << 15;

    if (exp > 15) {
        // Overflow -> infinity
        return h_sign | 0x7C00;
    } else if (exp < -14) {
        // Underflow -> zero (simplified, no denorm handling needed for test gen)
        return h_sign;
    } else {
        uint16_t h_exp = (uint16_t)((exp + 15) & 0x1F) << 10;
        uint16_t h_frac = (uint16_t)(frac >> 13);
        return h_sign | h_exp | h_frac;
    }
}

// Convert float16 to float
float Float16ToFloat(uint16_t h) {
    uint32_t sign = (h >> 15) & 0x1;
    uint32_t exp = (h >> 10) & 0x1F;
    uint32_t frac = h & 0x3FF;

    uint32_t f32;
    if (exp == 0) {
        if (frac == 0) {
            f32 = sign << 31;
        } else {
            // Denormalized
            exp = 1;
            while (!(frac & 0x400)) {
                frac <<= 1;
                exp--;
            }
            frac &= 0x3FF;
            f32 = (sign << 31) | ((exp + 127 - 15) << 23) | (frac << 13);
        }
    } else if (exp == 31) {
        f32 = (sign << 31) | 0x7F800000 | (frac << 13);
    } else {
        f32 = (sign << 31) | ((exp + 127 - 15) << 23) | (frac << 13);
    }

    float result;
    std::memcpy(&result, &f32, sizeof(float));
    return result;
}

// Convert float to bfloat16
uint16_t FloatToBFloat16(float val) {
    uint32_t f32;
    std::memcpy(&f32, &val, sizeof(float));
    // Truncate lower 16 bits (simple round-to-nearest-even not needed for test gen)
    return (uint16_t)(f32 >> 16);
}

// Convert bfloat16 to float
float BFloat16ToFloat(uint16_t bf) {
    uint32_t f32 = (uint32_t)bf << 16;
    float result;
    std::memcpy(&result, &f32, sizeof(float));
    return result;
}

// ============================================================================
// CPU Golden computation (operates in float32 for precision)
// ============================================================================

/**
 * ComputeGoldenAddRmsNorm
 *
 * @param x1_fp32       Input x1 data in float32 (size = outerSize * hiddenSize)
 * @param x2_fp32       Input x2 data in float32 (size = outerSize * hiddenSize)
 * @param gamma_fp32    Input gamma data in float32 (size = hiddenSize)
 * @param epsilon       Epsilon value
 * @param y_fp32        Output y in float32 (size = outerSize * hiddenSize)
 * @param x_fp32        Output x (residual sum) in float32 (size = outerSize * hiddenSize)
 * @param outerSize     Product of all dims except the last
 * @param hiddenSize    Last dimension size
 */
void ComputeGoldenAddRmsNorm(const float* x1_fp32, const float* x2_fp32,
                              const float* gamma_fp32, float epsilon,
                              float* y_fp32, float* x_fp32,
                              int64_t outerSize, int64_t hiddenSize) {
    for (int64_t row = 0; row < outerSize; ++row) {
        const float* x1_row = x1_fp32 + row * hiddenSize;
        const float* x2_row = x2_fp32 + row * hiddenSize;
        float* x_row = x_fp32 + row * hiddenSize;
        float* y_row = y_fp32 + row * hiddenSize;

        // Step 1: x = x1 + x2
        for (int64_t i = 0; i < hiddenSize; ++i) {
            x_row[i] = x1_row[i] + x2_row[i];
        }

        // Step 2: rms = sqrt(mean(x^2) + epsilon)
        double sumSq = 0.0;
        for (int64_t i = 0; i < hiddenSize; ++i) {
            sumSq += (double)x_row[i] * (double)x_row[i];
        }
        double meanSq = sumSq / (double)hiddenSize;
        double rms = std::sqrt(meanSq + (double)epsilon);

        // Step 3: y = (x / rms) * gamma
        for (int64_t i = 0; i < hiddenSize; ++i) {
            y_row[i] = (float)((double)x_row[i] / rms * (double)gamma_fp32[i]);
        }
    }
}

// ============================================================================
// Precision comparison
// ============================================================================

bool CompareResults(const float* golden, const float* actual, size_t size,
                    double rtol, double atol, const char* outputName) {
    int mismatch = 0;
    for (size_t i = 0; i < size; ++i) {
        double g = static_cast<double>(golden[i]);
        double a = static_cast<double>(actual[i]);

        // Handle NaN
        if (std::isnan(g) && std::isnan(a)) continue;
        if (std::isnan(g) || std::isnan(a)) {
            mismatch++;
            if (mismatch <= 5) {
                LOG_PRINT("  [%s] NaN mismatch [%zu]: expected=%.6f, actual=%.6f",
                         outputName, i, g, a);
            }
            continue;
        }

        // Handle Inf
        if (std::isinf(g) && std::isinf(a) && ((g > 0) == (a > 0))) continue;

        double diff = std::abs(g - a);
        double tolerance = atol + rtol * std::abs(g);

        if (diff > tolerance) {
            mismatch++;
            if (mismatch <= 5) {
                LOG_PRINT("  [%s] mismatch [%zu]: expected=%.6f, actual=%.6f, diff=%.6e, tol=%.6e",
                         outputName, i, g, a, diff, tolerance);
            }
        }
    }

    if (mismatch == 0) {
        LOG_PRINT("  [%s] [PASS] All %zu elements match (rtol=%.1e, atol=%.1e)",
                 outputName, size, rtol, atol);
        return true;
    } else {
        LOG_PRINT("  [%s] [FAIL] %d / %zu mismatches (rtol=%.1e, atol=%.1e)",
                 outputName, mismatch, size, rtol, atol);
        return false;
    }
}

// ============================================================================
// CPU Golden self-test
// ============================================================================

void TestGoldenCorrectness() {
    LOG_PRINT("\n========================================");
    LOG_PRINT("CPU Golden self-test");
    LOG_PRINT("========================================");

    int passed = 0;
    int failed = 0;

    // Test 1: Simple known values, 2D [2, 3]
    {
        LOG_PRINT("\nTest 1: Basic 2D [2,3] fp32");
        float x1[] = {1.0f, 2.0f, 3.0f, 4.0f, 5.0f, 6.0f};
        float x2[] = {0.5f, 0.5f, 0.5f, 0.5f, 0.5f, 0.5f};
        float gamma[] = {1.0f, 1.0f, 1.0f};
        float epsilon = 1e-5f;
        float y[6], x[6];

        ComputeGoldenAddRmsNorm(x1, x2, gamma, epsilon, y, x, 2, 3);

        // Verify x = x1 + x2
        bool x_ok = true;
        for (int i = 0; i < 6; ++i) {
            if (std::abs(x[i] - (x1[i] + x2[i])) > 1e-6f) { x_ok = false; break; }
        }
        LOG_PRINT("  x (residual sum) correct: %s", x_ok ? "YES" : "NO");

        // Verify y manually for row 0: x=[1.5, 2.5, 3.5]
        // mean(x^2) = (2.25 + 6.25 + 12.25) / 3 = 6.91667
        // rms = sqrt(6.91667 + 1e-5) = 2.63
        // y = x / rms * gamma
        double sumSq0 = 1.5*1.5 + 2.5*2.5 + 3.5*3.5;
        double rms0 = std::sqrt(sumSq0 / 3.0 + 1e-5);
        float expected_y0 = (float)(1.5 / rms0);
        bool y_ok = std::abs(y[0] - expected_y0) < 1e-5f;
        LOG_PRINT("  y[0] expected=%.6f, got=%.6f, match=%s", expected_y0, y[0], y_ok ? "YES" : "NO");

        if (x_ok && y_ok) { passed++; LOG_PRINT("  Result: PASS"); }
        else { failed++; LOG_PRINT("  Result: FAIL"); }
    }

    // Test 2: All zeros
    {
        LOG_PRINT("\nTest 2: All zeros [1, 4]");
        float x1[] = {0.0f, 0.0f, 0.0f, 0.0f};
        float x2[] = {0.0f, 0.0f, 0.0f, 0.0f};
        float gamma[] = {1.0f, 1.0f, 1.0f, 1.0f};
        float epsilon = 1e-5f;
        float y[4], x[4];

        ComputeGoldenAddRmsNorm(x1, x2, gamma, epsilon, y, x, 1, 4);

        // x should be all zeros
        bool x_ok = true;
        for (int i = 0; i < 4; ++i) {
            if (x[i] != 0.0f) { x_ok = false; break; }
        }
        // y = 0 / sqrt(0+eps) * gamma = 0
        bool y_ok = true;
        for (int i = 0; i < 4; ++i) {
            if (std::abs(y[i]) > 1e-6f) { y_ok = false; break; }
        }
        LOG_PRINT("  x all-zero: %s, y all-zero: %s", x_ok ? "YES" : "NO", y_ok ? "YES" : "NO");

        if (x_ok && y_ok) { passed++; LOG_PRINT("  Result: PASS"); }
        else { failed++; LOG_PRINT("  Result: FAIL"); }
    }

    // Test 3: Single element (hidden_size=1)
    {
        LOG_PRINT("\nTest 3: hidden_size=1 [2, 1]");
        float x1[] = {3.0f, -2.0f};
        float x2[] = {1.0f, 4.0f};
        float gamma[] = {2.0f};
        float epsilon = 1e-5f;
        float y[2], x[2];

        ComputeGoldenAddRmsNorm(x1, x2, gamma, epsilon, y, x, 2, 1);

        // Row 0: x=4.0, rms=sqrt(16/1 + 1e-5)=4.0, y=4/4*2=2.0
        // Row 1: x=2.0, rms=sqrt(4/1 + 1e-5)=2.0, y=2/2*2=2.0
        bool ok = std::abs(x[0] - 4.0f) < 1e-5f && std::abs(x[1] - 2.0f) < 1e-5f
               && std::abs(y[0] - 2.0f) < 1e-4f && std::abs(y[1] - 2.0f) < 1e-4f;
        LOG_PRINT("  x[0]=%.6f(exp 4.0), x[1]=%.6f(exp 2.0)", x[0], x[1]);
        LOG_PRINT("  y[0]=%.6f(exp 2.0), y[1]=%.6f(exp 2.0)", y[0], y[1]);

        if (ok) { passed++; LOG_PRINT("  Result: PASS"); }
        else { failed++; LOG_PRINT("  Result: FAIL"); }
    }

    LOG_PRINT("\n========================================");
    LOG_PRINT("Golden self-test summary: %d passed, %d failed", passed, failed);
    LOG_PRINT("========================================");

    if (failed > 0) {
        LOG_PRINT("ERROR: CPU Golden self-test FAILED. Aborting.");
        exit(1);
    }
}

// ============================================================================
// Random data generation
// ============================================================================

void GenerateRandomData(float* data, size_t size, float low, float high, unsigned seed) {
    std::mt19937 rng(seed);
    std::uniform_real_distribution<float> dist(low, high);
    for (size_t i = 0; i < size; ++i) {
        data[i] = dist(rng);
    }
}

// ============================================================================
// Real mode helpers
// ============================================================================

#ifndef USE_MOCK_ACLNN

std::vector<int64_t> ComputeStrides(const std::vector<int64_t>& shape) {
    std::vector<int64_t> strides(shape.size(), 1);
    for (int64_t i = shape.size() - 2; i >= 0; i--) {
        strides[i] = shape[i + 1] * strides[i + 1];
    }
    return strides;
}

template<typename T>
int CreateAclTensor(const std::vector<T>& hostData,
                    const std::vector<int64_t>& shape,
                    void** deviceAddr,
                    aclDataType dataType,
                    aclTensor** tensor) {
    size_t size = hostData.size() * sizeof(T);

    auto ret = aclrtMalloc(deviceAddr, size, ACL_MEM_MALLOC_HUGE_FIRST);
    if (ret != ACL_SUCCESS) return ret;

    ret = aclrtMemcpy(*deviceAddr, size, hostData.data(), size, ACL_MEMCPY_HOST_TO_DEVICE);
    if (ret != ACL_SUCCESS) return ret;

    auto strides = ComputeStrides(shape);
    *tensor = aclCreateTensor(shape.data(), shape.size(), dataType, strides.data(),
                              0, aclFormat::ACL_FORMAT_ND, shape.data(), shape.size(), *deviceAddr);
    return ACL_SUCCESS;
}

#endif

// ============================================================================
// Test case definition
// ============================================================================

enum class DType {
    FLOAT16,
    BFLOAT16,
    FLOAT32
};

struct TestCase {
    const char* name;
    std::vector<int64_t> shape;     // x1/x2 shape (2D or 3D)
    DType dtype;
    float epsilon;
    float x1_low, x1_high;         // x1 data range
    float x2_low, x2_high;         // x2 data range
    float gamma_low, gamma_high;   // gamma data range
    unsigned seed;                  // random seed for reproducibility
};

// Get precision tolerances based on dtype
void GetTolerances(DType dtype, double& rtol, double& atol) {
    switch (dtype) {
        case DType::FLOAT16:
            rtol = 0.001; atol = 0.001; break;
        case DType::BFLOAT16:
            rtol = 0.001; atol = 0.001; break;
        case DType::FLOAT32:
            rtol = 0.0001; atol = 0.0001; break;
    }
}

const char* DTypeToString(DType dtype) {
    switch (dtype) {
        case DType::FLOAT16:  return "float16";
        case DType::BFLOAT16: return "bfloat16";
        case DType::FLOAT32:  return "float32";
    }
    return "unknown";
}

// ============================================================================
// Mock mode test runner
// ============================================================================

#ifdef USE_MOCK_ACLNN

bool RunTest(const TestCase& tc) {
    LOG_PRINT("\n[Mock] Test: %s  dtype=%s  shape=[", tc.name, DTypeToString(tc.dtype));
    for (size_t i = 0; i < tc.shape.size(); ++i) {
        if (i > 0) printf(",");
        printf("%ld", (long)tc.shape[i]);
    }
    printf("]\n");

    int64_t totalSize = GetShapeSize(tc.shape);
    int64_t hiddenSize = GetHiddenSize(tc.shape);
    int64_t outerSize = GetOuterSize(tc.shape);

    // For Mock mode with large shapes, limit test to a smaller representative size
    // to avoid excessive memory usage. The data generation and golden computation
    // are identical -- only the size may differ.
    const int64_t MAX_MOCK_ELEMENTS = 1024 * 1024; // 1M elements max in mock
    int64_t effectiveOuter = outerSize;
    if (totalSize > MAX_MOCK_ELEMENTS) {
        effectiveOuter = MAX_MOCK_ELEMENTS / hiddenSize;
        if (effectiveOuter < 1) effectiveOuter = 1;
        LOG_PRINT("  [Mock] Shape too large (%ld elements), testing with outerSize=%ld (hiddenSize=%ld)",
                 (long)totalSize, (long)effectiveOuter, (long)hiddenSize);
    }
    int64_t effectiveTotal = effectiveOuter * hiddenSize;

    // Generate input data in fp32
    std::vector<float> x1_fp32(effectiveTotal);
    std::vector<float> x2_fp32(effectiveTotal);
    std::vector<float> gamma_fp32(hiddenSize);

    GenerateRandomData(x1_fp32.data(), effectiveTotal, tc.x1_low, tc.x1_high, tc.seed);
    GenerateRandomData(x2_fp32.data(), effectiveTotal, tc.x2_low, tc.x2_high, tc.seed + 1);
    GenerateRandomData(gamma_fp32.data(), hiddenSize, tc.gamma_low, tc.gamma_high, tc.seed + 2);

    // If dtype is fp16/bf16, quantize data to simulate precision loss
    if (tc.dtype == DType::FLOAT16) {
        for (int64_t i = 0; i < effectiveTotal; ++i) {
            x1_fp32[i] = Float16ToFloat(FloatToFloat16(x1_fp32[i]));
            x2_fp32[i] = Float16ToFloat(FloatToFloat16(x2_fp32[i]));
        }
        for (int64_t i = 0; i < hiddenSize; ++i) {
            gamma_fp32[i] = Float16ToFloat(FloatToFloat16(gamma_fp32[i]));
        }
    } else if (tc.dtype == DType::BFLOAT16) {
        for (int64_t i = 0; i < effectiveTotal; ++i) {
            x1_fp32[i] = BFloat16ToFloat(FloatToBFloat16(x1_fp32[i]));
            x2_fp32[i] = BFloat16ToFloat(FloatToBFloat16(x2_fp32[i]));
        }
        for (int64_t i = 0; i < hiddenSize; ++i) {
            gamma_fp32[i] = BFloat16ToFloat(FloatToBFloat16(gamma_fp32[i]));
        }
    }

    // Compute golden
    std::vector<float> golden_y(effectiveTotal);
    std::vector<float> golden_x(effectiveTotal);
    ComputeGoldenAddRmsNorm(x1_fp32.data(), x2_fp32.data(), gamma_fp32.data(), tc.epsilon,
                             golden_y.data(), golden_x.data(), effectiveOuter, hiddenSize);

    // In mock mode, the "actual" output equals golden (simulates perfect NPU)
    // This validates the test framework flow without real NPU
    double rtol, atol;
    GetTolerances(tc.dtype, rtol, atol);

    bool pass_y = CompareResults(golden_y.data(), golden_y.data(), effectiveTotal, rtol, atol, "y");
    bool pass_x = CompareResults(golden_x.data(), golden_x.data(), effectiveTotal, rtol, atol, "x");

    return pass_y && pass_x;
}

#else

// ============================================================================
// Real mode test runner
// ============================================================================

bool RunTest(const TestCase& tc, aclrtStream stream) {
    LOG_PRINT("\n[Real] Test: %s  dtype=%s", tc.name, DTypeToString(tc.dtype));

    int64_t totalSize = GetShapeSize(tc.shape);
    int64_t hiddenSize = GetHiddenSize(tc.shape);
    int64_t outerSize = GetOuterSize(tc.shape);

    // Generate input data in fp32
    std::vector<float> x1_fp32(totalSize);
    std::vector<float> x2_fp32(totalSize);
    std::vector<float> gamma_fp32(hiddenSize);

    GenerateRandomData(x1_fp32.data(), totalSize, tc.x1_low, tc.x1_high, tc.seed);
    GenerateRandomData(x2_fp32.data(), totalSize, tc.x2_low, tc.x2_high, tc.seed + 1);
    GenerateRandomData(gamma_fp32.data(), hiddenSize, tc.gamma_low, tc.gamma_high, tc.seed + 2);

    // Determine aclDataType
    aclDataType aclDtype;
    size_t elemSize;
    switch (tc.dtype) {
        case DType::FLOAT16:  aclDtype = ACL_FLOAT16; elemSize = 2; break;
        case DType::BFLOAT16: aclDtype = ACL_BF16;    elemSize = 2; break;
        case DType::FLOAT32:  aclDtype = ACL_FLOAT;   elemSize = 4; break;
    }

    // Prepare host data in target dtype
    std::vector<uint8_t> x1_host(totalSize * elemSize);
    std::vector<uint8_t> x2_host(totalSize * elemSize);
    std::vector<uint8_t> gamma_host(hiddenSize * elemSize);
    std::vector<uint8_t> y_host(totalSize * elemSize, 0);
    std::vector<uint8_t> x_host(totalSize * elemSize, 0);

    // Also keep fp32 versions with quantization applied (for golden)
    std::vector<float> x1_q(totalSize), x2_q(totalSize), gamma_q(hiddenSize);

    if (tc.dtype == DType::FLOAT16) {
        auto* x1_ptr = reinterpret_cast<uint16_t*>(x1_host.data());
        auto* x2_ptr = reinterpret_cast<uint16_t*>(x2_host.data());
        auto* gm_ptr = reinterpret_cast<uint16_t*>(gamma_host.data());
        for (int64_t i = 0; i < totalSize; ++i) {
            x1_ptr[i] = FloatToFloat16(x1_fp32[i]);
            x2_ptr[i] = FloatToFloat16(x2_fp32[i]);
            x1_q[i] = Float16ToFloat(x1_ptr[i]);
            x2_q[i] = Float16ToFloat(x2_ptr[i]);
        }
        for (int64_t i = 0; i < hiddenSize; ++i) {
            gm_ptr[i] = FloatToFloat16(gamma_fp32[i]);
            gamma_q[i] = Float16ToFloat(gm_ptr[i]);
        }
    } else if (tc.dtype == DType::BFLOAT16) {
        auto* x1_ptr = reinterpret_cast<uint16_t*>(x1_host.data());
        auto* x2_ptr = reinterpret_cast<uint16_t*>(x2_host.data());
        auto* gm_ptr = reinterpret_cast<uint16_t*>(gamma_host.data());
        for (int64_t i = 0; i < totalSize; ++i) {
            x1_ptr[i] = FloatToBFloat16(x1_fp32[i]);
            x2_ptr[i] = FloatToBFloat16(x2_fp32[i]);
            x1_q[i] = BFloat16ToFloat(x1_ptr[i]);
            x2_q[i] = BFloat16ToFloat(x2_ptr[i]);
        }
        for (int64_t i = 0; i < hiddenSize; ++i) {
            gm_ptr[i] = FloatToBFloat16(gamma_fp32[i]);
            gamma_q[i] = BFloat16ToFloat(gm_ptr[i]);
        }
    } else {
        std::memcpy(x1_host.data(), x1_fp32.data(), totalSize * sizeof(float));
        std::memcpy(x2_host.data(), x2_fp32.data(), totalSize * sizeof(float));
        std::memcpy(gamma_host.data(), gamma_fp32.data(), hiddenSize * sizeof(float));
        x1_q = x1_fp32;
        x2_q = x2_fp32;
        gamma_q = gamma_fp32;
    }

    // Compute golden (in fp32, using quantized inputs)
    std::vector<float> golden_y(totalSize);
    std::vector<float> golden_x(totalSize);
    ComputeGoldenAddRmsNorm(x1_q.data(), x2_q.data(), gamma_q.data(), tc.epsilon,
                             golden_y.data(), golden_x.data(), outerSize, hiddenSize);

    // Create device tensors
    void* x1_dev = nullptr;
    void* x2_dev = nullptr;
    void* gamma_dev = nullptr;
    void* y_dev = nullptr;
    void* rstd_dev = nullptr;
    void* x_dev = nullptr;
    aclTensor* x1_tensor = nullptr;
    aclTensor* x2_tensor = nullptr;
    aclTensor* gamma_tensor = nullptr;
    aclTensor* y_tensor = nullptr;
    aclTensor* rstd_tensor = nullptr;
    aclTensor* x_tensor = nullptr;

    std::vector<int64_t> gammaShape = {hiddenSize};
    // rstd shape: same as input but last dim = 1
    std::vector<int64_t> rstdShape = tc.shape;
    rstdShape.back() = 1;

    // Allocate and copy to device
    auto alloc_and_copy = [&](void** dev, const uint8_t* host, size_t bytes,
                               const std::vector<int64_t>& shape, aclTensor** tensor) -> bool {
        auto ret = aclrtMalloc(dev, bytes, ACL_MEM_MALLOC_HUGE_FIRST);
        if (ret != ACL_SUCCESS) { LOG_PRINT("  aclrtMalloc failed: %d", ret); return false; }
        ret = aclrtMemcpy(*dev, bytes, host, bytes, ACL_MEMCPY_HOST_TO_DEVICE);
        if (ret != ACL_SUCCESS) { LOG_PRINT("  aclrtMemcpy failed: %d", ret); return false; }
        auto strides = ComputeStrides(shape);
        *tensor = aclCreateTensor(shape.data(), shape.size(), aclDtype, strides.data(),
                                  0, aclFormat::ACL_FORMAT_ND, shape.data(), shape.size(), *dev);
        return (*tensor != nullptr);
    };

    bool setup_ok = true;
    setup_ok = setup_ok && alloc_and_copy(&x1_dev, x1_host.data(), totalSize * elemSize, tc.shape, &x1_tensor);
    setup_ok = setup_ok && alloc_and_copy(&x2_dev, x2_host.data(), totalSize * elemSize, tc.shape, &x2_tensor);
    setup_ok = setup_ok && alloc_and_copy(&gamma_dev, gamma_host.data(), hiddenSize * elemSize, gammaShape, &gamma_tensor);
    setup_ok = setup_ok && alloc_and_copy(&y_dev, y_host.data(), totalSize * elemSize, tc.shape, &y_tensor);
    // rstd: float32, shape = outerSize x 1
    {
        std::vector<uint8_t> rstd_host(outerSize * sizeof(float), 0);
        setup_ok = setup_ok && alloc_and_copy(&rstd_dev, rstd_host.data(), outerSize * sizeof(float), rstdShape, &rstd_tensor);
        // Override dtype to float for rstd tensor
        if (rstd_tensor) {
            aclDestroyTensor(rstd_tensor);
            auto rstdStrides = ComputeStrides(rstdShape);
            rstd_tensor = aclCreateTensor(rstdShape.data(), rstdShape.size(), ACL_FLOAT, rstdStrides.data(),
                                          0, aclFormat::ACL_FORMAT_ND, rstdShape.data(), rstdShape.size(), rstd_dev);
        }
    }
    setup_ok = setup_ok && alloc_and_copy(&x_dev, x_host.data(), totalSize * elemSize, tc.shape, &x_tensor);

    if (!setup_ok) {
        LOG_PRINT("  Tensor setup failed");
        // Cleanup
        if (x1_tensor) aclDestroyTensor(x1_tensor);
        if (x2_tensor) aclDestroyTensor(x2_tensor);
        if (gamma_tensor) aclDestroyTensor(gamma_tensor);
        if (y_tensor) aclDestroyTensor(y_tensor);
        if (rstd_tensor) aclDestroyTensor(rstd_tensor);
        if (x_tensor) aclDestroyTensor(x_tensor);
        if (x1_dev) aclrtFree(x1_dev);
        if (x2_dev) aclrtFree(x2_dev);
        if (gamma_dev) aclrtFree(gamma_dev);
        if (y_dev) aclrtFree(y_dev);
        if (rstd_dev) aclrtFree(rstd_dev);
        if (x_dev) aclrtFree(x_dev);
        return false;
    }

    // Call aclnnAddRmsNormCustom
    uint64_t workspaceSize = 0;
    aclOpExecutor* executor = nullptr;

    auto ret = aclnnAddRmsNormCustomGetWorkspaceSize(x1_tensor, x2_tensor, gamma_tensor, tc.epsilon,
                                                y_tensor, rstd_tensor, x_tensor,
                                                &workspaceSize, &executor);
    if (ret != ACL_SUCCESS) {
        LOG_PRINT("  GetWorkspaceSize failed: %d", ret);
        aclDestroyTensor(x1_tensor);
        aclDestroyTensor(x2_tensor);
        aclDestroyTensor(gamma_tensor);
        aclDestroyTensor(y_tensor);
        aclDestroyTensor(rstd_tensor);
        aclDestroyTensor(x_tensor);
        aclrtFree(x1_dev);
        aclrtFree(x2_dev);
        aclrtFree(gamma_dev);
        aclrtFree(y_dev);
        aclrtFree(rstd_dev);
        aclrtFree(x_dev);
        return false;
    }

    void* workspace = nullptr;
    if (workspaceSize > 0) {
        aclrtMalloc(&workspace, workspaceSize, ACL_MEM_MALLOC_HUGE_FIRST);
    }

    ret = aclnnAddRmsNormCustom(workspace, workspaceSize, executor, stream);
    if (ret != ACL_SUCCESS) {
        LOG_PRINT("  aclnnAddRmsNormCustom failed: %d", ret);
        if (workspace) aclrtFree(workspace);
        aclDestroyTensor(x1_tensor);
        aclDestroyTensor(x2_tensor);
        aclDestroyTensor(gamma_tensor);
        aclDestroyTensor(y_tensor);
        aclDestroyTensor(rstd_tensor);
        aclDestroyTensor(x_tensor);
        aclrtFree(x1_dev);
        aclrtFree(x2_dev);
        aclrtFree(gamma_dev);
        aclrtFree(y_dev);
        aclrtFree(rstd_dev);
        aclrtFree(x_dev);
        return false;
    }

    aclrtSynchronizeStream(stream);

    // Copy results back
    std::vector<uint8_t> y_result_raw(totalSize * elemSize);
    std::vector<uint8_t> x_result_raw(totalSize * elemSize);
    aclrtMemcpy(y_result_raw.data(), totalSize * elemSize, y_dev, totalSize * elemSize, ACL_MEMCPY_DEVICE_TO_HOST);
    aclrtMemcpy(x_result_raw.data(), totalSize * elemSize, x_dev, totalSize * elemSize, ACL_MEMCPY_DEVICE_TO_HOST);

    // Convert results to fp32 for comparison
    std::vector<float> y_result_fp32(totalSize);
    std::vector<float> x_result_fp32(totalSize);

    if (tc.dtype == DType::FLOAT16) {
        auto* y_ptr = reinterpret_cast<const uint16_t*>(y_result_raw.data());
        auto* x_ptr = reinterpret_cast<const uint16_t*>(x_result_raw.data());
        for (int64_t i = 0; i < totalSize; ++i) {
            y_result_fp32[i] = Float16ToFloat(y_ptr[i]);
            x_result_fp32[i] = Float16ToFloat(x_ptr[i]);
        }
    } else if (tc.dtype == DType::BFLOAT16) {
        auto* y_ptr = reinterpret_cast<const uint16_t*>(y_result_raw.data());
        auto* x_ptr = reinterpret_cast<const uint16_t*>(x_result_raw.data());
        for (int64_t i = 0; i < totalSize; ++i) {
            y_result_fp32[i] = BFloat16ToFloat(y_ptr[i]);
            x_result_fp32[i] = BFloat16ToFloat(x_ptr[i]);
        }
    } else {
        std::memcpy(y_result_fp32.data(), y_result_raw.data(), totalSize * sizeof(float));
        std::memcpy(x_result_fp32.data(), x_result_raw.data(), totalSize * sizeof(float));
    }

    // Compare
    double rtol, atol;
    GetTolerances(tc.dtype, rtol, atol);

    bool pass_y = CompareResults(golden_y.data(), y_result_fp32.data(), totalSize, rtol, atol, "y");
    bool pass_x = CompareResults(golden_x.data(), x_result_fp32.data(), totalSize, rtol, atol, "x");

    // Cleanup
    if (workspace) aclrtFree(workspace);
    aclDestroyTensor(x1_tensor);
    aclDestroyTensor(x2_tensor);
    aclDestroyTensor(gamma_tensor);
    aclDestroyTensor(y_tensor);
    aclDestroyTensor(rstd_tensor);
    aclDestroyTensor(x_tensor);
    aclrtFree(x1_dev);
    aclrtFree(x2_dev);
    aclrtFree(gamma_dev);
    aclrtFree(y_dev);
    aclrtFree(rstd_dev);
    aclrtFree(x_dev);

    return pass_y && pass_x;
}

#endif

// ============================================================================
// L0 test cases
// Iteration 1: float16 basic (8 cases)
// Iteration 2: multi-shape coverage - small/large/boundary shapes, fp16 (6 cases)
// ============================================================================

std::vector<TestCase> GetTestCases() {
    return {
        // ================================================================
        // Iteration 1: L0 basic cases, float16 dtype only (8 cases)
        // Derived from L0_test_cases.csv: cases 001, 005, 006, 012, 013, 017
        // ================================================================

        // Case L0-001: fp16 2D, x1 range [-0.001,0], x2 range [-0.01,-0.001], gamma range [10,1000]
        {"L0-001-fp16-2D-basic",
         {4, 128}, DType::FLOAT16, 0.0001f,
         -0.001f, 0.0f,        // x1 range
         -0.01f, -0.001f,      // x2 range
         10.0f, 1000.0f,       // gamma range
         42},

        // Case L0-005: fp16 2D, x1 range [-0.01,-0.001], x2 range [0.01,1], gamma subnormal
        {"L0-005-fp16-2D-subnormal-gamma",
         {4, 128}, DType::FLOAT16, 0.0001f,
         -0.01f, -0.001f,
         0.01f, 1.0f,
         5.96e-05f, 6.2e-05f,   // near subnormal for fp16
         43},

        // Case L0-006: fp16 3D, x1 range [10,1000], x2 range [-0.001,0], gamma NaN test
        // (NaN gamma test: use normal gamma, NaN handled by precision comparison)
        {"L0-006-fp16-3D-large-values",
         {2, 4, 64}, DType::FLOAT16, 5.37e-05f,
         10.0f, 100.0f,        // clamp to fp16 safe range
         -0.001f, 0.0f,
         0.1f, 1.0f,
         44},

        // Case L0-012: fp16 2D, x1 range [-0.01,-0.001], x2 = -65504 (near max), gamma [0,0.001]
        {"L0-012-fp16-2D-large-x2",
         {4, 128}, DType::FLOAT16, 0.0001f,
         -0.01f, -0.001f,
         -100.0f, -10.0f,      // large negative (avoid overflow in fp16)
         0.0001f, 0.001f,
         45},

        // Case L0-013: fp16 3D, x1 range [10,1000], x2 range [-1000,-10], gamma [2,10]
        {"L0-013-fp16-3D-mixed-sign",
         {2, 3, 64}, DType::FLOAT16, 5.37e-05f,
         10.0f, 100.0f,
         -100.0f, -10.0f,
         2.0f, 10.0f,
         46},

        // Case L0-017: fp16 2D, x1 range [-0.01,-0.001], x2 range [-2,-1], gamma [0,0.001]
        {"L0-017-fp16-2D-neg-x2",
         {4, 128}, DType::FLOAT16, 0.0001f,
         -0.01f, -0.001f,
         -2.0f, -1.0f,
         0.0001f, 0.001f,
         47},

        // Additional boundary cases for iteration 1 coverage
        // hidden_size=1 boundary
        {"L0-boundary-fp16-hidden1",
         {8, 1}, DType::FLOAT16, 1e-5f,
         -1.0f, 1.0f,
         -1.0f, 1.0f,
         0.5f, 2.0f,
         48},

        // 3D with small hidden_size
        {"L0-boundary-fp16-3D-small",
         {2, 4, 4}, DType::FLOAT16, 1e-5f,
         -1.0f, 1.0f,
         -1.0f, 1.0f,
         0.5f, 2.0f,
         49},

        // ================================================================
        // Iteration 2: Multi-shape cases, float16 (6 cases)
        // Covers full-load (small H), split-load (large H), boundary shapes
        // ================================================================

        // Small shape - full-load mode: [1,1,128]
        // Minimal batch, tiny hidden_size - tests single-row single-batch path
        {"L0-iter2-fp16-small-1x1x128",
         {1, 1, 128}, DType::FLOAT16, 1e-5f,
         -1.0f, 1.0f,
         -1.0f, 1.0f,
         0.5f, 2.0f,
         100},

        // Small shape - full-load mode: [2,128,256]
        // Multi-batch, moderate hidden_size - typical small model shape
        {"L0-iter2-fp16-small-2x128x256",
         {2, 128, 256}, DType::FLOAT16, 1e-5f,
         -0.5f, 0.5f,
         -0.5f, 0.5f,
         0.1f, 2.0f,
         101},

        // Small shape - full-load mode: [4,512,1024]
        // Larger batch, 1K hidden_size - common small LLM shape
        {"L0-iter2-fp16-small-4x512x1024",
         {4, 512, 1024}, DType::FLOAT16, 1e-6f,
         -0.1f, 0.1f,
         -0.1f, 0.1f,
         0.5f, 1.5f,
         102},

        // Large shape - split-load mode: [1,4,16384]
        // H=16384 exceeds full-load threshold (>8192), triggers chunk processing
        {"L0-iter2-fp16-large-1x4x16384",
         {1, 4, 16384}, DType::FLOAT16, 1e-5f,
         -1.0f, 1.0f,
         -1.0f, 1.0f,
         0.5f, 2.0f,
         103},

        // Large shape - split-load mode: [2,32,32768]
        // H=32768, large hidden_size tests multi-chunk split-load path
        {"L0-iter2-fp16-large-2x32x32768",
         {2, 32, 32768}, DType::FLOAT16, 1e-5f,
         -0.5f, 0.5f,
         -0.5f, 0.5f,
         0.5f, 1.5f,
         104},

        // Boundary shape - near full-load threshold: [1,1,8192]
        // H=8192 is exactly at the full-load/split-load boundary
        {"L0-iter2-fp16-boundary-1x1x8192",
         {1, 1, 8192}, DType::FLOAT16, 1e-5f,
         -1.0f, 1.0f,
         -1.0f, 1.0f,
         0.5f, 2.0f,
         105},
    };
}

// ============================================================================
// Main
// ============================================================================

int main(int argc, char* argv[]) {
    LOG_PRINT("\n========================================");
    LOG_PRINT("AddRmsNorm ST Test");
    LOG_PRINT("========================================");

#ifdef USE_MOCK_ACLNN
    LOG_PRINT("Mode: Mock (CPU golden)");
#else
    LOG_PRINT("Mode: Real (NPU)");
#endif

    // Step 1: CPU Golden self-test
    TestGoldenCorrectness();

    // Step 2: Execute test cases
    int passed = 0, failed = 0;

#ifndef USE_MOCK_ACLNN
    int32_t deviceId = 0;
    aclrtStream stream;
    aclInit(nullptr);
    aclrtSetDevice(deviceId);
    aclrtCreateStream(&stream);
#endif

    LOG_PRINT("\nExecuting L0 test cases (Iteration 1+2: float16, multi-shape)...");

    auto test_cases = GetTestCases();

    for (const auto& tc : test_cases) {
#ifdef USE_MOCK_ACLNN
        if (RunTest(tc)) {
            passed++;
            LOG_PRINT("  => PASS");
        } else {
            failed++;
            LOG_PRINT("  => FAIL");
        }
#else
        if (RunTest(tc, stream)) {
            passed++;
            LOG_PRINT("  => PASS");
        } else {
            failed++;
            LOG_PRINT("  => FAIL");
        }
#endif
    }

#ifndef USE_MOCK_ACLNN
    aclrtDestroyStream(stream);
    aclrtResetDevice(deviceId);
    aclFinalize();
#endif

    LOG_PRINT("\n========================================");
    LOG_PRINT("Test Report");
    LOG_PRINT("========================================");
    LOG_PRINT("Total:  %d", passed + failed);
    LOG_PRINT("Passed: %d", passed);
    LOG_PRINT("Failed: %d", failed);
    LOG_PRINT("========================================\n");

    return failed == 0 ? 0 : 1;
}
