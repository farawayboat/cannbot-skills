/**
 * @file test_aclnn_sample_permute.cpp
 * @brief SamplePermute ST test code
 *
 * Fused operator: Transpose + Clamp + Linear + Scale + Round + Cast
 * Formula:
 *   Step 1: x_t = x^T                    (transpose [m,n] -> [n,m])
 *   Step 2: x_t = clamp(x_t, -1, 1)
 *   Step 3: x_t = x_t * 0.5 + 0.5
 *   Step 4: x_t = x_t * 255
 *   Step 5: x_t = round(x_t)
 *   Step 6: y = uint8(x_t)
 * Input:  x [m, n] (float32)
 * Output: y [n, m] (uint8)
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
#include <algorithm>

#ifndef USE_MOCK_ACLNN
#include "acl/acl.h"
#include "aclnn_sample_permute_custom.h"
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

// ============================================================================
// CPU Golden computation (operates in float32)
// ============================================================================

/**
 * ComputeGoldenSamplePermute
 *
 * @param x_fp32   Input data in float32, row-major [m, n]
 * @param y_u8     Output data in uint8, row-major [n, m]
 * @param m        Number of rows in x
 * @param n        Number of columns in x
 */
void ComputeGoldenSamplePermute(const float* x_fp32, uint8_t* y_u8,
                                 int64_t m, int64_t n) {
    for (int64_t j = 0; j < n; ++j) {
        for (int64_t i = 0; i < m; ++i) {
            float v = x_fp32[i * n + j];
            // Clamp to [-1, 1]
            v = std::max(v, -1.0f);
            v = std::min(v, 1.0f);
            // Linear scale to [0, 1]
            v = v * 0.5f + 0.5f;
            // Scale to [0, 255]
            v = v * 255.0f;
            // Round
            v = std::round(v);
            // Cast to uint8 (output is row-major [n, m])
            y_u8[j * m + i] = static_cast<uint8_t>(v);
        }
    }
}

// ============================================================================
// Precision comparison (uint8: absolute error <= 1)
// ============================================================================

