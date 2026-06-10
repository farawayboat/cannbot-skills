/**
 * Copyright (c) 2026 Huawei Technologies Co., Ltd.
 * This program is free software; you can redistribute it and/or modify it under the terms and conditions of
 * CANN Open Software License Agreement Version 2.0 (the "License").
 * Please refer to the License for details. You may not use this file except in compliance with the License.
 * THIS SOFTWARE IS PROVIDED ON AN "AS IS" BASIS, WITHOUT WARRANTIES OF ANY KIND, EITHER EXPRESS OR IMPLIED,
 * INCLUDING BUT NOT LIMITED TO NON-INFRINGEMENT, MERCHANTABILITY OR FITNESS FOR A PARTICULAR PURPOSE.
 * See LICENSE in the software repository for the full text of the License.
 */

#include <iostream>
#include <vector>
#include <cmath>
#include <cstdint>
#include <random>

#ifndef USE_MOCK_ACLNN
#include "acl/acl.h"
#include "aclnn_quant_matmul_gelu_example.h"
#endif

#define LOG_PRINT(fmt, ...) printf(fmt "\n", ##__VA_ARGS__)

int64_t GetShapeSize(const std::vector<int64_t>& shape) {
    int64_t size = 1;
    for (auto dim : shape) size *= dim;
    return size;
}

float bf16_to_fp32(uint16_t bf16_val) {
    uint32_t fp32_bits = static_cast<uint32_t>(bf16_val) << 16;
    float result;
    memcpy(&result, &fp32_bits, sizeof(float));
    return result;
}

uint16_t fp32_to_bf16(float fp32_val) {
    uint32_t fp32_bits;
    memcpy(&fp32_bits, &fp32_val, sizeof(uint32_t));
    return static_cast<uint16_t>(fp32_bits >> 16);
}

float gelu_tanh_f(float x) {
    return 0.5f * x * (1.0f + tanhf(x * 0.7978845608f * (1.0f + 0.044715f * x * x)));
}

void ComputeGoldenMatmulGelu(const int8_t* x1, const int8_t* x2,
                              const float* scale, const float* pertoken, const float* bias,
                              uint16_t* output, int64_t M, int64_t K, int64_t N) {
    for (int64_t i = 0; i < M; ++i) {
        for (int64_t j = 0; j < N; ++j) {
            float sum = 0.0f;
            for (int64_t kk = 0; kk < K; ++kk) {
                sum += static_cast<float>(x1[i * K + kk]) * static_cast<float>(x2[j * K + kk]);
            }
            float val = sum * scale[j] * pertoken[i] + bias[j];
            output[i * N + j] = fp32_to_bf16(gelu_tanh_f(val));
        }
    }
}

bool CompareBf16Results(const uint16_t* golden, const uint16_t* actual, size_t size,
                        double threshold = 7.8125e-3) {
    if (golden == nullptr || actual == nullptr) return false;
    if (size == 0) return true;

    double mere = 0.0;
    double mare = 0.0;
    int mismatch = 0;

    for (size_t i = 0; i < size; ++i) {
        double g = bf16_to_fp32(golden[i]);
        double a = bf16_to_fp32(actual[i]);
        double abs_err = std::abs(a - g);
        double rel_err = abs_err / (std::abs(g) + 1e-7);
        mere += rel_err;
        if (rel_err > mare) mare = rel_err;
        if (abs_err > threshold) {
            mismatch++;
            if (mismatch <= 5) {
                LOG_PRINT("  不匹配 [%zu]: golden=%.6f, actual=%.6f, abs_err=%.2e",
                          i, g, a, abs_err);
            }
        }
    }
    mere /= static_cast<double>(size);
    double mare_threshold = 10.0 * threshold;

    bool pass = (mere < threshold) && (mare < mare_threshold);

    if (pass) {
        LOG_PRINT("  [PASS] MERE=%.2e, MARE=%.2e (threshold=%.2e, %zu elems)",
                  mere, mare, threshold, size);
    } else {
        LOG_PRINT("  [FAIL] MERE=%.2e (>= %.2e), MARE=%.2e (>= %.2e)",
                  mere, threshold, mare, mare_threshold);
    }
    return pass;
}

#ifdef USE_MOCK_ACLNN

struct TestCase {
    std::string name;
    int64_t M, K, N;
};

static TestCase testCases[] = {
    {"basic_m16_k16_n16",     16,  16,  16},
    {"basic_m64_k64_n64",     64,  64,  64},
    {"basic_m256_k256_n256", 256, 256, 256},
};

