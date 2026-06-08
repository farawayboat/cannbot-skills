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
 * @file test_aclnn_matmul_bf16.cpp
 * @brief aclnn 调用示例 - matmul_bf16 算子 (BF16 矩阵乘法, 无 bias)
 *
 * 演示 aclnnMatmulBf16 两段式接口调用流程:
 *   C = A × B^T  (transposeA=false, transposeB=true)
 *   A: (M, K) BF16, B: (K, N) BF16 (transB=true → 实际存储为 (N,K) 列主序)
 *   C: (M, N) BF16
 */

#include <iostream>
#include <vector>
#include <cmath>
#include <cstring>
#include "acl/acl.h"
#include "aclnn_matmul_bf16.h"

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

int64_t GetShapeSize(const std::vector<int64_t>& shape)
{
    int64_t shapeSize = 1;
    for (auto i : shape) {
        shapeSize *= i;
    }
    return shapeSize;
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
    const std::vector<T>& hostData, const std::vector<int64_t>& shape, void** deviceAddr, aclDataType dataType,
    aclTensor** tensor)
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

static uint16_t FloatToBf16(float f)
{
    uint32_t bits;
    memcpy(&bits, &f, sizeof(float));
    return static_cast<uint16_t>(bits >> 16);
}

static float Bf16ToFloat(uint16_t bf16)
{
    uint32_t bits = static_cast<uint32_t>(bf16) << 16;
    float f;
    memcpy(&f, &bits, sizeof(float));
    return f;
}

