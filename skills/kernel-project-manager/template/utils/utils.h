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
 * \file utils.h
 * \brief Utility functions for matmul operator
 */

#ifndef UTILS_H
#define UTILS_H

#include <cstdint>
#include <vector>
#include <random>
#include <cmath>
#include <string>
#include <fstream>
#include <iostream>
#include <memory>
#include <stdexcept>
#include <cstring>
#include <cstdlib>
#include "acl/acl.h"

namespace tool {

template <typename T>
void FillRandomData(std::vector<T>& data, T min, T max);

template <typename T>
void ComputeGolden(
    int m, int k, int n, std::vector<T>& hostInput, std::vector<T>& hostWeight, std::vector<T>& goldenOutput);

template <typename T>
std::vector<uint64_t> Compare(std::vector<T>& hostOutput, std::vector<T>& goldenOutput);

} 


template <typename T>
void tool::FillRandomData(std::vector<T>& data, T min, T max)
{
    std::random_device rd;
    std::mt19937 gen(rd());
    if constexpr (std::is_integral<T>::value) {
        std::uniform_int_distribution<T> dist(min, max);
        for (auto& elem : data)
            elem = dist(gen);
    } else if constexpr (std::is_floating_point<T>::value) {
        std::uniform_real_distribution<T> dist(min, max);
        for (auto& elem : data)
            elem = dist(gen);
    }
}

template <typename T>
void tool::ComputeGolden(
    int m, int k, int n, std::vector<T>& hostInput, std::vector<T>& hostWeight, std::vector<T>& goldenOutput)
{
    for (uint32_t row = 0; row < m; ++row) {
        for (uint32_t col = 0; col < n; ++col) {
            size_t offsetGolden = row * n + col;
            T sum = 0;
            for (uint32_t iter = 0; iter < k; ++iter) {
                size_t offsetInput = row * k + iter;
                size_t offsetWeight = iter * n + col;
                sum += hostInput[offsetInput] * hostWeight[offsetWeight];
            }
            goldenOutput[offsetGolden] = sum;
        }
    }
}

template <typename T>
std::vector<uint64_t> tool::Compare(std::vector<T>& hostOutput, std::vector<T>& goldenOutput)
{
    std::vector<uint64_t> errorIndices;
    const float rtol = 1.0f / 256;
    for (uint64_t i = 0; i < hostOutput.size(); ++i) {
        T actualValue = hostOutput[i];
        T expectValue = goldenOutput[i];
        T diff = std::fabs(actualValue - expectValue);
        if (diff > rtol * std::max(1.0f, std::fabs(expectValue))) {
            errorIndices.push_back(i);
        }
    }
    return errorIndices;
}

namespace acl_utils {

struct AclDeleter {
    void operator()(void* ptr) const {
        if (ptr) {
            aclrtFree(ptr);
        }
    }
};

struct StreamDeleter {
    void operator()(void* stream) const {
        if (stream) {
            aclrtDestroyStream(static_cast<aclrtStream>(stream));
        }
    }
};

using DevicePtr = std::unique_ptr<void, AclDeleter>;
using StreamPtr = std::unique_ptr<void, StreamDeleter>;

inline DevicePtr mallocDeviceData(size_t size, const void* hostPtr) {
    void* devicePtr = nullptr;
    auto ret = aclrtMalloc(&devicePtr, size, ACL_MEM_MALLOC_HUGE_FIRST);
    if (ret != ACL_SUCCESS || devicePtr == nullptr) {
        throw std::runtime_error("aclrtMalloc failed: error code " + std::to_string(ret));
    }
    
    ret = aclrtMemcpy(devicePtr, size, hostPtr, size, ACL_MEMCPY_HOST_TO_DEVICE);
    if (ret != ACL_SUCCESS) {
        throw std::runtime_error("aclrtMemcpy to device failed: error code " + std::to_string(ret));
    }
    
    return DevicePtr(devicePtr);
}

inline StreamPtr createStream() {
    aclrtStream stream = nullptr;
    auto ret = aclrtCreateStream(&stream);
    if (ret != ACL_SUCCESS || stream == nullptr) {
        throw std::runtime_error("aclrtCreateStream failed: error code " + std::to_string(ret));
    }
    return StreamPtr(stream);
}

inline std::string GetFilePath(const std::string& filename) {
    const char* dataDir = std::getenv("MATMUL_DATA_DIR");
    if (dataDir != nullptr && strlen(dataDir) > 0) {
        std::string path(dataDir);
        if (path.back() != '/') {
            path += '/';
        }
        return path + filename;
    }
    return filename;
}

inline bool LoadBinFile(const std::string& filename, std::vector<float>& data, size_t expectedSize) {
    std::ifstream file(filename, std::ios::binary);
    if (!file.is_open()) {
        std::cerr << "Failed to open file: " << filename << std::endl;
        return false;
    }
    
    file.seekg(0, std::ios::end);
    size_t fileSize = file.tellg();
    file.seekg(0, std::ios::beg);
    
    if (fileSize != expectedSize * sizeof(float)) {
        std::cerr << "File size mismatch for " << filename << std::endl;
        std::cerr << "Expected: " << expectedSize * sizeof(float) << " bytes" << std::endl;
        std::cerr << "Actual: " << fileSize << " bytes" << std::endl;
        return false;
    }
    
    data.resize(expectedSize);
    file.read(reinterpret_cast<char*>(data.data()), fileSize);
    
    if (!file) {
        std::cerr << "Failed to read file: " << filename << std::endl;
        return false;
    }
    
    file.close();
    return true;
}

inline bool SaveBinFile(const std::string& filename, const std::vector<float>& data) {
    std::ofstream file(filename, std::ios::binary);
    if (!file.is_open()) {
        std::cerr << "Failed to create file: " << filename << std::endl;
        return false;
    }
    
    size_t dataSize = data.size() * sizeof(float);
    file.write(reinterpret_cast<const char*>(data.data()), dataSize);
    
    if (!file) {
        std::cerr << "Failed to write file: " << filename << std::endl;
        return false;
    }
    
    file.close();
    return true;
}

}

#endif 
