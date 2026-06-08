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
 * @file test_aclnn_quant_matmul_gelu.cpp
 * @brief aclnn 调用示例 - quant_matmul + gelu 融合算子（读取 bin 输入与 golden）
 *
 * out = gelu_tanh( (x1 @ x2^T) * scale[n] * pertoken_scale[m] + bias[n] )
 *   - x1[M, K]            int8
 *   - x2[N, K]            int8     (转置语义)
 *   - scale[N]            float32
 *   - pertoken_scale[M]   float32
 *   - bias[N]             bfloat16
 *   - out[M, N]           bfloat16
 *
 * 输入与 golden 由 gen_golden.py（torch BLAS matmul）预先生成为 bin，
 * 本程序仅读取 bin → 调用 aclnnQuantMatmulGelu → 与 golden 比较（rtol=atol=3e-2）。
 *
 * 用法: ./test_aclnn_quant_matmul_gelu M K N [data_dir]   (data_dir 默认 ./data)
 *   data_dir 内需含: input/x1.bin / input/x2.bin / input/scale.bin /
 *                    input/pertoken_scale.bin / input/bias.bin / output/golden.bin
 */

#include <iostream>
#include <fstream>
#include <string>
#include <vector>
#include <cmath>
#include <cstring>
#include <cstdint>
#include "acl/acl.h"
#include "aclnn_quant_matmul_gelu.h"

#define CHECK_RET(cond, return_expr) \
    do {                             \
        if (!(cond)) {               \
            return_expr;             \
        }                            \
    } while (0)

