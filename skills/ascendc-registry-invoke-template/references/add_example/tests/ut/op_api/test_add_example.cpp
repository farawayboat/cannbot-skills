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
#include "opdev/make_op_executor.h"
#include "opdev/platform.h"
#include "add_example.h"
#include "test_utils.h"

using namespace std;
using namespace op;
using namespace op_api_test;

class AddExampleL0Test : public testing::Test {
protected:
    void SetUp() override {
        cout << "AddExampleL0Test SetUp" << endl;
    }
    
    void TearDown() override {
        cout << "AddExampleL0Test TearDown" << endl;
    }
};

// Test: Normal case - same shape
TEST_F(AddExampleL0Test, SameShapeSuccess) {
    auto executor = gert::ExecutorFactory::Create();
    ASSERT_NE(executor, nullptr);
    
    auto x1 = TestTensorFactory::CreateTensor({32, 4, 4, 4}, DataType::DT_FLOAT);
    auto x2 = TestTensorFactory::CreateTensor({32, 4, 4, 4}, DataType::DT_FLOAT);
    
    ASSERT_NE(x1, nullptr);
    ASSERT_NE(x2, nullptr);
    
    auto result = l0op::AddExample(x1, x2, executor.get());
    
    EXPECT_NE(result, nullptr);
    EXPECT_EQ(result->GetViewShape().GetDimNum(), 4);
    EXPECT_EQ(result->GetViewShape().GetDim(0), 32);
    EXPECT_EQ(result->GetViewShape().GetDim(1), 4);
    EXPECT_EQ(result->GetDataType(), DataType::DT_FLOAT);
    
    // Cleanup
    TestTensorFactory::DestroyTensor(x1);
    TestTensorFactory::DestroyTensor(x2);
}

// Test: Normal case - broadcast (1:N)
TEST_F(AddExampleL0Test, Broadcast1ToNSuccess) {
    auto executor = gert::ExecutorFactory::Create();
    ASSERT_NE(executor, nullptr);
    
    auto x1 = TestTensorFactory::CreateTensor({1, 4, 4, 4}, DataType::DT_FLOAT);
    auto x2 = TestTensorFactory::CreateTensor({32, 4, 4, 4}, DataType::DT_FLOAT);
    
    ASSERT_NE(x1, nullptr);
    ASSERT_NE(x2, nullptr);
    
    auto result = l0op::AddExample(x1, x2, executor.get());
    
    EXPECT_NE(result, nullptr);
    EXPECT_EQ(result->GetViewShape().GetDim(0), 32);  // Should broadcast to 32
    
    // Cleanup
    TestTensorFactory::DestroyTensor(x1);
    TestTensorFactory::DestroyTensor(x2);
}

// Test: Normal case - broadcast (N:M)
TEST_F(AddExampleL0Test, BroadcastNToMSuccess) {
    auto executor = gert::ExecutorFactory::Create();
    ASSERT_NE(executor, nullptr);
    
    auto x1 = TestTensorFactory::CreateTensor({32, 1, 4, 4}, DataType::DT_FLOAT);
    auto x2 = TestTensorFactory::CreateTensor({1, 4, 4, 4}, DataType::DT_FLOAT);
    
    ASSERT_NE(x1, nullptr);
    ASSERT_NE(x2, nullptr);
    
    auto result = l0op::AddExample(x1, x2, executor.get());
    
    EXPECT_NE(result, nullptr);
    
    // Cleanup
    TestTensorFactory::DestroyTensor(x1);
    TestTensorFactory::DestroyTensor(x2);
}

// Test: Different dtypes - DT_INT32
TEST_F(AddExampleL0Test, Int32DtypeSuccess) {
    auto executor = gert::ExecutorFactory::Create();
    ASSERT_NE(executor, nullptr);
    
    auto x1 = TestTensorFactory::CreateTensor({32, 4, 4, 4}, DataType::DT_INT32);
    auto x2 = TestTensorFactory::CreateTensor({32, 4, 4, 4}, DataType::DT_INT32);
    
    ASSERT_NE(x1, nullptr);
    ASSERT_NE(x2, nullptr);
    
    auto result = l0op::AddExample(x1, x2, executor.get());
    
    EXPECT_NE(result, nullptr);
    EXPECT_EQ(result->GetDataType(), DataType::DT_INT32);
    
    // Cleanup
    TestTensorFactory::DestroyTensor(x1);
    TestTensorFactory::DestroyTensor(x2);
}

