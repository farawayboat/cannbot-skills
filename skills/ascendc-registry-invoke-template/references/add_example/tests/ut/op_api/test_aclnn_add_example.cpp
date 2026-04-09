/**
 * Copyright (c) 2026 Huawei Technologies Co., Ltd.
 * This program is free software, you can redistribute it and/or modify it under the terms and conditions of
 * CANN Open Software License Agreement Version 2.0 (the "License").
 * Please refer to the License for details. You may not use this file except in compliance with the License.
 * THIS SOFTWARE IS PROVIDED ON AN "AS IS" BASIS, WITHOUT WARRANTIES OF ANY KIND, EITHER EXPRESS OR IMPLIED,
 * INCLUDING BUT NOT LIMITED TO NON-INFRINGEMENT, MERCHANTABILITY, OR FITNESS FOR A PARTICULAR PURPOSE.
 * See LICENSE in the root of the software repository for the full text of the License.
 */

#include <iostream>
#include <gtest/gtest.h>
#include "opdev/platform.h"
#include "aclnn_add_example.h"
#include "test_utils.h"

using namespace std;
using namespace op;
using namespace op_api_test;

class AclnnAddExampleTest : public testing::Test {
protected:
    void SetUp() override {
        cout << "AclnnAddExampleTest SetUp" << endl;
    }
    
    void TearDown() override {
        cout << "AclnnAddExampleTest TearDown" << endl;
    }
};

// Test: Normal case - GetWorkspaceSize success
TEST_F(AclnnAddExampleTest, GetWorkspaceSizeSuccess) {
    auto x1 = TestTensorFactory::CreateTensor({32, 4, 4, 4}, DataType::DT_FLOAT);
    auto x2 = TestTensorFactory::CreateTensor({32, 4, 4, 4}, DataType::DT_FLOAT);
    auto out = TestTensorFactory::CreateTensor({32, 4, 4, 4}, DataType::DT_FLOAT);
    
    ASSERT_NE(x1, nullptr);
    ASSERT_NE(x2, nullptr);
    ASSERT_NE(out, nullptr);
    
    uint64_t workspaceSize = 0;
    aclOpExecutor* executor = nullptr;
    
    auto ret = aclnnAddExampleGetWorkspaceSize(x1, x2, out, &workspaceSize, &executor);
    
    EXPECT_EQ(ret, ACLNN_SUCCESS);
    EXPECT_NE(executor, nullptr);
    // workspaceSize may be 0 or non-zero depending on implementation
    
    // Cleanup
    TestTensorFactory::DestroyTensor(x1);
    TestTensorFactory::DestroyTensor(x2);
    TestTensorFactory::DestroyTensor(out);
}

// Test: Empty tensor fast return
TEST_F(AclnnAddExampleTest, EmptyTensorFastReturn) {
    auto x1 = TestTensorFactory::CreateEmptyTensor({0, 4, 4, 4}, DataType::DT_FLOAT);
    auto x2 = TestTensorFactory::CreateEmptyTensor({0, 4, 4, 4}, DataType::DT_FLOAT);
    auto out = TestTensorFactory::CreateEmptyTensor({0, 4, 4, 4}, DataType::DT_FLOAT);
    
    if (x1 == nullptr || x2 == nullptr || out == nullptr) {
        GTEST_SKIP() << "Empty tensor creation not supported in test environment";
    }
    
    uint64_t workspaceSize = 0;
    aclOpExecutor* executor = nullptr;
    
    auto ret = aclnnAddExampleGetWorkspaceSize(x1, x2, out, &workspaceSize, &executor);
    
    EXPECT_EQ(ret, ACLNN_SUCCESS);
    EXPECT_EQ(workspaceSize, 0);  // Empty tensor should return workspaceSize = 0
    
    // Cleanup
    TestTensorFactory::DestroyTensor(x1);
    TestTensorFactory::DestroyTensor(x2);
    TestTensorFactory::DestroyTensor(out);
}

// Test: Parameter validation - nullptr x1
TEST_F(AclnnAddExampleTest, NullptrX1Failure) {
    auto x2 = TestTensorFactory::CreateTensor({32, 4, 4, 4}, DataType::DT_FLOAT);
    auto out = TestTensorFactory::CreateTensor({32, 4, 4, 4}, DataType::DT_FLOAT);
    
    ASSERT_NE(x2, nullptr);
    ASSERT_NE(out, nullptr);
    
    uint64_t workspaceSize = 0;
    aclOpExecutor* executor = nullptr;
    
    auto ret = aclnnAddExampleGetWorkspaceSize(nullptr, x2, out, &workspaceSize, &executor);
    
    EXPECT_EQ(ret, ACLNN_ERR_PARAM_NULLPTR);
    
    // Cleanup
    TestTensorFactory::DestroyTensor(x2);
    TestTensorFactory::DestroyTensor(out);
}

