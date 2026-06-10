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
#include "opdev/platform.h"
#include "aclnn_quant_matmul_gelu_example.h"
#include "test_utils.h"

using namespace std;
using namespace op;
using namespace op_api_test;

class AclnnQuantMatmulGeluExampleTest : public testing::Test {
protected:
    void TearDown() override {}
};

TEST_F(AclnnQuantMatmulGeluExampleTest, NullptrX1Failure) {
    auto x2 = TestTensorFactory::CreateTensor({256, 256}, DataType::DT_INT8);
    auto scale = TestTensorFactory::CreateTensor({256}, DataType::DT_FLOAT);
    auto pertoken = TestTensorFactory::CreateTensor({256}, DataType::DT_FLOAT);
    auto bias = TestTensorFactory::CreateTensor({256}, DataType::DT_BF16);
    auto out = TestTensorFactory::CreateTensor({256, 256}, DataType::DT_BF16);
    
    uint64_t workspaceSize = 0;
    aclOpExecutor* executor = nullptr;
    
    auto ret = aclnnQuantMatmulGeluExampleGetWorkspaceSize(nullptr, x2, scale, pertoken, bias, out, &workspaceSize, &executor);
    
    EXPECT_EQ(ret, ACLNN_ERR_PARAM_NULLPTR);
    
    TestTensorFactory::DestroyTensor(x2);
    TestTensorFactory::DestroyTensor(scale);
    TestTensorFactory::DestroyTensor(pertoken);
    TestTensorFactory::DestroyTensor(bias);
    TestTensorFactory::DestroyTensor(out);
}

TEST_F(AclnnQuantMatmulGeluExampleTest, NullptrOutFailure) {
    auto x1 = TestTensorFactory::CreateTensor({256, 256}, DataType::DT_INT8);
    auto x2 = TestTensorFactory::CreateTensor({256, 256}, DataType::DT_INT8);
    auto scale = TestTensorFactory::CreateTensor({256}, DataType::DT_FLOAT);
    auto pertoken = TestTensorFactory::CreateTensor({256}, DataType::DT_FLOAT);
    auto bias = TestTensorFactory::CreateTensor({256}, DataType::DT_BF16);
    
    uint64_t workspaceSize = 0;
    aclOpExecutor* executor = nullptr;
    
    auto ret = aclnnQuantMatmulGeluExampleGetWorkspaceSize(x1, x2, scale, pertoken, bias, nullptr, &workspaceSize, &executor);
    
    EXPECT_EQ(ret, ACLNN_ERR_PARAM_NULLPTR);
    
    TestTensorFactory::DestroyTensor(x1);
    TestTensorFactory::DestroyTensor(x2);
    TestTensorFactory::DestroyTensor(scale);
    TestTensorFactory::DestroyTensor(pertoken);
    TestTensorFactory::DestroyTensor(bias);
}

TEST_F(AclnnQuantMatmulGeluExampleTest, X1DtypeMismatchFailure) {
    auto x1 = TestTensorFactory::CreateTensor({256, 256}, DataType::DT_FLOAT);
    auto x2 = TestTensorFactory::CreateTensor({256, 256}, DataType::DT_INT8);
    auto scale = TestTensorFactory::CreateTensor({256}, DataType::DT_FLOAT);
    auto pertoken = TestTensorFactory::CreateTensor({256}, DataType::DT_FLOAT);
    auto bias = TestTensorFactory::CreateTensor({256}, DataType::DT_BF16);
    auto out = TestTensorFactory::CreateTensor({256, 256}, DataType::DT_BF16);
    
    uint64_t workspaceSize = 0;
    aclOpExecutor* executor = nullptr;
    
    auto ret = aclnnQuantMatmulGeluExampleGetWorkspaceSize(x1, x2, scale, pertoken, bias, out, &workspaceSize, &executor);
    
    EXPECT_EQ(ret, ACLNN_ERR_PARAM_INVALID);
    
    TestTensorFactory::DestroyTensor(x1);
    TestTensorFactory::DestroyTensor(x2);
    TestTensorFactory::DestroyTensor(scale);
    TestTensorFactory::DestroyTensor(pertoken);
    TestTensorFactory::DestroyTensor(bias);
    TestTensorFactory::DestroyTensor(out);
}

TEST_F(AclnnQuantMatmulGeluExampleTest, OutDtypeMismatchFailure) {
    auto x1 = TestTensorFactory::CreateTensor({256, 256}, DataType::DT_INT8);
    auto x2 = TestTensorFactory::CreateTensor({256, 256}, DataType::DT_INT8);
    auto scale = TestTensorFactory::CreateTensor({256}, DataType::DT_FLOAT);
    auto pertoken = TestTensorFactory::CreateTensor({256}, DataType::DT_FLOAT);
    auto bias = TestTensorFactory::CreateTensor({256}, DataType::DT_BF16);
    auto out = TestTensorFactory::CreateTensor({256, 256}, DataType::DT_FLOAT);
    
    uint64_t workspaceSize = 0;
    aclOpExecutor* executor = nullptr;
    
    auto ret = aclnnQuantMatmulGeluExampleGetWorkspaceSize(x1, x2, scale, pertoken, bias, out, &workspaceSize, &executor);
    
    EXPECT_EQ(ret, ACLNN_ERR_PARAM_INVALID);
    
    TestTensorFactory::DestroyTensor(x1);
    TestTensorFactory::DestroyTensor(x2);
    TestTensorFactory::DestroyTensor(scale);
    TestTensorFactory::DestroyTensor(pertoken);
    TestTensorFactory::DestroyTensor(bias);
    TestTensorFactory::DestroyTensor(out);
}

TEST_F(AclnnQuantMatmulGeluExampleTest, BiasDtypeMismatchFailure) {
    auto x1 = TestTensorFactory::CreateTensor({256, 256}, DataType::DT_INT8);
    auto x2 = TestTensorFactory::CreateTensor({256, 256}, DataType::DT_INT8);
    auto scale = TestTensorFactory::CreateTensor({256}, DataType::DT_FLOAT);
    auto pertoken = TestTensorFactory::CreateTensor({256}, DataType::DT_FLOAT);
    auto bias = TestTensorFactory::CreateTensor({256}, DataType::DT_FLOAT);
    auto out = TestTensorFactory::CreateTensor({256, 256}, DataType::DT_BF16);
    
    uint64_t workspaceSize = 0;
    aclOpExecutor* executor = nullptr;
    
    auto ret = aclnnQuantMatmulGeluExampleGetWorkspaceSize(x1, x2, scale, pertoken, bias, out, &workspaceSize, &executor);
    
    EXPECT_EQ(ret, ACLNN_ERR_PARAM_INVALID);
    
    TestTensorFactory::DestroyTensor(x1);
    TestTensorFactory::DestroyTensor(x2);
    TestTensorFactory::DestroyTensor(scale);
    TestTensorFactory::DestroyTensor(pertoken);
    TestTensorFactory::DestroyTensor(bias);
    TestTensorFactory::DestroyTensor(out);
}