#define LOG_PRINT(message, ...)         \
    do {                                \
        printf(message, ##__VA_ARGS__); \
    } while (0)

static float Bf16ToFloat(uint16_t bf16)
{
    uint32_t bits = static_cast<uint32_t>(bf16) << 16;
    float f;
    std::memcpy(&f, &bits, sizeof(float));
    return f;
}

template <typename T>
static bool ReadBin(const std::string& path, std::vector<T>& buf)
{
    std::ifstream f(path, std::ios::binary);
    if (!f) {
        LOG_PRINT("Failed to open %s\n", path.c_str());
        return false;
    }
    f.read(reinterpret_cast<char*>(buf.data()), static_cast<std::streamsize>(buf.size() * sizeof(T)));
    if (!f) {
        LOG_PRINT("Failed to read %zu bytes from %s\n", buf.size() * sizeof(T), path.c_str());
        return false;
    }
    return true;
}

int64_t GetShapeSize(const std::vector<int64_t>& shape)
{
    int64_t s = 1;
    for (auto i : shape) s *= i;
    return s;
}

int Init(int32_t deviceId, aclrtStream* stream)
{
    auto ret = aclInit(nullptr);
    CHECK_RET(ret == ACL_SUCCESS, LOG_PRINT("aclInit failed. ERROR: %d\n", ret); return ret);
    ret = aclrtSetDevice(deviceId);
    CHECK_RET(ret == ACL_SUCCESS, LOG_PRINT("aclrtSetDevice failed. ERROR: %d\n", ret); return ret);
    ret = aclrtCreateStream(stream);
    CHECK_RET(ret == ACL_SUCCESS, LOG_PRINT("aclrtCreateStream failed. ERROR: %d\n", ret); return ret);
    return 0;
}

template <typename T>
int CreateAclTensor(
    const std::vector<T>& hostData, const std::vector<int64_t>& shape, void** deviceAddr,
    aclDataType dataType, aclTensor** tensor)
{
    auto size = GetShapeSize(shape) * sizeof(T);
    auto ret = aclrtMalloc(deviceAddr, size, ACL_MEM_MALLOC_HUGE_FIRST);
    CHECK_RET(ret == ACL_SUCCESS, LOG_PRINT("aclrtMalloc failed. ERROR: %d\n", ret); return ret);
    ret = aclrtMemcpy(*deviceAddr, size, hostData.data(), size, ACL_MEMCPY_HOST_TO_DEVICE);
    CHECK_RET(ret == ACL_SUCCESS, LOG_PRINT("aclrtMemcpy H2D failed. ERROR: %d\n", ret); return ret);

    std::vector<int64_t> strides(shape.size(), 1);
    for (int64_t i = shape.size() - 2; i >= 0; i--) {
        strides[i] = shape[i + 1] * strides[i + 1];
    }

    *tensor = aclCreateTensor(
        shape.data(), shape.size(), dataType, strides.data(), 0, aclFormat::ACL_FORMAT_ND,
        shape.data(), shape.size(), *deviceAddr);
    return 0;
}

int main(int argc, char** argv)
{
    int64_t M = 256, K = 256, N = 256;
    std::string dataDir = "./data";
    if (argc >= 4) {
        M = std::atoll(argv[1]);
        K = std::atoll(argv[2]);
        N = std::atoll(argv[3]);
    }
    if (argc >= 5) {
        dataDir = argv[4];
    }
    LOG_PRINT("[quant_matmul_gelu aclnn] M=%ld K=%ld N=%ld data_dir=%s\n", M, K, N, dataDir.c_str());

    int32_t deviceId = 0;
    aclrtStream stream;
    auto ret = Init(deviceId, &stream);
    CHECK_RET(ret == ACL_SUCCESS, LOG_PRINT("Init acl failed. ERROR: %d\n", ret); return ret);

    std::vector<int64_t> x1Shape = {M, K};
    std::vector<int64_t> x2Shape = {N, K};
    std::vector<int64_t> scaleShape = {N};
    std::vector<int64_t> ptShape = {M};
    std::vector<int64_t> biasShape = {N};
    std::vector<int64_t> yShape = {M, N};

    // ---- 读取 gen_golden.py 生成的输入与 golden ----
    std::vector<int8_t> x1Host(M * K);
    std::vector<int8_t> x2Host(N * K);
    std::vector<float> scaleHost(N);
    std::vector<float> ptHost(M);
    std::vector<uint16_t> biasHost(N);   // bf16 stored as uint16
    std::vector<uint16_t> goldenHost(M * N);
    std::vector<uint16_t> yHost(M * N, 0);

    bool ok = ReadBin(dataDir + "/input/x1.bin", x1Host)
        && ReadBin(dataDir + "/input/x2.bin", x2Host)
        && ReadBin(dataDir + "/input/scale.bin", scaleHost)
        && ReadBin(dataDir + "/input/pertoken_scale.bin", ptHost)
        && ReadBin(dataDir + "/input/bias.bin", biasHost)
        && ReadBin(dataDir + "/output/golden.bin", goldenHost);
    CHECK_RET(ok, LOG_PRINT("Failed to read input/golden bins from %s. "
        "请先运行: python3 gen_golden.py %ld %ld %ld %s\n",
        dataDir.c_str(), M, K, N, dataDir.c_str()); return 1);

    // ---- 创建 aclTensor ----
    aclTensor* x1 = nullptr; void* x1Dev = nullptr;
    aclTensor* x2 = nullptr; void* x2Dev = nullptr;
    aclTensor* scale = nullptr; void* scaleDev = nullptr;
    aclTensor* pt = nullptr; void* ptDev = nullptr;
    aclTensor* bias = nullptr; void* biasDev = nullptr;
    aclTensor* y = nullptr; void* yDev = nullptr;

    ret = CreateAclTensor(x1Host, x1Shape, &x1Dev, aclDataType::ACL_INT8, &x1);
    CHECK_RET(ret == ACL_SUCCESS, return ret);
    ret = CreateAclTensor(x2Host, x2Shape, &x2Dev, aclDataType::ACL_INT8, &x2);
    CHECK_RET(ret == ACL_SUCCESS, return ret);
    ret = CreateAclTensor(scaleHost, scaleShape, &scaleDev, aclDataType::ACL_FLOAT, &scale);
    CHECK_RET(ret == ACL_SUCCESS, return ret);
    ret = CreateAclTensor(ptHost, ptShape, &ptDev, aclDataType::ACL_FLOAT, &pt);
    CHECK_RET(ret == ACL_SUCCESS, return ret);
    ret = CreateAclTensor(biasHost, biasShape, &biasDev, aclDataType::ACL_BF16, &bias);
    CHECK_RET(ret == ACL_SUCCESS, return ret);
    ret = CreateAclTensor(yHost, yShape, &yDev, aclDataType::ACL_BF16, &y);
    CHECK_RET(ret == ACL_SUCCESS, return ret);

    // ---- 第一段接口: GetWorkspaceSize ----
    uint64_t workspaceSize = 0;
    aclOpExecutor* executor = nullptr;
    ret = aclnnQuantMatmulGeluGetWorkspaceSize(x1, x2, scale, pt, bias, y, &workspaceSize, &executor);
    CHECK_RET(ret == ACL_SUCCESS,
        LOG_PRINT("aclnnQuantMatmulGeluGetWorkspaceSize failed. ERROR: %d\n", ret); return ret);
    LOG_PRINT("workspaceSize = %lu\n", workspaceSize);

    void* workspaceAddr = nullptr;
    if (workspaceSize > 0) {
        ret = aclrtMalloc(&workspaceAddr, workspaceSize, ACL_MEM_MALLOC_HUGE_FIRST);
        CHECK_RET(ret == ACL_SUCCESS, LOG_PRINT("aclrtMalloc workspace failed. ERROR: %d\n", ret); return ret);
    }

    // ---- 第二段接口: 执行 ----
    ret = aclnnQuantMatmulGelu(workspaceAddr, workspaceSize, executor, stream);
    CHECK_RET(ret == ACL_SUCCESS, LOG_PRINT("aclnnQuantMatmulGelu failed. ERROR: %d\n", ret); return ret);

    ret = aclrtSynchronizeStream(stream);
    CHECK_RET(ret == ACL_SUCCESS, LOG_PRINT("aclrtSynchronizeStream failed. ERROR: %d\n", ret); return ret);

    // ---- 拷回结果并与 golden 比较 ----
    std::vector<uint16_t> resultData(M * N, 0);
    ret = aclrtMemcpy(resultData.data(), resultData.size() * sizeof(uint16_t),
        yDev, resultData.size() * sizeof(uint16_t), ACL_MEMCPY_DEVICE_TO_HOST);
    CHECK_RET(ret == ACL_SUCCESS, LOG_PRINT("aclrtMemcpy D2H failed. ERROR: %d\n", ret); return ret);

    const float rtol = 3e-2f, atol = 3e-2f;
    int64_t numel = M * N;
    int64_t failCount = 0;
    float maxAbsErr = 0.0f, maxRelErr = 0.0f;
    int64_t printed = 0;
    for (int64_t i = 0; i < numel; ++i) {
        float actual = Bf16ToFloat(resultData[i]);
        float g = Bf16ToFloat(goldenHost[i]);
        float absErr = std::fabs(actual - g);
        float relErr = absErr / std::max(std::fabs(g), 1e-8f);
        maxAbsErr = std::max(maxAbsErr, absErr);
        maxRelErr = std::max(maxRelErr, relErr);
        if (absErr > atol + rtol * std::fabs(g)) {
            failCount++;
            if (printed < 16) {
                LOG_PRINT("  MISMATCH [%ld,%ld] golden=%.6f actual=%.6f absErr=%.4e relErr=%.4e\n",
                    i / N, i % N, g, actual, absErr, relErr);
                printed++;
            }
        }
    }

    LOG_PRINT("\n[summary] numel=%ld  maxAbsErr=%.4e  maxRelErr=%.4e  failCount=%ld\n",
        numel, maxAbsErr, maxRelErr, failCount);
    LOG_PRINT("sample golden[0..3]: %.4f %.4f %.4f %.4f\n",
        Bf16ToFloat(goldenHost[0]), Bf16ToFloat(goldenHost[1]),
        Bf16ToFloat(goldenHost[2]), Bf16ToFloat(goldenHost[3]));
    LOG_PRINT("sample actual[0..3]: %.4f %.4f %.4f %.4f\n",
        Bf16ToFloat(resultData[0]), Bf16ToFloat(resultData[1]),
        Bf16ToFloat(resultData[2]), Bf16ToFloat(resultData[3]));

    bool pass = (failCount == 0);
    LOG_PRINT("%s\n", pass ? "[PASS] aclnn result matches golden." :
                             "[FAIL] aclnn result differs from golden.");

    // ---- 释放 ----
    aclDestroyTensor(x1); aclDestroyTensor(x2); aclDestroyTensor(scale);
    aclDestroyTensor(pt); aclDestroyTensor(bias); aclDestroyTensor(y);
    aclrtFree(x1Dev); aclrtFree(x2Dev); aclrtFree(scaleDev);
    aclrtFree(ptDev); aclrtFree(biasDev); aclrtFree(yDev);
    if (workspaceSize > 0) aclrtFree(workspaceAddr);
    aclrtDestroyStream(stream);
    aclrtResetDevice(deviceId);
    aclFinalize();

    return pass ? 0 : 1;
}
