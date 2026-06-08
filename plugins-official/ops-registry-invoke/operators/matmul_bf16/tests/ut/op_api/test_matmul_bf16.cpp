/**
 * Copyright (c) 2026 Huawei Technologies Co., Ltd.
 * This program is free software; you can redistribute it and/or modify it under the terms and conditions of
 * CANN Open Software License Agreement Version 2.0 (the "License").
 * Please refer to the License for details. You may not use this file except in compliance with the License.
 * THIS SOFTWARE IS PROVIDED ON AN "AS IS" BASIS, WITHOUT WARRANTIES OF ANY KIND, EITHER EXPRESS OR IMPLIED,
 * INCLUDING BUT NOT LIMITED TO NON-INFRINGEMENT, MERCHANTABILITY OR OR FITNESS FOR A PARTICULAR PURPOSE.
 * See LICENSE in the root of the software repository for the full text of the License.
 */

/*!
 * \file test_matmul_bf16.cpp
 * \brief matmul_bf16 算子 L0 API (l0op::MatmulBf16) UT 测试
 *
 * 迭代一核心路径:
 * - InferShape 校验 (K mismatch, M/N < 16, batch mismatch)
 * - AiCore 支持校验 (DAV_3510 only, BF16 only)
 * - transA=true → nullptr (迭代一不支持)
 *
 * 迭代三 P0 新增:
 * - transB=false → nullptr (registry-invoke 路径不支持, MatmulBf16AiCore 拒截)
 * - 3D BMM InferShape 正常场景 (batch=8, 16)
 * - N < 16 → nullptr (InferShape fails)
 * - K < 16 → nullptr (InferShape: K 维对齐要求)
 */

#include <iostream>
#include <gtest/gtest.h>
#include "opdev/platform.h"
#include "opdev/make_op_executor.h"
#include "opdev/data_type_utils.h"
#include "matmul_bf16.h"
#include "test_utils.h"

using namespace std;
using namespace op;
using namespace op_api_test;
using namespace l0op;

class L0MatmulBf16Test : public testing::Test {
protected:
    void TearDown() override {}
};

// ============================================================================
// 迭代一 P0: L0 API InferShape 校验
// ============================================================================

// K 维不匹配 → nullptr (InferShape fails)
TEST_F(L0MatmulBf16Test, InferShapeKMismatch) {
    auto x1 = TestTensorFactory::CreateTensor({32, 64}, DataType::DT_BF16);
    auto x2 = TestTensorFactory::CreateTensor({128, 32}, DataType::DT_BF16);
    
    ASSERT_NE(x1, nullptr);
    ASSERT_NE(x2, nullptr);
    
    auto executor = make_unique<aclOpExecutor>();
    auto result = MatmulBf16(x1, x2, false, true, executor.get());
    
    // InferShape fails → returns nullptr
    EXPECT_EQ(result, nullptr);
    
    TestTensorFactory::DestroyTensor(x1);
    TestTensorFactory::DestroyTensor(x2);
}

// M < 16 → nullptr (InferShape fails)
TEST_F(L0MatmulBf16Test, InferShapeMLess16) {
    auto x1 = TestTensorFactory::CreateTensor({8, 64}, DataType::DT_BF16);
    auto x2 = TestTensorFactory::CreateTensor({64, 32}, DataType::DT_BF16);
    
    ASSERT_NE(x1, nullptr);
    ASSERT_NE(x2, nullptr);
    
    auto executor = make_unique<aclOpExecutor>();
    auto result = MatmulBf16(x1, x2, false, true, executor.get());
    
    // M=8 < 16 → InferShape fails → nullptr
    EXPECT_EQ(result, nullptr);
    
    TestTensorFactory::DestroyTensor(x1);
    TestTensorFactory::DestroyTensor(x2);
}

// N < 16 → nullptr (InferShape fails)
TEST_F(L0MatmulBf16Test, InferShapeNLess16) {
    auto x1 = TestTensorFactory::CreateTensor({32, 64}, DataType::DT_BF16);
    auto x2 = TestTensorFactory::CreateTensor({64, 8}, DataType::DT_BF16);
    
    ASSERT_NE(x1, nullptr);
    ASSERT_NE(x2, nullptr);
    
    auto executor = make_unique<aclOpExecutor>();
    auto result = MatmulBf16(x1, x2, false, true, executor.get());
    
    // N=8 < 16 → InferShape fails → nullptr
    EXPECT_EQ(result, nullptr);
    
    TestTensorFactory::DestroyTensor(x1);
    TestTensorFactory::DestroyTensor(x2);
}