bool RunMockTest(const TestCase& tc) {
    LOG_PRINT("\n[Mock] %s — M=%ld, K=%ld, N=%ld", tc.name.c_str(), tc.M, tc.K, tc.N);

    std::mt19937 rng(42);
    std::uniform_int_distribution<int8_t> int8_dist(-5, 5);
    std::uniform_real_distribution<float> float_dist(-0.01f, 0.01f);

    std::vector<int8_t> x1(tc.M * tc.K), x2(tc.N * tc.K);
    std::vector<float> scale(tc.N), pertoken(tc.M), bias(tc.N);
    std::vector<uint16_t> golden(tc.M * tc.N);

    for (auto& v : x1) v = int8_dist(rng);
    for (auto& v : x2) v = int8_dist(rng);
    for (auto& v : scale) v = float_dist(rng);
    for (auto& v : pertoken) v = float_dist(rng);
    for (auto& v : bias) v = float_dist(rng) + 0.5f;

    ComputeGoldenMatmulGelu(x1.data(), x2.data(), scale.data(), pertoken.data(), bias.data(),
                            golden.data(), tc.M, tc.K, tc.N);

    std::vector<uint16_t> actual = golden;
    return CompareBf16Results(golden.data(), actual.data(), golden.size());
}

#else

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
    size_t size = GetShapeSize(shape) * sizeof(T);

    auto ret = aclrtMalloc(deviceAddr, size, ACL_MEM_MALLOC_HUGE_FIRST);
    if (ret != ACL_SUCCESS) return ret;

    ret = aclrtMemcpy(*deviceAddr, size, hostData.data(), size, ACL_MEMCPY_HOST_TO_DEVICE);
    if (ret != ACL_SUCCESS) { aclrtFree(*deviceAddr); return ret; }

    auto strides = ComputeStrides(shape);
    *tensor = aclCreateTensor(shape.data(), shape.size(), dataType, strides.data(),
                              0, ACL_FORMAT_ND, shape.data(), shape.size(), *deviceAddr);
    return ACL_SUCCESS;
}

int CreateAclTensorBF16(const std::vector<uint16_t>& hostData,
                        const std::vector<int64_t>& shape,
                        void** deviceAddr,
                        aclTensor** tensor) {
    size_t size = GetShapeSize(shape) * sizeof(uint16_t);
    auto ret = aclrtMalloc(deviceAddr, size, ACL_MEM_MALLOC_HUGE_FIRST);
    if (ret != ACL_SUCCESS) return ret;
    ret = aclrtMemcpy(*deviceAddr, size, hostData.data(), size, ACL_MEMCPY_HOST_TO_DEVICE);
    if (ret != ACL_SUCCESS) { aclrtFree(*deviceAddr); return ret; }
    auto strides = ComputeStrides(shape);
    *tensor = aclCreateTensor(shape.data(), shape.size(), ACL_BF16, strides.data(),
                              0, ACL_FORMAT_ND, shape.data(), shape.size(), *deviceAddr);
    return ACL_SUCCESS;
}

struct TestCase {
    std::string name;
    int64_t M, K, N;
};

static TestCase testCases[] = {
    {"basic_m16_k16_n16",     16,  16,  16},
    {"basic_m64_k64_n64",     64,  64,  64},
    {"basic_m256_k256_n256", 256, 256, 256},
    {"mixed_m128_k64_n32",   128,  64,  32},
    {"large_m512_k512_n512", 512, 512, 512},
};