bool CompareResultsUint8(const uint8_t* golden, const uint8_t* actual,
                         size_t size, const char* outputName) {
    int mismatch = 0;
    int max_diff = 0;
    for (size_t i = 0; i < size; ++i) {
        int diff = std::abs(static_cast<int>(actual[i]) - static_cast<int>(golden[i]));
        if (diff > max_diff) max_diff = diff;
        if (diff > 1) {
            mismatch++;
            if (mismatch <= 5) {
                LOG_PRINT("  [%s] mismatch [%zu]: expected=%u, actual=%u, diff=%d",
                         outputName, i, (unsigned)golden[i], (unsigned)actual[i], diff);
            }
        }
    }

    if (mismatch == 0) {
        LOG_PRINT("  [%s] [PASS] All %zu elements match (max_diff=%d, threshold<=1)",
                 outputName, size, max_diff);
        return true;
    } else {
        LOG_PRINT("  [%s] [FAIL] %d / %zu mismatches (max_diff=%d, threshold<=1)",
                 outputName, mismatch, size, max_diff);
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

    // Test 1: Known values, [2, 3]
    {
        LOG_PRINT("\nTest 1: Basic [2, 3] fp32");
        // x = [[0.0, 1.0, -1.0],
        //      [0.5, -0.5, 0.25]]
        float x[] = {0.0f, 1.0f, -1.0f, 0.5f, -0.5f, 0.25f};
        uint8_t y[6]; // output shape [3, 2]

        ComputeGoldenSamplePermute(x, y, 2, 3);

        // Expected (transpose then clamp+scale):
        // x_t[0][0] = x[0][0] = 0.0  -> clamp=0.0, *0.5+0.5=0.5, *255=127.5, round=128 -> 128
        // x_t[0][1] = x[1][0] = 0.5  -> clamp=0.5, *0.5+0.5=0.75, *255=191.25, round=191 -> 191
        // x_t[1][0] = x[0][1] = 1.0  -> clamp=1.0, *0.5+0.5=1.0, *255=255.0, round=255 -> 255
        // x_t[1][1] = x[1][1] = -0.5 -> clamp=-0.5, *0.5+0.5=0.25, *255=63.75, round=64 -> 64
        // x_t[2][0] = x[0][2] = -1.0 -> clamp=-1.0, *0.5+0.5=0.0, *255=0.0, round=0 -> 0
        // x_t[2][1] = x[1][2] = 0.25 -> clamp=0.25, *0.5+0.5=0.625, *255=159.375, round=159 -> 159
        uint8_t expected[] = {128, 191, 255, 64, 0, 159};

        bool ok = true;
        for (int i = 0; i < 6; ++i) {
            if (y[i] != expected[i]) {
                LOG_PRINT("  Mismatch at [%d]: expected=%u, got=%u", i, (unsigned)expected[i], (unsigned)y[i]);
                ok = false;
            }
        }

        if (ok) { passed++; LOG_PRINT("  Result: PASS"); }
        else { failed++; LOG_PRINT("  Result: FAIL"); }
    }

    // Test 2: All zeros -> output should all be 128
    {
        LOG_PRINT("\nTest 2: All zeros [2, 2]");
        float x[] = {0.0f, 0.0f, 0.0f, 0.0f};
        uint8_t y[4];

        ComputeGoldenSamplePermute(x, y, 2, 2);

        // 0.0 -> clamp=0, *0.5+0.5=0.5, *255=127.5, round=128
        bool ok = true;
        for (int i = 0; i < 4; ++i) {
            if (y[i] != 128) {
                LOG_PRINT("  y[%d]=%u, expected 128", i, (unsigned)y[i]);
                ok = false;
            }
        }

        if (ok) { passed++; LOG_PRINT("  Result: PASS"); }
        else { failed++; LOG_PRINT("  Result: FAIL"); }
    }

    // Test 3: All 1.0 -> output should all be 255
    {
        LOG_PRINT("\nTest 3: All 1.0 [1, 2]");
        float x[] = {1.0f, 1.0f};
        uint8_t y[2]; // output [2, 1]

        ComputeGoldenSamplePermute(x, y, 1, 2);

        bool ok = (y[0] == 255 && y[1] == 255);
        LOG_PRINT("  y[0]=%u, y[1]=%u (expected 255)", (unsigned)y[0], (unsigned)y[1]);

        if (ok) { passed++; LOG_PRINT("  Result: PASS"); }
        else { failed++; LOG_PRINT("  Result: FAIL"); }
    }

    // Test 4: All -1.0 -> output should all be 0
    {
        LOG_PRINT("\nTest 4: All -1.0 [1, 2]");
        float x[] = {-1.0f, -1.0f};
        uint8_t y[2];

        ComputeGoldenSamplePermute(x, y, 1, 2);

        bool ok = (y[0] == 0 && y[1] == 0);
        LOG_PRINT("  y[0]=%u, y[1]=%u (expected 0)", (unsigned)y[0], (unsigned)y[1]);

        if (ok) { passed++; LOG_PRINT("  Result: PASS"); }
        else { failed++; LOG_PRINT("  Result: FAIL"); }
    }

    // Test 5: Values outside [-1, 1] should be clamped
    {
        LOG_PRINT("\nTest 5: Clamp [1, 3] values [-5, 0, 5]");
        float x[] = {-5.0f, 0.0f, 5.0f};
        uint8_t y[3]; // output [3, 1]

        ComputeGoldenSamplePermute(x, y, 1, 3);

        // -5 -> clamp=-1, *0.5+0.5=0, *255=0, round=0 -> 0
        // 0  -> 128
        // 5  -> clamp=1, *0.5+0.5=1, *255=255, round=255 -> 255
        bool ok = (y[0] == 0 && y[1] == 128 && y[2] == 255);
        LOG_PRINT("  y=[%u, %u, %u] (expected [0, 128, 255])",
                 (unsigned)y[0], (unsigned)y[1], (unsigned)y[2]);

        if (ok) { passed++; LOG_PRINT("  Result: PASS"); }
        else { failed++; LOG_PRINT("  Result: FAIL"); }
    }

    // Test 6: Single element [1, 1]
    {
        LOG_PRINT("\nTest 6: Single element [1, 1]");
        float x[] = {0.5f};
        uint8_t y[1];

        ComputeGoldenSamplePermute(x, y, 1, 1);

        // 0.5 -> clamp=0.5, *0.5+0.5=0.75, *255=191.25, round=191
        bool ok = (y[0] == 191);
        LOG_PRINT("  y[0]=%u (expected 191)", (unsigned)y[0]);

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

void FillConstantData(float* data, size_t size, float value) {
    for (size_t i = 0; i < size; ++i) {
        data[i] = value;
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

enum class DataRange {
    UNIFORM_NEG1_POS1,   // [-1, 1] uniform
    UNIFORM_NEG5_POS5,   // [-5, 5] containing out-of-range values
    ALL_ZERO,            // all 0.0
    ALL_POS_ONE,         // all 1.0
    ALL_NEG_ONE,         // all -1.0
};

struct TestCase {
    const char* name;
    int64_t m;
    int64_t n;
    DataRange data_range;
    unsigned seed;
};

const char* DataRangeToString(DataRange dr) {
    switch (dr) {
        case DataRange::UNIFORM_NEG1_POS1: return "[-1,1]";
        case DataRange::UNIFORM_NEG5_POS5: return "[-5,5]";
        case DataRange::ALL_ZERO:          return "all_zero";
        case DataRange::ALL_POS_ONE:       return "all_1.0";
        case DataRange::ALL_NEG_ONE:       return "all_-1.0";
    }
    return "unknown";
}

void PrepareInputData(float* data, size_t size, DataRange range, unsigned seed) {
    switch (range) {
        case DataRange::UNIFORM_NEG1_POS1:
            GenerateRandomData(data, size, -1.0f, 1.0f, seed);
            break;
        case DataRange::UNIFORM_NEG5_POS5:
            GenerateRandomData(data, size, -5.0f, 5.0f, seed);
            break;
        case DataRange::ALL_ZERO:
            FillConstantData(data, size, 0.0f);
            break;
        case DataRange::ALL_POS_ONE:
            FillConstantData(data, size, 1.0f);
            break;
        case DataRange::ALL_NEG_ONE:
            FillConstantData(data, size, -1.0f);
            break;
    }
}

// ============================================================================
// Mock mode test runner
// ============================================================================

#ifdef USE_MOCK_ACLNN

bool RunTest(const TestCase& tc) {
    LOG_PRINT("\n[Mock] Test: %s  shape=[%ld,%ld]  range=%s",
             tc.name, (long)tc.m, (long)tc.n, DataRangeToString(tc.data_range));

    int64_t inputSize = tc.m * tc.n;
    int64_t outputSize = tc.n * tc.m; // same total, but shaped [n, m]

    // Generate input data in fp32
    std::vector<float> x_fp32(inputSize);
    PrepareInputData(x_fp32.data(), inputSize, tc.data_range, tc.seed);

    // Compute golden
    std::vector<uint8_t> golden_y(outputSize);
    ComputeGoldenSamplePermute(x_fp32.data(), golden_y.data(), tc.m, tc.n);

    // In mock mode, "actual" equals golden (validates test framework flow)
    bool pass = CompareResultsUint8(golden_y.data(), golden_y.data(), outputSize, "y");

    return pass;
}

#else

// ============================================================================
// Real mode test runner
// ============================================================================

bool RunTest(const TestCase& tc, aclrtStream stream) {
    LOG_PRINT("\n[Real] Test: %s  shape=[%ld,%ld]  range=%s",
             tc.name, (long)tc.m, (long)tc.n, DataRangeToString(tc.data_range));

    int64_t inputSize = tc.m * tc.n;
    int64_t outputSize = tc.n * tc.m;

    // Generate input data in fp32
    std::vector<float> x_fp32(inputSize);
    PrepareInputData(x_fp32.data(), inputSize, tc.data_range, tc.seed);

    // Compute golden
    std::vector<uint8_t> golden_y(outputSize);
    ComputeGoldenSamplePermute(x_fp32.data(), golden_y.data(), tc.m, tc.n);

    // Prepare host data for device transfer
    std::vector<float> x_host(x_fp32);
    std::vector<uint8_t> y_host(outputSize, 0);

    // Create device tensors
    void* x_dev = nullptr;
    void* y_dev = nullptr;
    aclTensor* x_tensor = nullptr;
    aclTensor* y_tensor = nullptr;

    std::vector<int64_t> inputShape = {tc.m, tc.n};
    std::vector<int64_t> outputShape = {tc.n, tc.m};

    bool setup_ok = true;

    // Allocate and copy x (float32) to device
    {
        size_t bytes = inputSize * sizeof(float);
        auto ret = aclrtMalloc(&x_dev, bytes, ACL_MEM_MALLOC_HUGE_FIRST);
        if (ret != ACL_SUCCESS) { LOG_PRINT("  aclrtMalloc x failed: %d", ret); setup_ok = false; }
        if (setup_ok) {
            ret = aclrtMemcpy(x_dev, bytes, x_host.data(), bytes, ACL_MEMCPY_HOST_TO_DEVICE);
            if (ret != ACL_SUCCESS) { LOG_PRINT("  aclrtMemcpy x failed: %d", ret); setup_ok = false; }
        }
        if (setup_ok) {
            auto strides = ComputeStrides(inputShape);
            x_tensor = aclCreateTensor(inputShape.data(), inputShape.size(), ACL_FLOAT,
                                        strides.data(), 0, aclFormat::ACL_FORMAT_ND,
                                        inputShape.data(), inputShape.size(), x_dev);
            if (!x_tensor) { LOG_PRINT("  aclCreateTensor x failed"); setup_ok = false; }
        }
    }

    // Allocate y (uint8) on device
    if (setup_ok) {
        size_t bytes = outputSize * sizeof(uint8_t);
        auto ret = aclrtMalloc(&y_dev, bytes, ACL_MEM_MALLOC_HUGE_FIRST);
        if (ret != ACL_SUCCESS) { LOG_PRINT("  aclrtMalloc y failed: %d", ret); setup_ok = false; }
        if (setup_ok) {
            ret = aclrtMemcpy(y_dev, bytes, y_host.data(), bytes, ACL_MEMCPY_HOST_TO_DEVICE);
            if (ret != ACL_SUCCESS) { LOG_PRINT("  aclrtMemcpy y failed: %d", ret); setup_ok = false; }
        }
        if (setup_ok) {
            auto strides = ComputeStrides(outputShape);
            y_tensor = aclCreateTensor(outputShape.data(), outputShape.size(), ACL_UINT8,
                                        strides.data(), 0, aclFormat::ACL_FORMAT_ND,
                                        outputShape.data(), outputShape.size(), y_dev);
            if (!y_tensor) { LOG_PRINT("  aclCreateTensor y failed"); setup_ok = false; }
        }
    }

    if (!setup_ok) {
        if (x_tensor) aclDestroyTensor(x_tensor);
        if (y_tensor) aclDestroyTensor(y_tensor);
        if (x_dev) aclrtFree(x_dev);
        if (y_dev) aclrtFree(y_dev);
        return false;
    }

    // Call aclnnSamplePermuteCustom
    uint64_t workspaceSize = 0;
    aclOpExecutor* executor = nullptr;

    auto ret = aclnnSamplePermuteCustomGetWorkspaceSize(x_tensor, y_tensor,
                                                         &workspaceSize, &executor);
    if (ret != ACL_SUCCESS) {
        LOG_PRINT("  GetWorkspaceSize failed: %d", ret);
        aclDestroyTensor(x_tensor);
        aclDestroyTensor(y_tensor);
        aclrtFree(x_dev);
        aclrtFree(y_dev);
        return false;
    }

    void* workspace = nullptr;
    if (workspaceSize > 0) {
        aclrtMalloc(&workspace, workspaceSize, ACL_MEM_MALLOC_HUGE_FIRST);
    }

    ret = aclnnSamplePermuteCustom(workspace, workspaceSize, executor, stream);
    if (ret != ACL_SUCCESS) {
        LOG_PRINT("  aclnnSamplePermuteCustom failed: %d", ret);
        if (workspace) aclrtFree(workspace);
        aclDestroyTensor(x_tensor);
        aclDestroyTensor(y_tensor);
        aclrtFree(x_dev);
        aclrtFree(y_dev);
        return false;
    }

    aclrtSynchronizeStream(stream);

    // Copy result back
    std::vector<uint8_t> y_result(outputSize);
    aclrtMemcpy(y_result.data(), outputSize * sizeof(uint8_t),
                y_dev, outputSize * sizeof(uint8_t), ACL_MEMCPY_DEVICE_TO_HOST);

    // Compare
    bool pass = CompareResultsUint8(golden_y.data(), y_result.data(), outputSize, "y");

    // Cleanup
    if (workspace) aclrtFree(workspace);
    aclDestroyTensor(x_tensor);
    aclDestroyTensor(y_tensor);
    aclrtFree(x_dev);
    aclrtFree(y_dev);

    return pass;
}

#endif

// ============================================================================
// L0 test cases (Iteration 1: fp32 basic cases from L0_test_cases.csv)
// ============================================================================

std::vector<TestCase> GetTestCases() {
    return {
        // L0_001: fp32, [64, 32], [-1,1] uniform - basic fp32 small matrix
        {"L0_001-fp32-64x32-uniform",
         64, 32, DataRange::UNIFORM_NEG1_POS1, 42},

        // L0_003: fp32, [32, 64], [-5,5] - clamp truncation verification
        {"L0_003-fp32-32x64-clamp",
         32, 64, DataRange::UNIFORM_NEG5_POS5, 44},

        // L0_004: fp32, [1, 1], [-1,1] uniform - minimum shape degenerate case
        {"L0_004-fp32-1x1-minimal",
         1, 1, DataRange::UNIFORM_NEG1_POS1, 45},
    };
}

// ============================================================================
// Main
// ============================================================================

int main(int argc, char* argv[]) {
    LOG_PRINT("\n========================================");
    LOG_PRINT("SamplePermute ST Test");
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

    LOG_PRINT("\nExecuting L0 test cases (Iteration 1: fp32)...");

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
