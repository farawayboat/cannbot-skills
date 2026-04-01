#include <gtest/gtest.h>
#include <iostream>
#include "infershape_context_faker.h"
#include "infershape_case_executor.h"

class AddRmsNormCustomInfershape : public testing::Test {
protected:
    static void SetUpTestCase()
    {
        std::cout << "AddRmsNormCustomInfershape SetUp" << std::endl;
    }

    static void TearDownTestCase()
    {
        std::cout << "AddRmsNormCustomInfershape TearDown" << std::endl;
    }
};

// Basic 2D shape: y and x match input, rstd is [outerSize, 1]
TEST_F(AddRmsNormCustomInfershape, infershape_2d_basic)
{
    gert::InfershapeContextPara infershapeContextPara(
        "AddRmsNormCustom",
        {
            {{{2, 128}, {2, 128}}, ge::DT_FLOAT16, ge::FORMAT_ND},   // x1
            {{{2, 128}, {2, 128}}, ge::DT_FLOAT16, ge::FORMAT_ND},   // x2
            {{{128}, {128}}, ge::DT_FLOAT16, ge::FORMAT_ND},          // gamma
        },
        {
            {{{}, {}}, ge::DT_FLOAT16, ge::FORMAT_ND},   // y (to be inferred)
            {{{}, {}}, ge::DT_FLOAT, ge::FORMAT_ND},      // rstd (to be inferred)
            {{{}, {}}, ge::DT_FLOAT16, ge::FORMAT_ND},   // x (to be inferred)
        });
    std::vector<std::vector<int64_t>> expectOutputShape = {
        {2, 128},   // y shape
        {2, 1},     // rstd shape
        {2, 128},   // x shape
    };
    ExecuteTestCase(infershapeContextPara, ge::GRAPH_SUCCESS, expectOutputShape);
}

// 3D shape: batch + seq_len + hidden_size
TEST_F(AddRmsNormCustomInfershape, infershape_3d_basic)
{
    gert::InfershapeContextPara infershapeContextPara(
        "AddRmsNormCustom",
        {
            {{{4, 16, 256}, {4, 16, 256}}, ge::DT_FLOAT16, ge::FORMAT_ND},
            {{{4, 16, 256}, {4, 16, 256}}, ge::DT_FLOAT16, ge::FORMAT_ND},
            {{{256}, {256}}, ge::DT_FLOAT16, ge::FORMAT_ND},
        },
        {
            {{{}, {}}, ge::DT_FLOAT16, ge::FORMAT_ND},
            {{{}, {}}, ge::DT_FLOAT, ge::FORMAT_ND},
            {{{}, {}}, ge::DT_FLOAT16, ge::FORMAT_ND},
        });
    std::vector<std::vector<int64_t>> expectOutputShape = {
        {4, 16, 256},
        {4, 16, 1},
        {4, 16, 256},
    };
    ExecuteTestCase(infershapeContextPara, ge::GRAPH_SUCCESS, expectOutputShape);
}

// Large 3D shape
TEST_F(AddRmsNormCustomInfershape, infershape_3d_large)
{
    gert::InfershapeContextPara infershapeContextPara(
        "AddRmsNormCustom",
        {
            {{{8, 512, 4096}, {8, 512, 4096}}, ge::DT_FLOAT16, ge::FORMAT_ND},
            {{{8, 512, 4096}, {8, 512, 4096}}, ge::DT_FLOAT16, ge::FORMAT_ND},
            {{{4096}, {4096}}, ge::DT_FLOAT16, ge::FORMAT_ND},
        },
        {
            {{{}, {}}, ge::DT_FLOAT16, ge::FORMAT_ND},
            {{{}, {}}, ge::DT_FLOAT, ge::FORMAT_ND},
            {{{}, {}}, ge::DT_FLOAT16, ge::FORMAT_ND},
        });
    std::vector<std::vector<int64_t>> expectOutputShape = {
        {8, 512, 4096},
        {8, 512, 1},
        {8, 512, 4096},
    };
    ExecuteTestCase(infershapeContextPara, ge::GRAPH_SUCCESS, expectOutputShape);
}

// 1D edge case (single row)
TEST_F(AddRmsNormCustomInfershape, infershape_1d)
{
    gert::InfershapeContextPara infershapeContextPara(
        "AddRmsNormCustom",
        {
            {{{64}, {64}}, ge::DT_FLOAT16, ge::FORMAT_ND},
            {{{64}, {64}}, ge::DT_FLOAT16, ge::FORMAT_ND},
            {{{64}, {64}}, ge::DT_FLOAT16, ge::FORMAT_ND},
        },
        {
            {{{}, {}}, ge::DT_FLOAT16, ge::FORMAT_ND},
            {{{}, {}}, ge::DT_FLOAT, ge::FORMAT_ND},
            {{{}, {}}, ge::DT_FLOAT16, ge::FORMAT_ND},
        });
    std::vector<std::vector<int64_t>> expectOutputShape = {
        {64},
        {1},
        {64},
    };
    ExecuteTestCase(infershapeContextPara, ge::GRAPH_SUCCESS, expectOutputShape);
}