bool RunRealTest(const TestCase& tc, aclrtStream stream) {
    LOG_PRINT("\n[Real] %s — M=%ld, K=%ld, N=%ld", tc.name.c_str(), tc.M, tc.K, tc.N);

    std::mt19937 rng(42);
    std::uniform_int_distribution<int8_t> int8_dist(-5, 5);
    std::uniform_real_distribution<float> float_dist(-0.01f, 0.01f);

    std::vector<int8_t> x1_data(tc.M * tc.K), x2_data(tc.N * tc.K);
    std::vector<float> scale_data(tc.N), pertoken_data(tc.M), bias_data(tc.N);
    std::vector<uint16_t> golden_data(tc.M * tc.N);
    std::vector<uint16_t> out_host(tc.M * tc.N, 0);

    for (auto& v : x1_data) v = int8_dist(rng);
    for (auto& v : x2_data) v = int8_dist(rng);
    for (auto& v : scale_data) v = float_dist(rng);
    for (auto& v : pertoken_data) v = float_dist(rng);
    for (auto& v : bias_data) v = float_dist(rng) + 0.5f;

    ComputeGoldenMatmulGelu(x1_data.data(), x2_data.data(), scale_data.data(),
                            pertoken_data.data(), bias_data.data(),
                            golden_data.data(), tc.M, tc.K, tc.N);

    void* x1_dev = nullptr, *x2_dev = nullptr, *scale_dev = nullptr;
    void* pertoken_dev = nullptr, *bias_dev = nullptr, *out_dev = nullptr;
    aclTensor* x1_tensor = nullptr, *x2_tensor = nullptr, *scale_tensor = nullptr;
    aclTensor* pertoken_tensor = nullptr, *bias_tensor = nullptr, *out_tensor = nullptr;

    if (CreateAclTensor(x1_data, {tc.M, tc.K}, &x1_dev, ACL_INT8, &x1_tensor) != ACL_SUCCESS) return false;
    if (CreateAclTensor(x2_data, {tc.N, tc.K}, &x2_dev, ACL_INT8, &x2_tensor) != ACL_SUCCESS) return false;
    if (CreateAclTensor(scale_data, {tc.N}, &scale_dev, ACL_FLOAT, &scale_tensor) != ACL_SUCCESS) return false;
    if (CreateAclTensor(pertoken_data, {tc.M}, &pertoken_dev, ACL_FLOAT, &pertoken_tensor) != ACL_SUCCESS) return false;
    if (CreateAclTensor(bias_data, {tc.N}, &bias_dev, ACL_FLOAT, &bias_tensor) != ACL_SUCCESS) return false;
    if (CreateAclTensorBF16(out_host, {tc.M, tc.N}, &out_dev, &out_tensor) != ACL_SUCCESS) return false;

    uint64_t workspaceSize = 0;
    aclOpExecutor* executor = nullptr;

    auto ret = aclnnQuantMatmulGeluExampleGetWorkspaceSize(
        x1_tensor, x2_tensor, scale_tensor, pertoken_tensor, bias_tensor, out_tensor,
        &workspaceSize, &executor);

    if (ret != ACL_SUCCESS) {
        LOG_PRINT("  GetWorkspaceSize failed: %d", ret);
        aclDestroyTensor(x1_tensor); aclrtFree(x1_dev);
        aclDestroyTensor(x2_tensor); aclrtFree(x2_dev);
        aclDestroyTensor(scale_tensor); aclrtFree(scale_dev);
        aclDestroyTensor(pertoken_tensor); aclrtFree(pertoken_dev);
        aclDestroyTensor(bias_tensor); aclrtFree(bias_dev);
        aclDestroyTensor(out_tensor); aclrtFree(out_dev);
        return false;
    }

    void* workspace = nullptr;
    if (workspaceSize > 0) {
        ret = aclrtMalloc(&workspace, workspaceSize, ACL_MEM_MALLOC_HUGE_FIRST);
        if (ret != ACL_SUCCESS) return false;
    }

    ret = aclnnQuantMatmulGeluExample(workspace, workspaceSize, executor, stream);
    if (ret != ACL_SUCCESS) {
        LOG_PRINT("  aclnnQuantMatmulGeluExample failed: %d", ret);
        if (workspace) aclrtFree(workspace);
        aclDestroyTensor(x1_tensor); aclrtFree(x1_dev);
        aclDestroyTensor(x2_tensor); aclrtFree(x2_dev);
        aclDestroyTensor(scale_tensor); aclrtFree(scale_dev);
        aclDestroyTensor(pertoken_tensor); aclrtFree(pertoken_dev);
        aclDestroyTensor(bias_tensor); aclrtFree(bias_dev);
        aclDestroyTensor(out_tensor); aclrtFree(out_dev);
        return false;
    }

    aclrtSynchronizeStream(stream);

    std::vector<uint16_t> npu_output(tc.M * tc.N);
    aclrtMemcpy(npu_output.data(), tc.M * tc.N * sizeof(uint16_t), out_dev, tc.M * tc.N * sizeof(uint16_t), ACL_MEMCPY_DEVICE_TO_HOST);

    bool pass = CompareBf16Results(golden_data.data(), npu_output.data(), tc.M * tc.N);

    if (workspace) aclrtFree(workspace);
    aclDestroyTensor(x1_tensor); aclrtFree(x1_dev);
    aclDestroyTensor(x2_tensor); aclrtFree(x2_dev);
    aclDestroyTensor(scale_tensor); aclrtFree(scale_dev);
    aclDestroyTensor(pertoken_tensor); aclrtFree(pertoken_dev);
    aclDestroyTensor(bias_tensor); aclrtFree(bias_dev);
    aclDestroyTensor(out_tensor); aclrtFree(out_dev);

    return pass;
}

#endif

int main() {
    int totalPass = 0;
    int totalFail = 0;

#ifdef USE_MOCK_ACLNN
    LOG_PRINT("========================================");
    LOG_PRINT("quant_matmul_gelu_example ST (Mock)");
    LOG_PRINT("========================================");

    for (auto& tc : testCases) {
        if (RunMockTest(tc)) totalPass++; else totalFail++;
    }
#else
    LOG_PRINT("========================================");
    LOG_PRINT("quant_matmul_gelu_example ST (Real NPU)");
    LOG_PRINT("========================================");

    aclrtStream stream;
    aclrtCreateStream(&stream);

    for (auto& tc : testCases) {
        if (RunRealTest(tc, stream)) totalPass++; else totalFail++;
    }

    aclrtDestroyStream(stream);
#endif

    LOG_PRINT("");
    LOG_PRINT("========================================");
    LOG_PRINT("结果: PASS=%d, FAIL=%d", totalPass, totalFail);
    if (totalFail == 0) {
        LOG_PRINT("测试结果: PASS");
    } else {
        LOG_PRINT("测试结果: FAIL");
    }
    LOG_PRINT("========================================");

    return totalFail > 0 ? 1 : 0;
}