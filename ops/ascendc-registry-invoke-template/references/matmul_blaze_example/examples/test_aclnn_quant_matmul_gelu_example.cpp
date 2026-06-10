/**
 * Copyright (c) 2026 Huawei Technologies Co., Ltd.
 * This program is free software, you can redistribute it and/or modify it under the terms and conditions of
 * CANN Open Software License Agreement Version 2.0 (the "License").
 * Please refer to the License for details. You may not use this file except in compliance with the License.
 * THIS SOFTWARE IS PROVIDED ON AN "AS IS" BASIS, WITHOUT WARRANTIES OF ANY KIND, EITHER EXPRESS OR IMPLIED,
 * INCLUDING BUT NOT LIMITED TO NON-INFRINGEMENT, MERCHANTABILITY, OR FITNESS FOR A PARTICULAR PURPOSE.
 * See LICENSE in the root of the software repository for the full text of the License.
 */

/**
 * @file test_aclnn_quant_matmul_gelu_example.cpp
 * @brief quant_matmul_gelu_example 算子 aclnn 调用测试示例
 *
 * [MODIFY] 本文件是 aclnn 调用测试的骨架。开发新融合算子时：
 *   1. 修改头文件 include（aclnn_{op}.h）
 *   2. 修改 CreateAclTensor 的 shape/dtype 以匹配您的算子输入
 *   3. 修改 aclnn{Op}GetWorkspaceSize 调用参数
 *   4. 修改 golden 比对逻辑（tolerance、比较方式等）
 */

#include <iostream>
#include <vector>
#include <cstring>
#include <cmath>
#include <fstream>

#include "acl/acl.h"
#include "aclnn_quant_matmul_gelu_example.h"

#define ACL_CHECK(expr) \
    do { \
        aclnnStatus ret = (expr); \
        if (ret != ACLNN_SUCCESS) { \
            std::cerr << "[ERROR] ACL call failed: " << #expr << " ret=" << ret << std::endl; \
            return 1; \
        } \
    } while(0)

#define ACL_RT_CHECK(expr) \
    do { \
        aclError ret = (expr); \
        if (ret != ACL_SUCCESS) { \
            std::cerr << "[ERROR] ACL runtime call failed: " << #expr << " ret=" << ret << std::endl; \
            return 1; \
        } \
    } while(0)

static std::vector<char> ReadBinFile(const std::string& path) {
    std::ifstream f(path, std::ios::binary | std::ios::ate);
    if (!f.is_open()) {
        std::cerr << "[ERROR] Cannot open file: " << path << std::endl;
        return {};
    }
    auto size = f.tellg();
    f.seekg(0, std::ios::beg);
    std::vector<char> buf(size);
    f.read(buf.data(), size);
    return buf;
}

static aclTensor* CreateAclTensor(const std::vector<int64_t>& shape, aclDataType dtype,
    const std::vector<char>& data, aclOpExecutor* executor)
{
    auto* tensor = aclCreateTensor(shape.data(), shape.size(), dtype,
        nullptr, 0, aclFormat::ACL_FORMAT_ND, shape.data(), shape.size(), 0);
    if (tensor == nullptr) {
        std::cerr << "[ERROR] aclCreateTensor failed" << std::endl;
        return nullptr;
    }
    size_t elemCount = 1;
    for (auto d : shape) elemCount *= d;
    size_t dataSize = elemCount * aclGetDataSizeV2(dtype);
    if (!data.empty()) {
        ACL_RT_CHECK(aclrtMemcpy(aclGetTensorBuffer(tensor), dataSize,
            data.data(), dataSize, ACL_RT_MEMCPY_HOST_TO_DEVICE));
    }
    return tensor;
}

