#include <gtest/gtest.h>
#include <iostream>
#include "infershape_context_faker.h"
#include "infershape_case_executor.h"

class SamplePermuteCustomInfershape : public testing::Test {
protected:
    static void SetUpTestCase()
    {
        std::cout << "SamplePermuteCustomInfershape SetUp" << std::endl;
    }

    static void TearDownTestCase()
    {
        std::cout << "SamplePermuteCustomInfershape TearDown" << std::endl;
    }
};

// Basic 2D: input [64, 32] -> output [32, 64]
TEST_F(SamplePermuteCustomInfershape, infershape_2d_basic)
{
    gert::InfershapeContextPara infershapeContextPara(
        "SamplePermuteCustom",
        {
            {{{64, 32}, {64, 32}}, ge::DT_FLOAT, ge::FORMAT_ND},   // x
        },
        {
            {{{}, {}}, ge::DT_UINT8, ge::FORMAT_ND},   // y (to be inferred)
        });
    std::vector<std::vector<int64_t>> expectOutputShape = {
        {32, 64},   // y shape: transposed
    };
    ExecuteTestCase(infershapeContextPara, ge::GRAPH_SUCCESS, expectOutputShape);
}

// Square matrix: input [128, 128] -> output [128, 128]
TEST_F(SamplePermuteCustomInfershape, infershape_square)
{
    gert::InfershapeContextPara infershapeContextPara(
        "SamplePermuteCustom",
        {
            {{{128, 128}, {128, 128}}, ge::DT_FLOAT, ge::FORMAT_ND},   // x
        },
        {
            {{{}, {}}, ge::DT_UINT8, ge::FORMAT_ND},   // y (to be inferred)
        });
    std::vector<std::vector<int64_t>> expectOutputShape = {
        {128, 128},   // y shape: transposed (same for square)
    };
    ExecuteTestCase(infershapeContextPara, ge::GRAPH_SUCCESS, expectOutputShape);
}

// Tall matrix with bf16: input [1024, 8] -> output [8, 1024]
TEST_F(SamplePermuteCustomInfershape, infershape_tall_bf16)
{
    gert::InfershapeContextPara infershapeContextPara(
        "SamplePermuteCustom",
        {
            {{{1024, 8}, {1024, 8}}, ge::DT_BF16, ge::FORMAT_ND},   // x
        },
        {
            {{{}, {}}, ge::DT_UINT8, ge::FORMAT_ND},   // y (to be inferred)
        });
    std::vector<std::vector<int64_t>> expectOutputShape = {
        {8, 1024},   // y shape: transposed
    };
    ExecuteTestCase(infershapeContextPara, ge::GRAPH_SUCCESS, expectOutputShape);
}