// Test: Parameter validation - nullptr x2
TEST_F(AclnnAddExampleTest, NullptrX2Failure) {
    auto x1 = TestTensorFactory::CreateTensor({32, 4, 4, 4}, DataType::DT_FLOAT);
    auto out = TestTensorFactory::CreateTensor({32, 4, 4, 4}, DataType::DT_FLOAT);
    
    ASSERT_NE(x1, nullptr);
    ASSERT_NE(out, nullptr);
    
    uint64_t workspaceSize = 0;
    aclOpExecutor* executor = nullptr;
    
    auto ret = aclnnAddExampleGetWorkspaceSize(x1, nullptr, out, &workspaceSize, &executor);
    
    EXPECT_EQ(ret, ACLNN_ERR_PARAM_NULLPTR);
    
    // Cleanup
    TestTensorFactory::DestroyTensor(x1);
    TestTensorFactory::DestroyTensor(out);
}

// Test: Parameter validation - nullptr out
TEST_F(AclnnAddExampleTest, NullptrOutFailure) {
    auto x1 = TestTensorFactory::CreateTensor({32, 4, 4, 4}, DataType::DT_FLOAT);
    auto x2 = TestTensorFactory::CreateTensor({32, 4, 4, 4}, DataType::DT_FLOAT);
    
    ASSERT_NE(x1, nullptr);
    ASSERT_NE(x2, nullptr);
    
    uint64_t workspaceSize = 0;
    aclOpExecutor* executor = nullptr;
    
    auto ret = aclnnAddExampleGetWorkspaceSize(x1, x2, nullptr, &workspaceSize, &executor);
    
    EXPECT_EQ(ret, ACLNN_ERR_PARAM_NULLPTR);
    
    // Cleanup
    TestTensorFactory::DestroyTensor(x1);
    TestTensorFactory::DestroyTensor(x2);
}

// Test: Dtype consistency check
TEST_F(AclnnAddExampleTest, DtypeMismatchFailure) {
    auto x1 = TestTensorFactory::CreateTensor({32, 4, 4, 4}, DataType::DT_FLOAT);
    auto x2 = TestTensorFactory::CreateTensor({32, 4, 4, 4}, DataType::DT_INT32);  // Different dtype
    auto out = TestTensorFactory::CreateTensor({32, 4, 4, 4}, DataType::DT_FLOAT);
    
    ASSERT_NE(x1, nullptr);
    ASSERT_NE(x2, nullptr);
    ASSERT_NE(out, nullptr);
    
    uint64_t workspaceSize = 0;
    aclOpExecutor* executor = nullptr;
    
    auto ret = aclnnAddExampleGetWorkspaceSize(x1, x2, out, &workspaceSize, &executor);
    
    EXPECT_EQ(ret, ACLNN_ERR_PARAM_INVALID);
    
    // Cleanup
    TestTensorFactory::DestroyTensor(x1);
    TestTensorFactory::DestroyTensor(x2);
    TestTensorFactory::DestroyTensor(out);
}

TEST_F(AclnnAddExampleTest, OutputDtypeMismatchFailure) {
    auto x1 = TestTensorFactory::CreateTensor({32, 4, 4, 4}, DataType::DT_FLOAT);
    auto x2 = TestTensorFactory::CreateTensor({32, 4, 4, 4}, DataType::DT_FLOAT);
    auto out = TestTensorFactory::CreateTensor({32, 4, 4, 4}, DataType::DT_INT32);  // Different dtype
    
    ASSERT_NE(x1, nullptr);
    ASSERT_NE(x2, nullptr);
    ASSERT_NE(out, nullptr);
    
    uint64_t workspaceSize = 0;
    aclOpExecutor* executor = nullptr;
    
    auto ret = aclnnAddExampleGetWorkspaceSize(x1, x2, out, &workspaceSize, &executor);
    
    EXPECT_EQ(ret, ACLNN_ERR_PARAM_INVALID);
    
    // Cleanup
    TestTensorFactory::DestroyTensor(x1);
    TestTensorFactory::DestroyTensor(x2);
    TestTensorFactory::DestroyTensor(out);
}

// Test: Shape dimension check (max 8 dimensions)
TEST_F(AclnnAddExampleTest, MaxDimCheckSuccess) {
    // 8 dimensions (should succeed)
    auto x1 = TestTensorFactory::CreateTensor({2, 2, 2, 2, 2, 2, 2, 2}, DataType::DT_FLOAT);
    auto x2 = TestTensorFactory::CreateTensor({2, 2, 2, 2, 2, 2, 2, 2}, DataType::DT_FLOAT);
    auto out = TestTensorFactory::CreateTensor({2, 2, 2, 2, 2, 2, 2, 2}, DataType::DT_FLOAT);
    
    ASSERT_NE(x1, nullptr);
    ASSERT_NE(x2, nullptr);
    ASSERT_NE(out, nullptr);
    
    uint64_t workspaceSize = 0;
    aclOpExecutor* executor = nullptr;
    
    auto ret = aclnnAddExampleGetWorkspaceSize(x1, x2, out, &workspaceSize, &executor);
    
    EXPECT_EQ(ret, ACLNN_SUCCESS);
    
    // Cleanup
    TestTensorFactory::DestroyTensor(x1);
    TestTensorFactory::DestroyTensor(x2);
    TestTensorFactory::DestroyTensor(out);
}

