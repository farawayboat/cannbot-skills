/**
 * Copyright (c) 2026 Huawei Technologies Co., Ltd.
 * This program is free software, you can redistribute it and/or modify it under the terms and conditions of
 * CANN Open Software License Agreement Version 2.0 (the "License").
 * Please refer to the License for details. You may not use this file except in compliance with the License.
 * THIS SOFTWARE IS PROVIDED ON AN "AS IS" BASIS, WITHOUT WARRANTIES OF ANY KIND, EITHER EXPRESS OR IMPLIED,
 * INCLUDING BUT NOT LIMITED TO NON-INFRINGEMENT, MERCHANTABILITY, OR FITNESS FOR A PARTICULAR PURPOSE.
 * See LICENSE in the root of the software repository for the full text of the License.
 */

/**
 * @file test_add_custom_infershape.cpp
 * @brief AddCustom 算子 InferShape 单元测试
 *
 * 测试覆盖：
 * - 基础 shape 完全相同（无广播）
 * - 不同维度数的广播
 * - 标量输入（rank=0）
 * - 形状不匹配错误
 * - fp16 和 float 数据类型
 */

#include <gtest/gtest.h>
#include <iostream>
#include "infershape_context_faker.h"
#include "infershape_case_executor.h"

namespace AddCustomInfershapeUT {

using namespace std;
using namespace ge;
using namespace gert;

static const std::string OP_NAME = "AddCustom";

// ===========================================================================
// 基础：shape 完全相同
// ===========================================================================
TEST(AddCustomInfershapeTest, same_shape_basic)
{
    std::cout << "[TEST_CASE] same_shape_basic" << std::endl;

    gert::InfershapeContextPara infershapeContextPara(
        OP_NAME,
        {
            {{{4, 8, 16}, {4, 8, 16}}, ge::DT_FLOAT16, ge::FORMAT_ND},
            {{{4, 8, 16}, {4, 8, 16}}, ge::DT_FLOAT16, ge::FORMAT_ND},
        },
        {
            {{{}, {}}, ge::DT_FLOAT16, ge::FORMAT_ND},
        });

    std::vector<std::vector<int64_t>> expectOutputShape = {
        {4, 8, 16},
    };
    ExecuteTestCase(infershapeContextPara, ge::GRAPH_SUCCESS, expectOutputShape);
}

// ===========================================================================
// 广播：不同 rank，左补 1
// ===========================================================================
TEST(AddCustomInfershapeTest, broadcast_left_pad_one)
{
    std::cout << "[TEST_CASE] broadcast_left_pad_one" << std::endl;

    gert::InfershapeContextPara infershapeContextPara(
        OP_NAME,
        {
            {{{3, 1, 5}, {3, 1, 5}}, ge::DT_FLOAT16, ge::FORMAT_ND},
            {{{1, 5}, {1, 5}}, ge::DT_FLOAT16, ge::FORMAT_ND},
        },
        {
            {{{}, {}}, ge::DT_FLOAT16, ge::FORMAT_ND},
        });

    std::vector<std::vector<int64_t>> expectOutputShape = {
        {3, 1, 5},
    };
    ExecuteTestCase(infershapeContextPara, ge::GRAPH_SUCCESS, expectOutputShape);
}

// ===========================================================================
// 广播：[1, N] + [M, N]
// ===========================================================================
TEST(AddCustomInfershapeTest, broadcast_1n_mn)
{
    std::cout << "[TEST_CASE] broadcast_1n_mn" << std::endl;

    gert::InfershapeContextPara infershapeContextPara(
        OP_NAME,
        {
            {{{1, 4}, {1, 4}}, ge::DT_FLOAT16, ge::FORMAT_ND},
            {{{3, 4}, {3, 4}}, ge::DT_FLOAT16, ge::FORMAT_ND},
        },
        {
            {{{}, {}}, ge::DT_FLOAT16, ge::FORMAT_ND},
        });

    std::vector<std::vector<int64_t>> expectOutputShape = {
        {3, 4},
    };
    ExecuteTestCase(infershapeContextPara, ge::GRAPH_SUCCESS, expectOutputShape);
}

// ===========================================================================
// 广播：标量 + tensor
// ===========================================================================
TEST(AddCustomInfershapeTest, broadcast_scalar_tensor)
{
    std::cout << "[TEST_CASE] broadcast_scalar_tensor" << std::endl;

    gert::InfershapeContextPara infershapeContextPara(
        OP_NAME,
        {
            {{{}, {}}, ge::DT_FLOAT16, ge::FORMAT_ND},           // 标量
            {{{2, 3}, {2, 3}}, ge::DT_FLOAT16, ge::FORMAT_ND},
        },
        {
            {{{}, {}}, ge::DT_FLOAT16, ge::FORMAT_ND},
        });

    std::vector<std::vector<int64_t>> expectOutputShape = {
        {2, 3},
    };
    ExecuteTestCase(infershapeContextPara, ge::GRAPH_SUCCESS, expectOutputShape);
}

// ===========================================================================
// 广播：两个标量输入
// ===========================================================================
TEST(AddCustomInfershapeTest, broadcast_two_scalars)
{
    std::cout << "[TEST_CASE] broadcast_two_scalars" << std::endl;

    gert::InfershapeContextPara infershapeContextPara(
        OP_NAME,
        {
            {{{}, {}}, ge::DT_FLOAT16, ge::FORMAT_ND},  // 标量
            {{{}, {}}, ge::DT_FLOAT16, ge::FORMAT_ND},  // 标量
        },
        {
            {{{}, {}}, ge::DT_FLOAT16, ge::FORMAT_ND},
        });

    std::vector<std::vector<int64_t>> expectOutputShape = {
        {},
    };
    ExecuteTestCase(infershapeContextPara, ge::GRAPH_SUCCESS, expectOutputShape);
}

// ===========================================================================
// 广播：多维复杂场景
// ===========================================================================
TEST(AddCustomInfershapeTest, broadcast_complex_multi_dim)
{
    std::cout << "[TEST_CASE] broadcast_complex_multi_dim" << std::endl;

    gert::InfershapeContextPara infershapeContextPara(
        OP_NAME,
        {
            {{{5, 1, 6, 1}, {5, 1, 6, 1}}, ge::DT_FLOAT16, ge::FORMAT_ND},
            {{{3, 1, 5}, {3, 1, 5}}, ge::DT_FLOAT16, ge::FORMAT_ND},
        },
        {
            {{{}, {}}, ge::DT_FLOAT16, ge::FORMAT_ND},
        });

    // 左补 1: [1, 3, 1, 5]? Wait, numpy broadcast rules:
    // input1: [5, 1, 6, 1]
    // input2:    [3, 1, 5]
    // 对齐后面: [5, 1, 6, 1]
    //          [1, 3, 1, 5]
    // output:  [5, 3, 6, 5]
    std::vector<std::vector<int64_t>> expectOutputShape = {
        {5, 3, 6, 5},
    };
    ExecuteTestCase(infershapeContextPara, ge::GRAPH_SUCCESS, expectOutputShape);
}

// ===========================================================================
// 广播不合法 → 报错
// ===========================================================================
TEST(AddCustomInfershapeTest, broadcast_invalid_shape_mismatch)
{
    std::cout << "[TEST_CASE] broadcast_invalid_shape_mismatch" << std::endl;

    gert::InfershapeContextPara infershapeContextPara(
        OP_NAME,
        {
            {{{2, 3}, {2, 3}}, ge::DT_FLOAT16, ge::FORMAT_ND},
            {{{2, 4}, {2, 4}}, ge::DT_FLOAT16, ge::FORMAT_ND},
        },
        {
            {{{}, {}}, ge::DT_FLOAT16, ge::FORMAT_ND},
        });

    std::vector<std::vector<int64_t>> expectOutputShape = {};
    ExecuteTestCase(infershapeContextPara, ge::GRAPH_FAILED, expectOutputShape);
}

// ===========================================================================
// 广播不合法：维度不匹配且非 1
// ===========================================================================
TEST(AddCustomInfershapeTest, broadcast_invalid_dim_mismatch)
{
    std::cout << "[TEST_CASE] broadcast_invalid_dim_mismatch" << std::endl;

    gert::InfershapeContextPara infershapeContextPara(
        OP_NAME,
        {
            {{{4, 5, 6}, {4, 5, 6}}, ge::DT_FLOAT16, ge::FORMAT_ND},
            {{{4, 7, 6}, {4, 7, 6}}, ge::DT_FLOAT16, ge::FORMAT_ND},
        },
        {
            {{{}, {}}, ge::DT_FLOAT16, ge::FORMAT_ND},
        });

    std::vector<std::vector<int64_t>> expectOutputShape = {};
    ExecuteTestCase(infershapeContextPara, ge::GRAPH_FAILED, expectOutputShape);
}

// ===========================================================================
// float 数据类型
// ===========================================================================
TEST(AddCustomInfershapeTest, float_dtype_same_shape)
{
    std::cout << "[TEST_CASE] float_dtype_same_shape" << std::endl;

    gert::InfershapeContextPara infershapeContextPara(
        OP_NAME,
        {
            {{{10, 20}, {10, 20}}, ge::DT_FLOAT, ge::FORMAT_ND},
            {{{10, 20}, {10, 20}}, ge::DT_FLOAT, ge::FORMAT_ND},
        },
        {
            {{{}, {}}, ge::DT_FLOAT, ge::FORMAT_ND},
        });

    std::vector<std::vector<int64_t>> expectOutputShape = {
        {10, 20},
    };
    ExecuteTestCase(infershapeContextPara, ge::GRAPH_SUCCESS, expectOutputShape);
}

// ===========================================================================
// 空 Tensor + 空 Tensor → 广播合法（shape 相同为空）
// ===========================================================================
TEST(AddCustomInfershapeTest, both_empty_tensor)
{
    std::cout << "[TEST_CASE] both_empty_tensor" << std::endl;

    gert::InfershapeContextPara infershapeContextPara(
        OP_NAME,
        {
            {{{0, 3}, {0, 3}}, ge::DT_FLOAT16, ge::FORMAT_ND},
            {{{0, 3}, {0, 3}}, ge::DT_FLOAT16, ge::FORMAT_ND},
        },
        {
            {{{}, {}}, ge::DT_FLOAT16, ge::FORMAT_ND},
        });

    std::vector<std::vector<int64_t>> expectOutputShape = {
        {0, 3},
    };
    ExecuteTestCase(infershapeContextPara, ge::GRAPH_SUCCESS, expectOutputShape);
}

// ===========================================================================
// 1D 张量广播：一个维度对齐
// ===========================================================================
TEST(AddCustomInfershapeTest, broadcast_1d_to_2d)
{
    std::cout << "[TEST_CASE] broadcast_1d_to_2d" << std::endl;

    gert::InfershapeContextPara infershapeContextPara(
        OP_NAME,
        {
            {{{4, 3}, {4, 3}}, ge::DT_FLOAT16, ge::FORMAT_ND},
            {{{3}, {3}}, ge::DT_FLOAT16, ge::FORMAT_ND},
        },
        {
            {{{}, {}}, ge::DT_FLOAT16, ge::FORMAT_ND},
        });

    std::vector<std::vector<int64_t>> expectOutputShape = {
        {4, 3},
    };
    ExecuteTestCase(infershapeContextPara, ge::GRAPH_SUCCESS, expectOutputShape);
}

// ===========================================================================
// [迭代三新增] bf16 数据类型 broadcast
// ===========================================================================
TEST(AddCustomInfershapeTest, bf16_broadcast)
{
    std::cout << "[TEST_CASE] bf16_broadcast" << std::endl;

    gert::InfershapeContextPara infershapeContextPara(
        OP_NAME,
        {
            {{{1, 4}, {1, 4}}, ge::DT_BF16, ge::FORMAT_ND},
            {{{3, 4}, {3, 4}}, ge::DT_BF16, ge::FORMAT_ND},
        },
        {
            {{{}, {}}, ge::DT_BF16, ge::FORMAT_ND},
        });

    std::vector<std::vector<int64_t>> expectOutputShape = {
        {3, 4},
    };
    ExecuteTestCase(infershapeContextPara, ge::GRAPH_SUCCESS, expectOutputShape);
}

// ===========================================================================
// [迭代三新增] 混合 dtype（fp16 + fp32）— InferShape 不做 dtype 校验，视为成功
// ===========================================================================
TEST(AddCustomInfershapeTest, mixed_dtype_passes)
{
    std::cout << "[TEST_CASE] mixed_dtype_passes" << std::endl;

    gert::InfershapeContextPara infershapeContextPara(
        OP_NAME,
        {
            {{{2, 3}, {2, 3}}, ge::DT_FLOAT16, ge::FORMAT_ND},
            {{{2, 3}, {2, 3}}, ge::DT_FLOAT, ge::FORMAT_ND},
        },
        {
            {{{}, {}}, ge::DT_FLOAT, ge::FORMAT_ND},
        });

    // 输出 shape 跟随第二个输入的 shape
    std::vector<std::vector<int64_t>> expectOutputShape = {
        {2, 3},
    };
    ExecuteTestCase(infershapeContextPara, ge::GRAPH_SUCCESS, expectOutputShape);
}

// ===========================================================================
// [迭代三新增] 7D 高维 shape（相同 shape 无 broadcast）
// ===========================================================================
TEST(AddCustomInfershapeTest, high_dim_7d_same_shape)
{
    std::cout << "[TEST_CASE] high_dim_7d_same_shape" << std::endl;

    gert::InfershapeContextPara infershapeContextPara(
        OP_NAME,
        {
            {{{2, 3, 4, 5, 6, 7, 8}, {2, 3, 4, 5, 6, 7, 8}}, ge::DT_FLOAT16, ge::FORMAT_ND},
            {{{2, 3, 4, 5, 6, 7, 8}, {2, 3, 4, 5, 6, 7, 8}}, ge::DT_FLOAT16, ge::FORMAT_ND},
        },
        {
            {{{}, {}}, ge::DT_FLOAT16, ge::FORMAT_ND},
        });

    std::vector<std::vector<int64_t>> expectOutputShape = {
        {2, 3, 4, 5, 6, 7, 8},
    };
    ExecuteTestCase(infershapeContextPara, ge::GRAPH_SUCCESS, expectOutputShape);
}

// ===========================================================================
// [迭代三新增] 7D 高维 broadcast
// [1, 2, 1, 1, 1, 6, 8] + [2, 4, 6, 8]
// → align: [1,2,1,1,1,6,8] + [1,1,1,2,4,6,8]
// → valid broadcast: 1↔1, 2↔1(ok), 1↔1, 1↔2(ok), 1↔4(ok), 6↔6, 8↔8
// → output: [1, 2, 1, 2, 4, 6, 8]
// ===========================================================================
TEST(AddCustomInfershapeTest, broadcast_7d)
{
    std::cout << "[TEST_CASE] broadcast_7d" << std::endl;

    gert::InfershapeContextPara infershapeContextPara(
        OP_NAME,
        {
            {{{1, 2, 1, 1, 1, 6, 8}, {1, 2, 1, 1, 1, 6, 8}}, ge::DT_FLOAT16, ge::FORMAT_ND},
            {{{2, 4, 6, 8}, {2, 4, 6, 8}}, ge::DT_FLOAT16, ge::FORMAT_ND},
        },
        {
            {{{}, {}}, ge::DT_FLOAT16, ge::FORMAT_ND},
        });

    std::vector<std::vector<int64_t>> expectOutputShape = {
        {1, 2, 1, 2, 4, 6, 8},
    };
    ExecuteTestCase(infershapeContextPara, ge::GRAPH_SUCCESS, expectOutputShape);
}

// ===========================================================================
// [迭代三新增] 大维度值 broadcast
// ===========================================================================
TEST(AddCustomInfershapeTest, broadcast_large_dim_values)
{
    std::cout << "[TEST_CASE] broadcast_large_dim_values" << std::endl;

    gert::InfershapeContextPara infershapeContextPara(
        OP_NAME,
        {
            {{{1, 100000}, {1, 100000}}, ge::DT_FLOAT16, ge::FORMAT_ND},
            {{{2, 100000}, {2, 100000}}, ge::DT_FLOAT16, ge::FORMAT_ND},
        },
        {
            {{{}, {}}, ge::DT_FLOAT16, ge::FORMAT_ND},
        });

    std::vector<std::vector<int64_t>> expectOutputShape = {
        {2, 100000},
    };
    ExecuteTestCase(infershapeContextPara, ge::GRAPH_SUCCESS, expectOutputShape);
}

// ===========================================================================
// [迭代三新增] 0 维标量 broadcast 到高维
// {} (scalar) + [4, 5, 6] → [4, 5, 6]
// ===========================================================================
TEST(AddCustomInfershapeTest, broadcast_scalar_to_3d)
{
    std::cout << "[TEST_CASE] broadcast_scalar_to_3d" << std::endl;

    gert::InfershapeContextPara infershapeContextPara(
        OP_NAME,
        {
            {{{}, {}}, ge::DT_FLOAT16, ge::FORMAT_ND},  // 标量
            {{{4, 5, 6}, {4, 5, 6}}, ge::DT_FLOAT16, ge::FORMAT_ND},
        },
        {
            {{{}, {}}, ge::DT_FLOAT16, ge::FORMAT_ND},
        });

    std::vector<std::vector<int64_t>> expectOutputShape = {
        {4, 5, 6},
    };
    ExecuteTestCase(infershapeContextPara, ge::GRAPH_SUCCESS, expectOutputShape);
}

// ===========================================================================
// [迭代三新增] 更复杂的广播错误：维度无法 broadcast（非 1 也不相等）
// [3] + [4] → dim 0: 3 vs 4, 都不为 1 → fail
// ===========================================================================
TEST(AddCustomInfershapeTest, broadcast_non_broadcastable_1d)
{
    std::cout << "[TEST_CASE] broadcast_non_broadcastable_1d" << std::endl;

    gert::InfershapeContextPara infershapeContextPara(
        OP_NAME,
        {
            {{{3}, {3}}, ge::DT_FLOAT16, ge::FORMAT_ND},
            {{{4}, {4}}, ge::DT_FLOAT16, ge::FORMAT_ND},
        },
        {
            {{{}, {}}, ge::DT_FLOAT16, ge::FORMAT_ND},
        });

    std::vector<std::vector<int64_t>> expectOutputShape = {};
    ExecuteTestCase(infershapeContextPara, ge::GRAPH_FAILED, expectOutputShape);
}

} // namespace AddCustomInfershapeUT