// Test: Different dtypes - DT_FLOAT16 (910B only)
TEST_F(AddExampleL0Test, Float16DtypeSuccess) {
    auto executor = gert::ExecutorFactory::Create();
    ASSERT_NE(executor, nullptr);
    
    // Check if current platform supports DT_FLOAT16
    auto npuArch = GetCurrentPlatformInfo().GetCurNpuArch();
    if (npuArch != NpuArch::DAV_2201) {
        GTEST_SKIP() << "DT_FLOAT16 only supported on Ascend910B";
    }
    
    auto x1 = TestTensorFactory::CreateTensor({32, 4, 4, 4}, DataType::DT_FLOAT16);
    auto x2 = TestTensorFactory::CreateTensor({32, 4, 4, 4}, DataType::DT_FLOAT16);
    
    ASSERT_NE(x1, nullptr);
    ASSERT_NE(x2, nullptr);
    
    auto result = l0op::AddExample(x1, x2, executor.get());
    
    EXPECT_NE(result, nullptr);
    EXPECT_EQ(result->GetDataType(), DataType::DT_FLOAT16);
    
    // Cleanup
    TestTensorFactory::DestroyTensor(x1);
    TestTensorFactory::DestroyTensor(x2);
}

// Test: Empty tensor
TEST_F(AddExampleL0Test, EmptyTensorSuccess) {
    auto executor = gert::ExecutorFactory::Create();
    ASSERT_NE(executor, nullptr);
    
    // Create empty tensor (shape with 0)
    auto x1 = TestTensorFactory::CreateEmptyTensor({0, 4, 4, 4}, DataType::DT_FLOAT);
    auto x2 = TestTensorFactory::CreateEmptyTensor({0, 4, 4, 4}, DataType::DT_FLOAT);
    
    if (x1 == nullptr || x2 == nullptr) {
        // Empty tensor creation might not be supported in test environment
        GTEST_SKIP() << "Empty tensor creation not supported in test environment";
    }
    
    auto result = l0op::AddExample(x1, x2, executor.get());
    
    // Empty tensors should return a valid result with empty shape
    EXPECT_NE(result, nullptr);
    EXPECT_EQ(result->GetViewShape().GetDim(0), 0);
    
    // Cleanup
    TestTensorFactory::DestroyTensor(x1);
    TestTensorFactory::DestroyTensor(x2);
}

// Test: Error case - nullptr parameters
// Note: These tests use EXPECT_DEATH_IF_SUPPORTED which may not work in all environments.
// If GTEST_HAS_DEATH_TEST is not defined, these tests will be skipped.
#if GTEST_HAS_DEATH_TEST
TEST_F(AddExampleL0Test, NullptrX1Failure) {
    auto executor = gert::ExecutorFactory::Create();
    ASSERT_NE(executor, nullptr);
    
    auto x2 = TestTensorFactory::CreateTensor({32, 4, 4, 4}, DataType::DT_FLOAT);
    ASSERT_NE(x2, nullptr);
    
    // Should handle nullptr gracefully (will crash or return nullptr)
    // This test verifies defensive programming
    EXPECT_DEATH(l0op::AddExample(nullptr, x2, executor.get()), ".*");
    
    // Cleanup
    TestTensorFactory::DestroyTensor(x2);
}

TEST_F(AddExampleL0Test, NullptrX2Failure) {
    auto executor = gert::ExecutorFactory::Create();
    ASSERT_NE(executor, nullptr);
    
    auto x1 = TestTensorFactory::CreateTensor({32, 4, 4, 4}, DataType::DT_FLOAT);
    ASSERT_NE(x1, nullptr);
    
    // Should handle nullptr gracefully
    EXPECT_DEATH(l0op::AddExample(x1, nullptr, executor.get()), ".*");
    
    // Cleanup
    TestTensorFactory::DestroyTensor(x1);
}

TEST_F(AddExampleL0Test, NullptrExecutorFailure) {
    auto x1 = TestTensorFactory::CreateTensor({32, 4, 4, 4}, DataType::DT_FLOAT);
    auto x2 = TestTensorFactory::CreateTensor({32, 4, 4, 4}, DataType::DT_FLOAT);
    
    ASSERT_NE(x1, nullptr);
    ASSERT_NE(x2, nullptr);
    
    // Should handle nullptr executor gracefully
    EXPECT_DEATH(l0op::AddExample(x1, x2, nullptr), ".*");
    
    // Cleanup
    TestTensorFactory::DestroyTensor(x1);
    TestTensorFactory::DestroyTensor(x2);
}
#else
// Skip death tests if not supported
TEST_F(AddExampleL0Test, NullptrTestsSkipped) {
    GTEST_SKIP() << "Death tests not supported in this environment";
}
#endif

// Test: Invalid broadcast (cannot broadcast)
TEST_F(AddExampleL0Test, InvalidBroadcastFailure) {
    auto executor = gert::ExecutorFactory::Create();
    ASSERT_NE(executor, nullptr);
    
    // These shapes cannot be broadcast together
    auto x1 = TestTensorFactory::CreateTensor({32, 4, 4, 4}, DataType::DT_FLOAT);
    auto x2 = TestTensorFactory::CreateTensor({16, 8, 4, 4}, DataType::DT_FLOAT);
    
    ASSERT_NE(x1, nullptr);
    ASSERT_NE(x2, nullptr);
    
    // Should return nullptr due to broadcast failure
    auto result = l0op::AddExample(x1, x2, executor.get());
    EXPECT_EQ(result, nullptr);
    
    // Cleanup
    TestTensorFactory::DestroyTensor(x1);
    TestTensorFactory::DestroyTensor(x2);
}