int main(int argc, char* argv[])
{
    int64_t M = 256, K = 256, N = 256;
    std::string dataDir = "./data";

    if (argc >= 4) {
        M = atoi(argv[1]);
        K = atoi(argv[2]);
        N = atoi(argv[3]);
    }
    if (argc >= 5) {
        dataDir = argv[4];
    }

    std::cout << "M=" << M << " K=" << K << " N=" << N << std::endl;

    ACL_RT_CHECK(aclInit(nullptr));
    ACL_RT_CHECK(aclrtSetDevice(0));
    aclrtStream stream;
    ACL_RT_CHECK(aclrtCreateStream(&stream));

    auto x1Data = ReadBinFile(dataDir + "/x1.bin");
    auto x2Data = ReadBinFile(dataDir + "/x2.bin");
    auto scaleData = ReadBinFile(dataDir + "/scale.bin");
    auto pertokenData = ReadBinFile(dataDir + "/pertoken_scale.bin");
    auto biasData = ReadBinFile(dataDir + "/bias_fp32.bin");
    auto goldenData = ReadBinFile(dataDir + "/golden_bf16.bin");

    if (x1Data.empty() || x2Data.empty() || scaleData.empty() ||
        pertokenData.empty() || biasData.empty() || goldenData.empty()) {
        std::cerr << "[ERROR] Missing input data files" << std::endl;
        return 1;
    }

    // [MODIFY] CreateAclTensor — shape/dtype 与您的算子输入匹配
    auto* x1 = CreateAclTensor({M, K}, ACL_INT8, x1Data, nullptr);
    auto* x2 = CreateAclTensor({N, K}, ACL_INT8, x2Data, nullptr);
    auto* scale = CreateAclTensor({N}, ACL_FLOAT, scaleData, nullptr);
    auto* pertokenScale = CreateAclTensor({M}, ACL_FLOAT, pertokenData, nullptr);
    auto* bias = CreateAclTensor({N}, ACL_FLOAT, biasData, nullptr);  // bf16→float 后的 bias
    auto* out = CreateAclTensor({M, N}, ACL_BF16, {}, nullptr);

    uint64_t workspaceSize = 0;
    aclOpExecutor* executor = nullptr;

    // [MODIFY] aclnn API 名称
    ACL_CHECK(aclnnQuantMatmulGeluExampleGetWorkspaceSize(
        x1, x2, scale, pertokenScale, bias, out, &workspaceSize, &executor));

    void* workspace = nullptr;
    if (workspaceSize > 0) {
        ACL_RT_CHECK(aclrtMalloc(&workspace, workspaceSize, ACL_RT_MEM_MALLOC_NORMAL_ONLY));
    }

    ACL_CHECK(aclnnQuantMatmulGeluExample(workspace, workspaceSize, executor, stream));
    ACL_RT_CHECK(aclrtSynchronizeStream(stream));

    // 读回结果并比对 golden
    size_t outElemCount = M * N;
    size_t outSize = outElemCount * 2;  // BF16 = 2 bytes
    std::vector<uint16_t> resultBf16(outElemCount);
    ACL_RT_CHECK(aclrtMemcpy(resultBf16.data(), outSize,
        aclGetTensorBuffer(out), outSize, ACL_RT_MEMCPY_DEVICE_TO_HOST));

    // [MODIFY] golden 比对 — tolerance 根据您的算子精度要求调整
    const uint16_t* goldenBf16 = reinterpret_cast<const uint16_t*>(goldenData.data());
    int failCount = 0;
    float maxRelErr = 0.0f;
    for (size_t i = 0; i < outElemCount; i++) {
        float goldenFp32 = float(goldenData.size() >= outElemCount * 4 ?
            *reinterpret_cast<const float*>(goldenData.data() + i * 4) : 0);
        float resultFp32 = bf16_to_fp32(resultBf16[i]);
        float goldenF32 = bf16_to_fp32(goldenBf16[i]);
        float relErr = fabs(resultFp32 - goldenF32) / (fabs(goldenF32) + 1e-6f);
        if (relErr > 0.01f) failCount++;
        if (relErr > maxRelErr) maxRelErr = relErr;
    }

    std::cout << "Max relative error: " << maxRelErr << std::endl;
    std::cout << "Fail count (>1%): " << failCount << "/" << outElemCount << std::endl;

    if (failCount == 0) {
        std::cout << "[PASS] Precision verification passed" << std::endl;
    } else {
        std::cout << "[FAIL] Precision verification failed" << std::endl;
    }

    if (workspace) aclrtFree(workspace);
    aclDestroyTensor(x1);
    aclDestroyTensor(x2);
    aclDestroyTensor(scale);
    aclDestroyTensor(pertokenScale);
    aclDestroyTensor(bias);
    aclDestroyTensor(out);
    aclrtDestroyStream(stream);
    ACL_RT_CHECK(aclrtResetDevice(0));
    ACL_RT_CHECK(aclFinalize());

    return failCount > 0 ? 1 : 0;
}

// BF16 → FP32 转换辅助函数
static float bf16_to_fp32(uint16_t bf16) {
    uint32_t fp32_bits = static_cast<uint32_t>(bf16) << 16;
    float result;
    memcpy(&result, &fp32_bits, sizeof(float));
    return result;
}