int main()
{
    int32_t deviceId = 0;
    aclrtStream stream;
    auto ret = Init(deviceId, &stream);
    CHECK_RET(ret == ACL_SUCCESS, LOG_PRINT("Init acl failed. ERROR: %d\n", ret); return ret);

    // 2D GEMM: A(M,K) × B(K,N)^T → C(M,N)
    // transB=true: B 实际列主序存储 (N,K), 接口传入 shape 仍为 (K,N)
    const int64_t M = 64;
    const int64_t K = 64;
    const int64_t N = 64;

    std::vector<int64_t> x1Shape = {M, K};
    std::vector<int64_t> x2Shape = {K, N};
    std::vector<int64_t> yShape  = {M, N};

    int64_t x1Size = GetShapeSize(x1Shape);
    int64_t x2Size = GetShapeSize(x2Shape);
    int64_t ySize  = GetShapeSize(yShape);

    // 生成 host 侧 BF16 数据（使用 uint16_t 存储 bfloat16）
    std::vector<uint16_t> x1HostData(x1Size);
    std::vector<uint16_t> x2HostData(x2Size);
    for (int64_t i = 0; i < x1Size; ++i) {
        x1HostData[i] = FloatToBf16(1.0f);
    }
    for (int64_t i = 0; i < x2Size; ++i) {
        x2HostData[i] = FloatToBf16(1.0f);
    }

    // 分配输出 host 内存（初始化为 0）
    std::vector<uint16_t> yHostData(ySize, 0);

    // 创建 aclTensor
    aclTensor* x1 = nullptr;
    void* x1DeviceAddr = nullptr;
    ret = CreateAclTensor(x1HostData, x1Shape, &x1DeviceAddr, aclDataType::ACL_BF16, &x1);
    CHECK_RET(ret == ACL_SUCCESS, return ret);

    aclTensor* x2 = nullptr;
    void* x2DeviceAddr = nullptr;
    ret = CreateAclTensor(x2HostData, x2Shape, &x2DeviceAddr, aclDataType::ACL_BF16, &x2);
    CHECK_RET(ret == ACL_SUCCESS, return ret);

    aclTensor* y = nullptr;
    void* yDeviceAddr = nullptr;
    ret = CreateAclTensor(yHostData, yShape, &yDeviceAddr, aclDataType::ACL_BF16, &y);
    CHECK_RET(ret == ACL_SUCCESS, return ret);

    // 第一段接口: GetWorkspaceSize
    bool transposeA = false;
    bool transposeB = true;
    uint64_t workspaceSize = 0;
    aclOpExecutor* executor = nullptr;

    ret = aclnnMatmulBf16GetWorkspaceSize(x1, x2, transposeA, transposeB, y, &workspaceSize, &executor);
    CHECK_RET(ret == ACL_SUCCESS, LOG_PRINT("aclnnMatmulBf16GetWorkspaceSize failed. ERROR: %d\n", ret); return ret);

    LOG_PRINT("workspaceSize = %lu\n", workspaceSize);

    // 申请 workspace
    void* workspaceAddr = nullptr;
    if (workspaceSize > 0) {
        ret = aclrtMalloc(&workspaceAddr, workspaceSize, ACL_MEM_MALLOC_HUGE_FIRST);
        CHECK_RET(ret == ACL_SUCCESS, LOG_PRINT("aclrtMalloc workspace failed. ERROR: %d\n", ret); return ret);
    }

    // 第二段接口: 执行计算
    ret = aclnnMatmulBf16(workspaceAddr, workspaceSize, executor, stream);
    CHECK_RET(ret == ACL_SUCCESS, LOG_PRINT("aclnnMatmulBf16 failed. ERROR: %d\n", ret); return ret);

    // 同步等待
    ret = aclrtSynchronizeStream(stream);
    CHECK_RET(ret == ACL_SUCCESS, LOG_PRINT("aclrtSynchronizeStream failed. ERROR: %d\n", ret); return ret);

    // 拷贝结果到 host
    std::vector<uint16_t> resultData(ySize, 0);
    ret = aclrtMemcpy(resultData.data(), resultData.size() * sizeof(uint16_t),
        yDeviceAddr, ySize * sizeof(uint16_t), ACL_MEMCPY_DEVICE_TO_HOST);
    CHECK_RET(ret == ACL_SUCCESS, LOG_PRINT("aclrtMemcpy D2H failed. ERROR: %d\n", ret); return ret);

    // 验证结果: A=1.0, B=1.0 → C[i,j] = K * 1.0 * 1.0 = 64.0
    float expectedValue = static_cast<float>(K);
    bool allPassed = true;
    int64_t checkCount = std::min(ySize, static_cast<int64_t>(16));
    for (int64_t i = 0; i < checkCount; ++i) {
        float actual = Bf16ToFloat(resultData[i]);
        float diff = std::fabs(actual - expectedValue);
        float rtol = 0.02f;
        if (diff > rtol * std::fabs(expectedValue) && diff > 0.02f) {
            LOG_PRINT("FAIL: result[%ld] = %f, expected = %f, diff = %f\n", i, actual, expectedValue, diff);
            allPassed = false;
        }
    }

    if (allPassed) {
        LOG_PRINT("PASS: matmul_bf16 aclnn example verified (M=%ld, K=%ld, N=%ld)\n", M, K, N);
        LOG_PRINT("Expected C[i,j] = K = %ld, actual ≈ %f (bf16 tolerance)\n", K, Bf16ToFloat(resultData[0]));
    }

    // 打印部分结果
    LOG_PRINT("\nSample output (first 8 elements):\n");
    for (int64_t i = 0; i < 8; ++i) {
        LOG_PRINT("  C[%ld] = %f (bf16=0x%04x)\n", i, Bf16ToFloat(resultData[i]), resultData[i]);
    }

    // 释放资源
    aclDestroyTensor(x1);
    aclDestroyTensor(x2);
    aclDestroyTensor(y);
    aclrtFree(x1DeviceAddr);
    aclrtFree(x2DeviceAddr);
    aclrtFree(yDeviceAddr);
    if (workspaceSize > 0) {
        aclrtFree(workspaceAddr);
    }
    aclrtDestroyStream(stream);
    aclrtResetDevice(deviceId);
    aclFinalize();

    return allPassed ? 0 : 1;
}