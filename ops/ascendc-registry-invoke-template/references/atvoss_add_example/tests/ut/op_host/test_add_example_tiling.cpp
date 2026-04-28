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
 * \file test_add_example_tiling.cpp
 * \brief AddExample atvoss Tiling UT（Broadcast 模式）
 */

#include <gtest/gtest.h>
#include "tiling_case_executor.h"

class AddExampleTilingTest : public testing::Test {
protected:
    void SetUp() override {}
    void TearDown() override {}
};

TEST_F(AddExampleTilingTest, BasicShape)
{
    // 基础 shape 测试：两输入相同 shape
    TilingCaseExecutor executor("AddExample");
    executor.SetInputShape(0, {32, 4, 4, 4});
    executor.SetInputShape(1, {32, 4, 4, 4});
    executor.SetOutputShape(0, {32, 4, 4, 4});
    executor.SetInputDtype(0, ge::DT_FLOAT);
    executor.SetInputDtype(1, ge::DT_FLOAT);
    executor.SetOutputDtype(0, ge::DT_FLOAT);
    executor.SetSocVersion("ascend950");
    EXPECT_EQ(executor.RunTiling(), ge::GRAPH_SUCCESS);
}

TEST_F(AddExampleTilingTest, BroadcastShape)
{
    // 广播 shape 测试：输入 shape 不同
    TilingCaseExecutor executor("AddExample");
    executor.SetInputShape(0, {32, 4, 4, 4});
    executor.SetInputShape(1, {1, 4, 4, 4});
    executor.SetOutputShape(0, {32, 4, 4, 4});
    executor.SetInputDtype(0, ge::DT_FLOAT);
    executor.SetInputDtype(1, ge::DT_FLOAT);
    executor.SetOutputDtype(0, ge::DT_FLOAT);
    executor.SetSocVersion("ascend950");
    EXPECT_EQ(executor.RunTiling(), ge::GRAPH_SUCCESS);
}