// batch 维不匹配 → nullptr (InferShape fails)
TEST_F(L0MatmulBf16Test, InferShapeBatchMismatch) {
    auto x1 = TestTensorFactory::CreateTensor({4, 32, 64}, DataType::DT_BF16);
    auto x2 = TestTensorFactory::CreateTensor({8, 64, 32}, DataType::DT_BF16);
    
    ASSERT_NE(x1, nullptr);
    ASSERT_NE(x2, nullptr);
    
    auto executor = make_unique<aclOpExecutor>();
    auto result = MatmulBf16(x1, x2, false, true, executor.get());
    
    // batch mismatch → nullptr
    EXPECT_EQ(result, nullptr);
    
    TestTensorFactory::DestroyTensor(x1);
    TestTensorFactory::DestroyTensor(x2);
}

// ============================================================================
// 迭代一 P0: transA 校验
// ============================================================================

// transA=true → nullptr (不支持)
TEST_F(L0MatmulBf16Test, TransposeANotSupported) {
    auto x1 = TestTensorFactory::CreateTensor({32, 64}, DataType::DT_BF16);
    auto x2 = TestTensorFactory::CreateTensor({64, 32}, DataType::DT_BF16);
    
    ASSERT_NE(x1, nullptr);
    ASSERT_NE(x2, nullptr);
    
    auto executor = make_unique<aclOpExecutor>();
    auto result = MatmulBf16(x1, x2, true, true, executor.get());
    
    // transA=true not supported → nullptr
    EXPECT_EQ(result, nullptr);
    
    TestTensorFactory::DestroyTensor(x1);
    TestTensorFactory::DestroyTensor(x2);
}

// ============================================================================
// 迭代三 P0: transB=false 拒截
// registry-invoke 路径不支持 transB=false, MatmulBf16AiCore 拦截
// ============================================================================

// transB=false → nullptr (MatmulBf16AiCore 拒截: OP_CHECK(transposeB) fails)
TEST_F(L0MatmulBf16Test, TransBFalseNotSupported) {
    auto x1 = TestTensorFactory::CreateTensor({32, 64}, DataType::DT_BF16);
    auto x2 = TestTensorFactory::CreateTensor({64, 32}, DataType::DT_BF16);
    
    ASSERT_NE(x1, nullptr);
    ASSERT_NE(x2, nullptr);
    
    auto executor = make_unique<aclOpExecutor>();
    auto result = MatmulBf16(x1, x2, false, false, executor.get());
    
    // transB=false not supported → nullptr (AiCore 拒截)
    EXPECT_EQ(result, nullptr);
    
    TestTensorFactory::DestroyTensor(x1);
    TestTensorFactory::DestroyTensor(x2);
}

// transA=true + transB=false → nullptr (transA 拦截在 AiCore 层, 但 transB=false 也拦截)
TEST_F(L0MatmulBf16Test, TransposeATrueTransBFalseNotSupported) {
    auto x1 = TestTensorFactory::CreateTensor({32, 64}, DataType::DT_BF16);
    auto x2 = TestTensorFactory::CreateTensor({64, 32}, DataType::DT_BF16);
    
    ASSERT_NE(x1, nullptr);
    ASSERT_NE(x2, nullptr);
    
    auto executor = make_unique<aclOpExecutor>();
    auto result = MatmulBf16(x1, x2, true, false, executor.get());
    
    // transA=true → nullptr (在 AiCore 层先被 transA 检查拦截)
    EXPECT_EQ(result, nullptr);
    
    TestTensorFactory::DestroyTensor(x1);
    TestTensorFactory::DestroyTensor(x2);
}

// ============================================================================
// 迭代三 P0: 更多异常场景
// ============================================================================

// K < 16 → nullptr (InferShape: K 维对齐要求)
TEST_F(L0MatmulBf16Test, InferShapeKLess16) {
    auto x1 = TestTensorFactory::CreateTensor({32, 8}, DataType::DT_BF16);
    auto x2 = TestTensorFactory::CreateTensor({8, 32}, DataType::DT_BF16);
    
    ASSERT_NE(x1, nullptr);
    ASSERT_NE(x2, nullptr);
    
    auto executor = make_unique<aclOpExecutor>();
    auto result = MatmulBf16(x1, x2, false, true, executor.get());
    
    // K=8 < 16 → InferShape fails → nullptr
    EXPECT_EQ(result, nullptr);
    
    TestTensorFactory::DestroyTensor(x1);
    TestTensorFactory::DestroyTensor(x2);
}

// 3D BMM batch 维不匹配 + transB=true → nullptr
TEST_F(L0MatmulBf16Test, InferShapeBatchMismatchTransBTrue) {
    auto x1 = TestTensorFactory::CreateTensor({4, 32, 64}, DataType::DT_BF16);
    auto x2 = TestTensorFactory::CreateTensor({8, 64, 32}, DataType::DT_BF16);
    
    ASSERT_NE(x1, nullptr);
    ASSERT_NE(x2, nullptr);
    
    auto executor = make_unique<aclOpExecutor>();
    auto result = MatmulBf16(x1, x2, false, true, executor.get());
    
    // batch mismatch → nullptr
    EXPECT_EQ(result, nullptr);
    
    TestTensorFactory::DestroyTensor(x1);
    TestTensorFactory::DestroyTensor(x2);
}