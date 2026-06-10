/**
 * Copyright (c) 2026 Huawei Technologies Co., Ltd.
 * This program is free software; you can redistribute it and/or modify it under the terms and conditions of
 * CANN Open Software License Agreement Version 2.0 (the "License").
 * Please refer to the License for details. You may not use this file except in compliance with the License.
 * THIS SOFTWARE IS PROVIDED ON AN "AS IS" BASIS, WITHOUT WARRANTIES OF ANY KIND, EITHER EXPRESS OR IMPLIED,
 * INCLUDING BUT NOT LIMITED TO NON-INFRINGEMENT, MERCHANTABILITY OR FITNESS FOR A PARTICULAR PURPOSE.
 * See LICENSE in the software repository for the full text of the License.
 */

#include <gtest/gtest.h>
#include <iostream>
#include "infershape_context_faker.h"
#include "infershape_case_executor.h"

class QuantMatmulGeluExampleInfershape : public testing::Test
{
protected:
    static void SetUpTestCase()
    {
        std::cout << "QuantMatmulGeluExampleInfershape SetUp" << std::endl;
    }

    static void TearDownTestCase()
    {
        std::cout << "QuantMatmulGeluExampleInfershape TearDown" << std::endl;
    }
};

TEST_F(QuantMatmulGeluExampleInfershape, infershape_basic_m256_k256_n256)
{
    gert::InfershapeContextPara infershapeContextPara(
        "QuantMatmulGeluExample",
        {
            {{{256, 256}, {256, 256}}, ge::DT_INT8, ge::FORMAT_ND},
            {{{256, 256}, {256, 256}}, ge::DT_INT8, ge::FORMAT_ND},
            {{{256}, {256}}, ge::DT_FLOAT, ge::FORMAT_ND},
            {{{256}, {256}}, ge::DT_FLOAT, ge::FORMAT_ND},
            {{{256}, {256}}, ge::DT_FLOAT, ge::FORMAT_ND},
        },
        {
            {{{}, {}}, ge::DT_BF16, ge::FORMAT_ND},
        });
    std::vector<std::vector<int64_t>> expectOutputShape = {
        {256, 256},
    };
    ExecuteTestCase(infershapeContextPara, ge::GRAPH_SUCCESS, expectOutputShape);
}

TEST_F(QuantMatmulGeluExampleInfershape, infershape_min_aligned_m16_k16_n16)
{
    gert::InfershapeContextPara infershapeContextPara(
        "QuantMatmulGeluExample",
        {
            {{{16, 16}, {16, 16}}, ge::DT_INT8, ge::FORMAT_ND},
            {{{16, 16}, {16, 16}}, ge::DT_INT8, ge::FORMAT_ND},
            {{{16}, {16}}, ge::DT_FLOAT, ge::FORMAT_ND},
            {{{16}, {16}}, ge::DT_FLOAT, ge::FORMAT_ND},
            {{{16}, {16}}, ge::DT_FLOAT, ge::FORMAT_ND},
        },
        {
            {{{}, {}}, ge::DT_BF16, ge::FORMAT_ND},
        });
    std::vector<std::vector<int64_t>> expectOutputShape = {
        {16, 16},
    };
    ExecuteTestCase(infershapeContextPara, ge::GRAPH_SUCCESS, expectOutputShape);
}

TEST_F(QuantMatmulGeluExampleInfershape, infershape_dynamic_shape)
{
    gert::InfershapeContextPara infershapeContextPara(
        "QuantMatmulGeluExample",
        {
            {{{1, -1}, {1, -1}}, ge::DT_INT8, ge::FORMAT_ND},
            {{{1, -1}, {1, -1}}, ge::DT_INT8, ge::FORMAT_ND},
            {{{-1}, {-1}}, ge::DT_FLOAT, ge::FORMAT_ND},
            {{{-1}, {-1}}, ge::DT_FLOAT, ge::FORMAT_ND},
            {{{-1}, {-1}}, ge::DT_FLOAT, ge::FORMAT_ND},
        },
        {
            {{{}, {}}, ge::DT_BF16, ge::FORMAT_ND},
        });
    std::vector<std::vector<int64_t>> expectOutputShape = {
        {1, -1},
    };
    ExecuteTestCase(infershapeContextPara, ge::GRAPH_SUCCESS, expectOutputShape);
}