TEST_F(AclnnAddExampleTest, ExceedMaxDimFailure) {
    // 9 dimensions (should fail)
    auto x1 = TestTensorFactory::CreateTensor({2, 2, 2, 2, 2, 2, 2, 2, 2}, DataType::DT_FLOAT);
    auto x2 = TestTensorFactory::CreateTensor({2, 2, 2, 2, 2, 2, 2, 2, 2}, DataType::DT_FLOAT);
    auto out = TestTensorFactory::CreateTensor({2, 2, 2, 2, 2, 2, 2, 2, 2}, DataType::DT_FLOAT);
    
    if (x1 == nullptr || x2 == nullptr || out == nullptr) {
        GTEST_SKIP() << "9D tensor creation not supported in test environment";
    }
    
    uint64_t workspaceSize = 0;
    aclOpExecutor* executor = nullptr;
    
    auto ret = aclnnAddExampleGetWorkspaceSize(x1, x2, out, &workspaceSize, &executor);
    
    EXPECT_EQ(ret, ACLNN_ERR_PARAM_INVALID);
    
    // Cleanup
    TestTensorFactory::DestroyTensor(x1);
    TestTensorFactory::DestroyTensor(x2);
    TestTensorFactory::DestroyTensor(out);
}

// Test: Broadcast scenario
TEST_F(AclnnAddExampleTest, BroadcastSuccess) {
    auto x1 = TestTensorFactory::CreateTensor({32, 1, 4, 4}, DataType::DT_FLOAT);
    auto x2 = TestTensorFactory::CreateTensor({1, 4, 4, 4}, DataType::DT_FLOAT);
    auto out = TestTensorFactory::CreateTensor({32, 4, 4, 4}, DataType::DT_FLOAT);
    
    ASSERT_NE(x1, nullptr);
    ASSERT_NE(x2, nullptr);
    ASSERT_NE(out, nullptr);
    
    uint64_t workspaceSize = 0;
    aclOpExecutor* executor = nullptr;
    
    auto ret = aclnnAddExampleGetWorkspaceSize(x1, x2, out, &workspaceSize, &executor);
    
    EXPECT_EQ(ret, ACLNN_SUCCESS);
    
    // Cleanup
    TestTensorFactory::DestroyTensor(x1);
    TestTensorFactory::DestroyTensor(x2);
    TestTensorFactory::DestroyTensor(out);
}

// Test: Different dtypes - DT_INT32
TEST_F(AclnnAddExampleTest, Int32DtypeSuccess) {
    auto x1 = TestTensorFactory::CreateTensor({32, 4, 4, 4}, DataType::DT_INT32);
    auto x2 = TestTensorFactory::CreateTensor({32, 4, 4, 4}, DataType::DT_INT32);
    auto out = TestTensorFactory::CreateTensor({32, 4, 4, 4}, DataType::DT_INT32);
    
    ASSERT_NE(x1, nullptr);
    ASSERT_NE(x2, nullptr);
    ASSERT_NE(out, nullptr);
    
    uint64_t workspaceSize = 0;
    aclOpExecutor* executor = nullptr;
    
    auto ret = aclnnAddExampleGetWorkspaceSize(x1, x2, out, &workspaceSize, &executor);
    
    EXPECT_EQ(ret, ACLNN_SUCCESS);
    
    // Cleanup
    TestTensorFactory::DestroyTensor(x1);
    TestTensorFactory::DestroyTensor(x2);
    TestTensorFactory::DestroyTensor(out);
}

// Test: Different dtypes - DT_FLOAT16 (910B only)
TEST_F(AclnnAddExampleTest, Float16DtypeSuccess) {
    auto npuArch = GetCurrentPlatformInfo().GetCurNpuArch();
    if (npuArch != NpuArch::DAV_2201) {
        GTEST_SKIP() << "DT_FLOAT16 only supported on Ascend910B";
    }
    
    auto x1 = TestTensorFactory::CreateTensor({32, 4, 4, 4}, DataType::DT_FLOAT16);
    auto x2 = TestTensorFactory::CreateTensor({32, 4, 4, 4}, DataType::DT_FLOAT16);
    auto out = TestTensorFactory::CreateTensor({32, 4, 4, 4}, DataType::DT_FLOAT16);
    
    ASSERT_NE(x1, nullptr);
    ASSERT_NE(x2, nullptr);
    ASSERT_NE(out, nullptr);
    
    uint64_t workspaceSize = 0;
    aclOpExecutor* executor = nullptr;
    
    auto ret = aclnnAddExampleGetWorkspaceSize(x1, x2, out, &workspaceSize, &executor);
    
    EXPECT_EQ(ret, ACLNN_SUCCESS);
    
    // Cleanup
    TestTensorFactory::DestroyTensor(x1);
    TestTensorFactory::DestroyTensor(x2);
    TestTensorFactory::DestroyTensor(out);
}

// Note: Testing aclnnAddExample() execution requires a real NPU device or runtime mock.
// For unit testing, we typically only test GetWorkspaceSize and parameter validation.
// Execution tests should be part of ST (System Test) or integration tests.
