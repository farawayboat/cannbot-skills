/**
 * Copyright (c) 2026 Huawei Technologies Co., Ltd.
 * This program is free software, you can redistribute it and/or modify it under the terms and conditions of
 * CANN Open Software License Agreement Version 2.0 (the "License").
 * Please refer to the License for details. You may not use this file except in compliance with the License.
 * THIS SOFTWARE IS PROVIDED ON AN "AS IS" BASIS, WITHOUT WARRANTIES OF ANY KIND, EITHER EXPRESS OR IMPLIED,
 * INCLUDING BUT NOT LIMITED TO NON-INFRINGEMENT, MERCHANTABILITY, OR FITNESS FOR A PARTICULAR PURPOSE.
 * See LICENSE in the root of the software repository for the full text of the License.
 */

/*!
 * \file main.cpp
 * \brief Main entry point for {{OPS_NAME}} operator
 */

#include <iostream>
#include <vector>
#include <stdexcept>
#include <cstring>
#include <cstdlib>
#include <string>
#include "utils/utils.h"

// Kernel launch 函数声明
int {{OPS_NAME}}KernelLaunch(uint8_t* deviceInput, uint8_t* deviceWeight, uint8_t* deviceOutput, 
                       int m, int k, int n, void* stream);

void printUsage(const std::string& programName)
{
    std::cerr << "Usage: " << programName << " m k n" << std::endl;
    std::cerr << "Args: " << std::endl;
    std::cerr << "  m: row of matrix A" << std::endl;
    std::cerr << "  k: col of matrix A" << std::endl;
    std::cerr << "  n: col of matrix B" << std::endl;
    std::cerr << "Example: " << programName << " 100 50 200" << std::endl;
    std::cerr << "\nNote: This program expects input_0.bin and input_1.bin in current directory" << std::endl;
    std::cerr << "      or in directory specified by {{PROJECT_NAME}}_DATA_DIR environment variable" << std::endl;
    std::cerr << "      Output will be saved to output.bin in same directory" << std::endl;
    std::cerr << "\nExample with environment variable:" << std::endl;
    std::cerr << "  export {{PROJECT_NAME}}_DATA_DIR=/path/to/data" << std::endl;
    std::cerr << "  " << programName << " 100 50 200" << std::endl;
}

void parseArguments(int argc, char* argv[], int& m, int& k, int& n)
{
    if (argc >= 2 && (std::string(argv[1]) == "--help" || std::string(argv[1]) == "-h")) {
        printUsage(argv[0]);
        exit(1);
    }
    if (argc < 4) {
        throw std::invalid_argument("ERROR: Lacks Arguments");
    }
    try {
        m = std::stoi(argv[1]);
        k = std::stoi(argv[2]);
        n = std::stoi(argv[3]);
    } catch (const std::invalid_argument& e) {
        throw std::invalid_argument("ERROR: m k n must be Integer");
    }

    if (m <= 0 || k <= 0 || n <= 0) {
        throw std::invalid_argument("ERROR: m k n must be positive");
    }
}

