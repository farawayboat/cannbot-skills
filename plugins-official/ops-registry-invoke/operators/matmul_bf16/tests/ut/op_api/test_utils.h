/**
 * Copyright (c) 2026 Huawei Technologies Co., Ltd.
 * This program is free software; you can redistribute it and/or modify it under the terms and conditions of
 * CANN Open Software License Agreement Version 2.0 (the "License").
 * Please refer to the License for details. You may not use this file except in compliance with the License.
 * THIS SOFTWARE IS PROVIDED ON AN "AS IS" BASIS, WITHOUT WARRANTIES OF ANY KIND, EITHER EXPRESS OR IMPLIED,
 * INCLUDING BUT NOT LIMITED TO NON-INFRINGEMENT, MERCHANTABILITY, OR FITNESS FOR A PARTICULAR PURPOSE.
 * See LICENSE in the root of the software repository for the full text of the License.
 */

/**
 * @file test_utils.h
 * @brief op_api 测试辅助工具 (matmul_bf16 专用)
 *
 * @note
 *   - ABI 兼容性：使用 _GLIBCXX_USE_CXX11_ABI=0
 *   - matmul_bf16 仅支持 DT_BF16
 *   - 平台依赖：Ascend950 (DAV_3510)
 */

#ifndef OP_API_TEST_UTILS_H_
#define OP_API_TEST_UTILS_H_

#include <vector>
#include <cstring>
#include <map>
#include <mutex>
#include "opdev/common_types.h"
#include "opdev/data_type_utils.h"

namespace op_api_test {

class TestTensorFactory {
public:
    static aclTensor* CreateTensor(const std::vector<int64_t>& shape,
                                   op::DataType dtype,
                                   void* tensorData = nullptr) {
        std::vector<int64_t> strides(shape.size());
        int64_t stride = 1;
        for (int i = shape.size() - 1; i >= 0; --i) {
            strides[i] = stride;
            stride *= shape[i];
        }
        
        void* data = tensorData;
        bool ownsMemory = false;
        if (data == nullptr) {
            size_t totalElements = 1;
            for (auto dim : shape) {
                totalElements *= dim;
            }
            size_t dataSize = totalElements * GetDataTypeSize(dtype);
            data = new uint8_t[dataSize]();
            ownsMemory = true;
        }
        
        aclDataType aclDtype = ConvertDataType(dtype);
        
        aclTensor* tensor = aclCreateTensor(
            shape.data(),
            shape.size(),
            aclDtype,
            strides.data(),
            0,
            ACL_FORMAT_ND,
            nullptr,
            0,
            data
        );
        
        if (ownsMemory) {
            if (tensor != nullptr) {
                std::lock_guard<std::mutex> lock(g_tensorDataMutex);
                g_tensorDataMap[tensor] = data;
            } else {
                delete[] static_cast<uint8_t*>(data);
            }
        }
        
        return tensor;
    }
    
    static aclTensor* CreateEmptyTensor(const std::vector<int64_t>& shape,
                                       op::DataType dtype) {
        std::vector<int64_t> strides(shape.size(), 0);
        aclDataType aclDtype = ConvertDataType(dtype);
        
        aclTensor* tensor = aclCreateTensor(
            shape.data(),
            shape.size(),
            aclDtype,
            strides.data(),
            0,
            ACL_FORMAT_ND,
            nullptr,
            0,
            nullptr
        );
        
        return tensor;
    }
    
    static void DestroyTensor(aclTensor* tensor) {
        if (tensor != nullptr) {
            {
                std::lock_guard<std::mutex> lock(g_tensorDataMutex);
                auto it = g_tensorDataMap.find(tensor);
                if (it != g_tensorDataMap.end()) {
                    delete[] static_cast<uint8_t*>(it->second);
                    g_tensorDataMap.erase(it);
                }
            }
            aclDestroyTensor(tensor);
        }
    }

private:
    static std::map<aclTensor*, void*> g_tensorDataMap;
    static std::mutex g_tensorDataMutex;

    static aclDataType ConvertDataType(op::DataType dtype) {
        switch (dtype) {
            case op::DataType::DT_FLOAT:
                return ACL_FLOAT;
            case op::DataType::DT_FLOAT16:
                return ACL_FLOAT16;
            case op::DataType::DT_BF16:
                return ACL_BF16;
            case op::DataType::DT_INT32:
                return ACL_INT32;
            case op::DataType::DT_INT64:
                return ACL_INT64;
            case op::DataType::DT_INT8:
                return ACL_INT8;
            case op::DataType::DT_UINT8:
                return ACL_UINT8;
            case op::DataType::DT_BOOL:
                return ACL_BOOL;
            default:
                return ACL_DT_UNDEFINED;
        }
    }
    
    static size_t GetDataTypeSize(op::DataType dtype) {
        switch (dtype) {
            case op::DataType::DT_FLOAT:
                return sizeof(float);
            case op::DataType::DT_FLOAT16:
                return sizeof(int16_t);
            case op::DataType::DT_BF16:
                return sizeof(int16_t);  // BF16 same size as FP16
            case op::DataType::DT_INT32:
                return sizeof(int32_t);
            case op::DataType::DT_INT64:
                return sizeof(int64_t);
            case op::DataType::DT_INT8:
                return sizeof(int8_t);
            case op::DataType::DT_UINT8:
                return sizeof(uint8_t);
            case op::DataType::DT_BOOL:
                return sizeof(bool);
            default:
                return 0;
        }
    }
};

inline std::map<aclTensor*, void*> TestTensorFactory::g_tensorDataMap;
inline std::mutex TestTensorFactory::g_tensorDataMutex;

class TestTensorGuard {
public:
    explicit TestTensorGuard(aclTensor* tensor) : tensor_(tensor) {}
    ~TestTensorGuard() {
        TestTensorFactory::DestroyTensor(tensor_);
    }
    
    aclTensor* Get() const { return tensor_; }
    aclTensor* operator->() const { return tensor_; }
    
private:
    aclTensor* tensor_;
    TestTensorGuard(const TestTensorGuard&) = delete;
    TestTensorGuard& operator=(const TestTensorGuard&) = delete;
};

} // namespace op_api_test

#endif // OP_API_TEST_UTILS_H_