/**
 * Copyright (c) 2025 Huawei Technologies Co., Ltd.
 * This program is free software; you can redistribute it and/or modify it under the terms and conditions of
 * CANN Open Software License Agreement Version 2.0 (the "License").
 * Please refer to the License for details. You may not use this file except in compliance with the License.
 * THIS SOFTWARE IS PROVIDED ON AN "AS IS" BASIS, WITHOUT WARRANTIES OF ANY KIND, EITHER EXPRESS OR IMPLIED,
 * INCLUDING BUT NOT LIMITED TO NON-INFRINGEMENT, MERCHANTABILITY OR FITNESS FOR A PARTICULAR PURPOSE.
 * See LICENSE in the software repository for the full text of the License.
 */

/*!
 * \file test_reduce_nansum_infershape.cpp
 * \brief ReduceNansum InferShape UT - Iterations 1, 2, 3
 *
 * Iteration 1-2: fp32 tests for dim=None, partial-dim, keepdim scenarios.
 * Iteration 3: fp16/bf16 dtype coverage, boundary cases (scalar, size=1 dim).
 */

#include <gtest/gtest.h>
#include "infershape_case_executor.h"

using TensorDesc = gert::InfershapeContextPara::TensorDescription;
using OpAttr = gert::InfershapeContextPara::OpAttr;

// Helper: Create an InfershapeContextPara for ReduceNansum (with configurable dtype)
static gert::InfershapeContextPara MakeInfershapePara(
    const gert::StorageShape& inputShape,
    const std::vector<int64_t>& dim,
    bool keepdim,
    ge::DataType dtype = ge::DT_FLOAT)
{
    // Attributes order must match op_def: dim (index=0), keepdim (index=1)
    std::vector<OpAttr> attrs = {
        OpAttr("dim", Ops::Math::AnyValue::CreateFrom<std::vector<int64_t>>(dim)),
        OpAttr("keepdim", Ops::Math::AnyValue::CreateFrom<bool>(keepdim)),
    };

    std::vector<TensorDesc> inputs = {
        TensorDesc(inputShape, dtype, ge::FORMAT_ND),
    };

    // Output shape placeholder (will be inferred)
    gert::StorageShape outputPlaceholder({1}, {1});
    std::vector<TensorDesc> outputs = {
        TensorDesc(outputPlaceholder, dtype, ge::FORMAT_ND),
    };

    return gert::InfershapeContextPara("ReduceNansum", inputs, outputs, attrs);
}

// ---------- Test Cases ----------

// TC-IS-001: dim=None, keepdim=false, shape=(4,32) -> output (1,) scalar
TEST(ReduceNansumInferShape, FullReduce_NoKeepdim)
{
    gert::StorageShape inputShape({4, 32}, {4, 32});
    auto para = MakeInfershapePara(inputShape, {}, false);
    // dim=None, keepdim=false => scalar => framework representation: shape=(1,)
    ExecuteTestCase(para, ge::GRAPH_SUCCESS, {{1}});
}

// TC-IS-002: dim=None, keepdim=true, shape=(4,32) -> output (1,1)
TEST(ReduceNansumInferShape, FullReduce_Keepdim)
{
    gert::StorageShape inputShape({4, 32}, {4, 32});
    auto para = MakeInfershapePara(inputShape, {}, true);
    // dim=None, keepdim=true => all dims become 1 => shape=(1,1)
    ExecuteTestCase(para, ge::GRAPH_SUCCESS, {{1, 1}});
}

// TC-IS-003: dim=[1], keepdim=false, shape=(3,4,5) -> output (3,5)
TEST(ReduceNansumInferShape, PartialReduce_Dim1_NoKeepdim)
{
    gert::StorageShape inputShape({3, 4, 5}, {3, 4, 5});
    auto para = MakeInfershapePara(inputShape, {1}, false);
    ExecuteTestCase(para, ge::GRAPH_SUCCESS, {{3, 5}});
}

// TC-IS-004: dim=[1], keepdim=true, shape=(3,4,5) -> output (3,1,5)
TEST(ReduceNansumInferShape, PartialReduce_Dim1_Keepdim)
{
    gert::StorageShape inputShape({3, 4, 5}, {3, 4, 5});
    auto para = MakeInfershapePara(inputShape, {1}, true);
    ExecuteTestCase(para, ge::GRAPH_SUCCESS, {{3, 1, 5}});
}

// TC-IS-005: dim=[0,2], keepdim=false, shape=(3,4,5) -> output (4,)
TEST(ReduceNansumInferShape, PartialReduce_Dim02_NoKeepdim)
{
    gert::StorageShape inputShape({3, 4, 5}, {3, 4, 5});
    auto para = MakeInfershapePara(inputShape, {0, 2}, false);
    ExecuteTestCase(para, ge::GRAPH_SUCCESS, {{4}});
}

// TC-IS-006: dim=[-1], keepdim=false, shape=(2,3) -> output (2,)
TEST(ReduceNansumInferShape, PartialReduce_NegDim_NoKeepdim)
{
    gert::StorageShape inputShape({2, 3}, {2, 3});
    auto para = MakeInfershapePara(inputShape, {-1}, false);
    ExecuteTestCase(para, ge::GRAPH_SUCCESS, {{2}});
}

// ============================================================================
// Iteration 3: fp16 / bf16 InferShape tests + boundary cases
// ============================================================================

