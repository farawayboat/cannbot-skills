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
#include <gtest/gtest.h>
#include "opdev/make_op_executor.h"
#include "opdev/platform.h"
#include "quant_matmul_gelu_example.h"
#include "test_utils.h"

using namespace std;
using namespace op;
using namespace op_api_test;

class QuantMatmulGeluExampleL0Test : public testing::Test {
protected:
    void TearDown() override {}
};

#if GTEST_HAS_DEATH_TEST
TEST_F(QuantMatmulGeluExampleL0Test, NullptrX1Failure) {
    auto executor = UniqueExecutor(__func__);
    ASSERT_NE(executor.get(), nullptr);
    
    auto x2 = TestTensorFactory::CreateTensor({256, 256}, DataType::DT_INT8);
    auto scale = TestTensorFactory::CreateTensor({256}, DataType::DT_FLOAT);
    auto pertoken = TestTensorFactory::CreateTensor({256}, DataType::DT_FLOAT);
    auto bias = TestTensorFactory::CreateTensor({256}, DataType::DT_FLOAT);
    ASSERT_NE(x2, nullptr);
    
    EXPECT_DEATH(l0op::QuantMatmulGeluExample(nullptr, x2, scale, pertoken, bias, executor.get()), ".*");
    
    TestTensorFactory::DestroyTensor(x2);
    TestTensorFactory::DestroyTensor(scale);
    TestTensorFactory::DestroyTensor(pertoken);
    TestTensorFactory::DestroyTensor(bias);
}

TEST_F(QuantMatmulGeluExampleL0Test, NullptrX2Failure) {
    auto executor = UniqueExecutor(__func__);
    ASSERT_NE(executor.get(), nullptr);
    
    auto x1 = TestTensorFactory::CreateTensor({256, 256}, DataType::DT_INT8);
    auto scale = TestTensorFactory::CreateTensor({256}, DataType::DT_FLOAT);
    auto pertoken = TestTensorFactory::CreateTensor({256}, DataType::DT_FLOAT);
    auto bias = TestTensorFactory::CreateTensor({256}, DataType::DT_FLOAT);
    ASSERT_NE(x1, nullptr);
    
    EXPECT_DEATH(l0op::QuantMatmulGeluExample(x1, nullptr, scale, pertoken, bias, executor.get()), ".*");
    
    TestTensorFactory::DestroyTensor(x1);
    TestTensorFactory::DestroyTensor(scale);
    TestTensorFactory::DestroyTensor(pertoken);
    TestTensorFactory::DestroyTensor(bias);
}

TEST_F(QuantMatmulGeluExampleL0Test, NullptrExecutorFailure) {
    auto x1 = TestTensorFactory::CreateTensor({256, 256}, DataType::DT_INT8);
    auto x2 = TestTensorFactory::CreateTensor({256, 256}, DataType::DT_INT8);
    auto scale = TestTensorFactory::CreateTensor({256}, DataType::DT_FLOAT);
    auto pertoken = TestTensorFactory::CreateTensor({256}, DataType::DT_FLOAT);
    auto bias = TestTensorFactory::CreateTensor({256}, DataType::DT_FLOAT);
    
    ASSERT_NE(x1, nullptr);
    
    EXPECT_DEATH(l0op::QuantMatmulGeluExample(x1, x2, scale, pertoken, bias, nullptr), ".*");
    
    TestTensorFactory::DestroyTensor(x1);
    TestTensorFactory::DestroyTensor(x2);
    TestTensorFactory::DestroyTensor(scale);
    TestTensorFactory::DestroyTensor(pertoken);
    TestTensorFactory::DestroyTensor(bias);
}
#else
TEST_F(QuantMatmulGeluExampleL0Test, NullptrTestsSkipped) {
    GTEST_SKIP() << "Death tests not supported in this environment";
}
#endif