int main(int argc, char* argv[])
{
    int m, k, n;
    try {
        parseArguments(argc, argv, m, k, n);
    } catch (const std::exception& e) {
        std::cerr << e.what() << std::endl;
        printUsage(argv[0]);
        return 1;
    }

    std::cout << "{{OPS_NAME}} Operator Test" << std::endl;
    std::cout << "Matrix dimensions: A(" << m << "x" << k << ") * B(" << k << "x" << n << ") = C(" << m << "x" << n << ")" << std::endl;

    try {
        // 1. ACL 初始化
        auto ret = aclInit(nullptr);
        if (ret != ACL_SUCCESS) {
            throw std::runtime_error("aclInit failed: error code " + std::to_string(ret));
        }

        // 2. 设置设备
        int deviceId = 0;
        ret = aclrtSetDevice(deviceId);
        if (ret != ACL_SUCCESS) {
            aclFinalize();
            throw std::runtime_error("aclrtSetDevice failed: error code " + std::to_string(ret));
        }

        // 3. 创建 Stream（RAII）
        auto stream = acl_utils::createStream();

        // 4. 加载输入数据
        const char* dataDir = std::getenv("{{PROJECT_NAME}}_DATA_DIR");
        std::cout << "Using data " << (dataDir && strlen(dataDir) > 0 ? 
                  "directory: " : "current directory") << 
                  (dataDir && strlen(dataDir) > 0 ? dataDir : "") << std::endl;

        std::vector<float> hostInput0(m * k);
        std::vector<float> hostInput1(k * n);
        std::vector<float> hostOutput(m * n);

        std::string input0Path = acl_utils::GetFilePath("input_0.bin");
        std::string input1Path = acl_utils::GetFilePath("input_1.bin");
        std::cout << "Loading input_0.bin from: " << input0Path << std::endl;
        std::cout << "Loading input_1.bin from: " << input1Path << std::endl;

        if (!acl_utils::LoadBinFile(input0Path, hostInput0, m * k)) {
            throw std::runtime_error("Failed to load input_0.bin");
        }
        if (!acl_utils::LoadBinFile(input1Path, hostInput1, k * n)) {
            throw std::runtime_error("Failed to load input_1.bin");
        }
        std::cout << "Input data loaded successfully!" << std::endl;

        // 5. 分配设备内存并拷贝数据（RAII）
        auto deviceInput0 = acl_utils::mallocDeviceData(m * k * sizeof(float), hostInput0.data());
        auto deviceInput1 = acl_utils::mallocDeviceData(k * n * sizeof(float), hostInput1.data());
        auto deviceOutput = acl_utils::mallocDeviceData(m * n * sizeof(float), hostOutput.data());

        std::cout << "Running NPU kernel..." << std::endl;

        // 6. 执行 kernel
        ret = {{OPS_NAME}}KernelLaunch(
            reinterpret_cast<uint8_t*>(deviceInput0.get()),
            reinterpret_cast<uint8_t*>(deviceInput1.get()),
            reinterpret_cast<uint8_t*>(deviceOutput.get()),
            m, k, n, stream.get()
        );
        if (ret != 0) {
            throw std::runtime_error("{{OPS_NAME}}KernelLaunch failed: error code " + std::to_string(ret));
        }

        // 7. 同步 stream
        ret = aclrtSynchronizeStream(stream.get());
        if (ret != ACL_SUCCESS) {
            throw std::runtime_error("aclrtSynchronizeStream failed: error code " + std::to_string(ret));
        }

        // 8. 拷贝结果回主机
        ret = aclrtMemcpy(
            hostOutput.data(),
            m * n * sizeof(float),
            deviceOutput.get(),
            m * n * sizeof(float),
            ACL_MEMCPY_DEVICE_TO_HOST
        );
        if (ret != ACL_SUCCESS) {
            throw std::runtime_error("aclrtMemcpy device to host failed: error code " + std::to_string(ret));
        }

        std::cout << "NPU kernel execution completed!" << std::endl;

        // 9. 保存输出
        std::string outputPath = acl_utils::GetFilePath("output.bin");
        std::cout << "Saving output to: " << outputPath << std::endl;
        if (!acl_utils::SaveBinFile(outputPath, hostOutput)) {
            throw std::runtime_error("Failed to save output.bin");
        }

        std::cout << "Output saved successfully!" << std::endl;
        std::cout << "Run 'python scripts/compare.py " << m << "," << k << "," << n 
                  << " output.bin golden.bin' to compare results" << std::endl;

        // 10. 清理（RAII 自动处理 stream 和 device memory）
        aclrtResetDevice(deviceId);
        aclFinalize();

        return 0;

    } catch (const std::exception& e) {
        std::cerr << "Error: " << e.what() << std::endl;
        aclrtResetDevice(0);
        aclFinalize();
        return 1;
    }
}