// TC-IS-007: fp16, dim=None, keepdim=false, shape=(4,32) -> output (1,) scalar
TEST(ReduceNansumInferShape, FullReduce_FP16_NoKeepdim)
{
    gert::StorageShape inputShape({4, 32}, {4, 32});
    auto para = MakeInfershapePara(inputShape, {}, false, ge::DT_FLOAT16);
    ExecuteTestCase(para, ge::GRAPH_SUCCESS, {{1}});
}

// TC-IS-008: fp16, dim=[1], keepdim=true, shape=(3,4,5) -> output (3,1,5)
TEST(ReduceNansumInferShape, PartialReduce_FP16_Keepdim)
{
    gert::StorageShape inputShape({3, 4, 5}, {3, 4, 5});
    auto para = MakeInfershapePara(inputShape, {1}, true, ge::DT_FLOAT16);
    ExecuteTestCase(para, ge::GRAPH_SUCCESS, {{3, 1, 5}});
}

// TC-IS-009: bf16, dim=None, keepdim=false, shape=(2,3,4) -> output (1,) scalar
TEST(ReduceNansumInferShape, FullReduce_BF16_NoKeepdim)
{
    gert::StorageShape inputShape({2, 3, 4}, {2, 3, 4});
    auto para = MakeInfershapePara(inputShape, {}, false, ge::DT_BF16);
    ExecuteTestCase(para, ge::GRAPH_SUCCESS, {{1}});
}

// TC-IS-010: bf16, dim=[0], keepdim=false, shape=(4,32) -> output (32,)
TEST(ReduceNansumInferShape, PartialReduce_BF16_Dim0)
{
    gert::StorageShape inputShape({4, 32}, {4, 32});
    auto para = MakeInfershapePara(inputShape, {0}, false, ge::DT_BF16);
    ExecuteTestCase(para, ge::GRAPH_SUCCESS, {{32}});
}

// TC-IS-011: bf16, dim=[0,2], keepdim=true, shape=(3,4,5) -> output (1,4,1)
TEST(ReduceNansumInferShape, PartialReduce_BF16_Dim02_Keepdim)
{
    gert::StorageShape inputShape({3, 4, 5}, {3, 4, 5});
    auto para = MakeInfershapePara(inputShape, {0, 2}, true, ge::DT_BF16);
    ExecuteTestCase(para, ge::GRAPH_SUCCESS, {{1, 4, 1}});
}

// TC-IS-012: scalar input shape=(1,), dim=None, keepdim=false -> output (1,)
TEST(ReduceNansumInferShape, ScalarInput_NoKeepdim)
{
    gert::StorageShape inputShape({1}, {1});
    auto para = MakeInfershapePara(inputShape, {}, false);
    ExecuteTestCase(para, ge::GRAPH_SUCCESS, {{1}});
}

// TC-IS-013: size=1 dimension, shape=(1,4,1), dim=[0,2], keepdim=false -> output (4,)
TEST(ReduceNansumInferShape, Size1Dim_PartialReduce)
{
    gert::StorageShape inputShape({1, 4, 1}, {1, 4, 1});
    auto para = MakeInfershapePara(inputShape, {0, 2}, false);
    ExecuteTestCase(para, ge::GRAPH_SUCCESS, {{4}});
}

// TC-IS-014: fp16, dim=[-1], keepdim=false, shape=(5,3) -> output (5,)
TEST(ReduceNansumInferShape, PartialReduce_FP16_NegDim)
{
    gert::StorageShape inputShape({5, 3}, {5, 3});
    auto para = MakeInfershapePara(inputShape, {-1}, false, ge::DT_FLOAT16);
    ExecuteTestCase(para, ge::GRAPH_SUCCESS, {{5}});
}

// TC-IS-015: bf16, dim=[-1], keepdim=true, shape=(4,32) -> output (4,1)
TEST(ReduceNansumInferShape, PartialReduce_BF16_NegDim_Keepdim)
{
    gert::StorageShape inputShape({4, 32}, {4, 32});
    auto para = MakeInfershapePara(inputShape, {-1}, true, ge::DT_BF16);
    ExecuteTestCase(para, ge::GRAPH_SUCCESS, {{4, 1}});
}

// TC-IS-016: fp16, 4D shape, dim=[1,3], keepdim=false, shape=(2,3,4,5) -> output (2,4)
TEST(ReduceNansumInferShape, PartialReduce_FP16_4D_MultiDim)
{
    gert::StorageShape inputShape({2, 3, 4, 5}, {2, 3, 4, 5});
    auto para = MakeInfershapePara(inputShape, {1, 3}, false, ge::DT_FLOAT16);
    ExecuteTestCase(para, ge::GRAPH_SUCCESS, {{2, 4}});
}

// TC-IS-017: bf16, scalar input shape=(1,), dim=None, keepdim=false -> output (1,)
TEST(ReduceNansumInferShape, ScalarInput_BF16_NoKeepdim)
{
    gert::StorageShape inputShape({1}, {1});
    auto para = MakeInfershapePara(inputShape, {}, false, ge::DT_BF16);
    ExecuteTestCase(para, ge::GRAPH_SUCCESS, {{1}});
}

// TC-IS-018: fp16, dim=None, keepdim=true, shape=(2,3,4) -> output (1,1,1)
TEST(ReduceNansumInferShape, FullReduce_FP16_Keepdim)
{
    gert::StorageShape inputShape({2, 3, 4}, {2, 3, 4});
    auto para = MakeInfershapePara(inputShape, {}, true, ge::DT_FLOAT16);
    ExecuteTestCase(para, ge::GRAPH_SUCCESS, {{1, 1, 1}});
}
