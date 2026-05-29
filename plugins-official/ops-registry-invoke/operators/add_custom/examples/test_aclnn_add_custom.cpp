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
 * @file test_aclnn_add_custom.cpp
 * @brief AddCustom 算子 aclnn 调用示例
 *
 * ACLNN 两段式调用示例：
 * 1. aclnnAddCustomGetWorkspaceSize - 计算 workspace 大小
 * 2. aclnnAddCustom - 执行计算
 */

#include <iostream>
#include <vector>
#include "acl/acl.h"
#include "aclnn/aclnn_base.h"
#include "aclnn_add_custom.h"

#define CHECK_RET(cond, msg) do { \
    if (!(cond)) { \
        std::cerr << "[ERROR] " << msg << std::endl; \
        return -1; \
    } \
} while (0)

int main(int argc, char** argv)
{
    // 1. 初始化 ACL
    int32_t deviceId = 0;
    aclrtStream stream = nullptr;
    aclrtContext context = nullptr;

    aclError ret = aclInit(nullptr);
    CHECK_RET(ret == ACL_SUCCESS, "aclInit failed");

    ret = aclrtSetDevice(deviceId);
    CHECK_RET(ret == ACL_SUCCESS, "aclrtSetDevice failed");

    ret = aclrtCreateContext(&context, deviceId);
    CHECK_RET(ret == ACL_SUCCESS, "aclrtCreateContext failed");

    ret = aclrtCreateStream(&stream);
    CHECK_RET(ret == ACL_SUCCESS, "aclrtCreateStream failed");

    // 2. 准备数据: shape [8], float16
    std::vector<int64_t> shape = {8};
    std::vector<float> input1Data = {1.0f, 2.0f, 3.0f, 4.0f, 5.0f, 6.0f, 7.0f, 8.0f};
    std::vector<float> input2Data = {8.0f, 7.0f, 6.0f, 5.0f, 4.0f, 3.0f, 2.0f, 1.0f};
    std::vector<float> outputData(8, 0.0f);

    // 创建 tensor
    auto input1 = aclCreateTensor(
        shape.data(), shape.size(), ACL_FLOAT16,
        nullptr, 0, ACL_FORMAT_ND,
        shape.data(), shape.size(), nullptr);
    CHECK_RET(input1 != nullptr, "aclCreateTensor input1 failed");

    auto input2 = aclCreateTensor(
        shape.data(), shape.size(), ACL_FLOAT16,
        nullptr, 0, ACL_FORMAT_ND,
        shape.data(), shape.size(), nullptr);
    CHECK_RET(input2 != nullptr, "aclCreateTensor input2 failed");

    auto output = aclCreateTensor(
        shape.data(), shape.size(), ACL_FLOAT16,
        nullptr, 0, ACL_FORMAT_ND,
        shape.data(), shape.size(), nullptr);
    CHECK_RET(output != nullptr, "aclCreateTensor output failed");

    // 分配 device 内存并拷贝数据
    auto input1Device = aclrtMalloc(8 * 2, ACL_MEM_MALLOC_HUGE_FIRST);
    auto input2Device = aclrtMalloc(8 * 2, ACL_MEM_MALLOC_HUGE_FIRST);
    auto outputDevice = aclrtMalloc(8 * 2, ACL_MEM_MALLOC_HUGE_FIRST);

    // 转换为 half (fp16) 简单处理：使用 float 转 half 的近似
    std::vector<uint16_t> input1Half(8);
    std::vector<uint16_t> input2Half(8);
    for (int i = 0; i < 8; i++) {
        // 简单的 float -> half 转换 (使用内置转换或截断)
        // 这里为了示例直接使用 float 类型的数据
        input1Half[i] = static_cast<uint16_t>(input1Data[i] * 1.0f);
        input2Half[i] = static_cast<uint16_t>(input2Data[i] * 1.0f);
    }

    aclrtMemcpy(input1Device, 8 * 2, input1Half.data(), 8 * 2, ACL_MEMCPY_HOST_TO_DEVICE);
    aclrtMemcpy(input2Device, 8 * 2, input2Half.data(), 8 * 2, ACL_MEMCPY_HOST_TO_DEVICE);

    aclrtMemcpy(outputDevice, 8 * 2, outputData.data(), 8 * 2, ACL_MEMCPY_HOST_TO_DEVICE);

    // 绑定 tensor 数据
    aclSetTensorData(input1, input1Device, 8 * 2);
    aclSetTensorData(input2, input2Device, 8 * 2);
    aclSetTensorData(output, outputDevice, 8 * 2);

    // 3. 两段式调用
    uint64_t workspaceSize = 0;
    aclOpExecutor* executor = nullptr;

    // 第一段：获取 workspace 大小
    ret = aclnnAddCustomGetWorkspaceSize(input1, input2, output,
                                        &workspaceSize, &executor);
    CHECK_RET(ret == ACLNN_SUCCESS, "aclnnAddCustomGetWorkspaceSize failed");

    // 分配 workspace
    void* workspaceAddr = nullptr;
    if (workspaceSize > 0) {
        ret = aclrtMalloc(&workspaceAddr, workspaceSize, ACL_MEM_MALLOC_HUGE_FIRST);
        CHECK_RET(ret == ACL_SUCCESS, "aclrtMalloc workspace failed");
    }

    // 第二段：执行计算
    ret = aclnnAddCustom(workspaceAddr, workspaceSize, executor, stream);
    CHECK_RET(ret == ACLNN_SUCCESS, "aclnnAddCustom failed");

    // 等待执行完成
    ret = aclrtSynchronizeStream(stream);
    CHECK_RET(ret == ACL_SUCCESS, "aclrtSynchronizeStream failed");

    // 4. 取回结果
    aclrtMemcpy(outputData.data(), 8 * 2, outputDevice, 8 * 2, ACL_MEMCPY_DEVICE_TO_HOST);

    // 5. 打印结果
    std::cout << "AddCustom example result:" << std::endl;
    for (int i = 0; i < 8; i++) {
        std::cout << "  output[" << i << "] = " << outputData[i] << std::endl;
    }

    // 6. 清理
    aclrtFree(input1Device);
    aclrtFree(input2Device);
    aclrtFree(outputDevice);
    aclDestroyTensor(input1);
    aclDestroyTensor(input2);
    aclDestroyTensor(output);
    if (workspaceAddr) {
        aclrtFree(workspaceAddr);
    }
    aclrtDestroyStream(stream);
    aclrtDestroyContext(context);
    aclrtResetDevice(deviceId);
    aclFinalize();

    std::cout << "AddCustom example completed successfully!" << std::endl;
    return 0;
}
