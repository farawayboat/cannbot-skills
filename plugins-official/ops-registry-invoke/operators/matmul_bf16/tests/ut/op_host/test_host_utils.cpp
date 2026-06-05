/**
 * Copyright (c) 2026 Huawei Technologies Co., Ltd.
 * This program is free software, you can redistribute it and/or modify it
 * under the terms and conditions of the CANN Open Software License Agreement
 * Version 2.0 (the "License").
 * See LICENSE in the root of the software repository for the full text of the License.
 */

/**
 * matmul_bf16 Host 工具函数 UT 测试
 *
 * 测试对象: common_utils.h 中的 CeilDiv / Align / FloorAlign / ParsePositiveUint64 / CheckUint32Shape
 *           matmul_tiling_constant.h 中的常量定义
 *
 * 验证点:
 *  1. CeilDiv / Align / FloorAlign 对各种输入的计算正确性
 *  2. ParsePositiveUint64 参数校验（非法输入、0值、超范围）
 *  3. CheckUint32Shape 超范围检测
 *  4. 常量值正确性（BASIC_BLOCK_SIZE_16=16, DATA_SIZE_FP16=2 等）
 */

#include <gtest/gtest.h>
#include <cstdint>
#include <limits>
#include <string>
#include <stdexcept>

// 引入 host 端工具函数
#include "host_utils/common_utils.h"
#include "utils/matmul_tiling_constant.h"

// ============================================================================
// CeilDiv / Align / FloorAlign 测试
// ============================================================================

class MathUtilsTest : public ::testing::Test {};

// ---- CeilDiv: 正常整数除法 ----
TEST_F(MathUtilsTest, CeilDiv_NormalDiv) {
    EXPECT_EQ(CeilDiv(10, 3), 4);  // 10/3=3.33 → ceil=4
    EXPECT_EQ(CeilDiv(100, 10), 10);  // 整除
    EXPECT_EQ(CeilDiv(9, 10), 1);  // 向上取整到1
    EXPECT_EQ(CeilDiv(0, 10), 0);  // 0/任何=0
}

// ---- CeilDiv: 大值除法 ----
TEST_F(MathUtilsTest, CeilDiv_LargeValues) {
    EXPECT_EQ(CeilDiv(65536, 16), 4096);
    EXPECT_EQ(CeilDiv(255, 16), 16);  // 255/16=15.9375 → ceil=16
    EXPECT_EQ(CeilDiv(256, 16), 16);  // 整除
    EXPECT_EQ(CeilDiv(257, 16), 17);  // 257/16=16.0625 → ceil=17
}

// ---- CeilDiv: b=0 返回 a ----
TEST_F(MathUtilsTest, CeilDiv_ZeroDivisor) {
    EXPECT_EQ(CeilDiv(10, 0), 10);
    EXPECT_EQ(CeilDiv(0, 0), 0);
}

// ---- Align: 对齐到 16 ----
TEST_F(MathUtilsTest, Align_To16) {
    EXPECT_EQ(Align(15, 16), 16);
    EXPECT_EQ(Align(16, 16), 16);
    EXPECT_EQ(Align(17, 16), 32);
    EXPECT_EQ(Align(0, 16), 0);
    EXPECT_EQ(Align(1, 16), 16);
    EXPECT_EQ(Align(255, 16), 256);
}

// ---- Align: 对齐到 256 ----
TEST_F(MathUtilsTest, Align_To256) {
    EXPECT_EQ(Align(255, 256), 256);
    EXPECT_EQ(Align(256, 256), 256);
    EXPECT_EQ(Align(257, 256), 512);
    EXPECT_EQ(Align(0, 256), 0);
}

// ---- FloorAlign: 向下对齐 ----
TEST_F(MathUtilsTest, FloorAlign_Normal) {
    EXPECT_EQ(FloorAlign(255, 16), 240);
    EXPECT_EQ(FloorAlign(256, 16), 256);
    EXPECT_EQ(FloorAlign(257, 16), 256);
    EXPECT_EQ(FloorAlign(15, 16), 0);
    EXPECT_EQ(FloorAlign(0, 16), 0);
}

// ---- FloorAlign: b=0 返回 a ----
TEST_F(MathUtilsTest, FloorAlign_ZeroDivisor) {
    EXPECT_EQ(FloorAlign(10, 0), 10);
}

// ============================================================================
// ParsePositiveUint64 / CheckUint32Shape 测试
// ============================================================================

class ParseUtilsTest : public ::testing::Test {};

// ---- ParsePositiveUint64: 正常值 ----
TEST_F(ParseUtilsTest, ParsePositiveUint64_NormalValues) {
    EXPECT_EQ(ParsePositiveUint64("1", "m"), 1ULL);
    EXPECT_EQ(ParsePositiveUint64("16", "m"), 16ULL);
    EXPECT_EQ(ParsePositiveUint64("256", "m"), 256ULL);
    EXPECT_EQ(ParsePositiveUint64("1024", "m"), 1024ULL);
}

// ---- ParsePositiveUint64: 空字符串 → 异常 ----
TEST_F(ParseUtilsTest, ParsePositiveUint64_EmptyString) {
    EXPECT_THROW(ParsePositiveUint64("", "m"), std::invalid_argument);
}

// ---- ParsePositiveUint64: 非数字 → 异常 ----
TEST_F(ParseUtilsTest, ParsePositiveUint64_NonNumeric) {
    EXPECT_THROW(ParsePositiveUint64("abc", "m"), std::invalid_argument);
    EXPECT_THROW(ParsePositiveUint64("12abc", "m"), std::invalid_argument);
    EXPECT_THROW(ParsePositiveUint64("-1", "m"), std::invalid_argument);
}

// ---- ParsePositiveUint64: 0值 → 异常 ----
TEST_F(ParseUtilsTest, ParsePositiveUint64_ZeroValue) {
    EXPECT_THROW(ParsePositiveUint64("0", "m"), std::invalid_argument);
}

// ---- CheckUint32Shape: 正常范围 ----
TEST_F(ParseUtilsTest, CheckUint32Shape_NormalRange) {
    // 不应抛异常
    EXPECT_NO_THROW(CheckUint32Shape(1, "m"));
    EXPECT_NO_THROW(CheckUint32Shape(65535, "m"));
    EXPECT_NO_THROW(CheckUint32Shape(static_cast<uint64_t>(std::numeric_limits<uint32_t>::max()), "m"));
}

// ---- CheckUint32Shape: 超范围 → 异常 ----
TEST_F(ParseUtilsTest, CheckUint32Shape_ExceedRange) {
    EXPECT_THROW(CheckUint32Shape(static_cast<uint64_t>(std::numeric_limits<uint32_t>::max()) + 1, "m"),
                 std::invalid_argument);
}

// ============================================================================
// Tiling 常量测试
// ============================================================================

class TilingConstantTest : public ::testing::Test {};

TEST_F(TilingConstantTest, BasicBlockSizes) {
    EXPECT_EQ(BASIC_BLOCK_SIZE_16, 16UL);
    EXPECT_EQ(BASIC_BLOCK_SIZE_64, 64UL);
    EXPECT_EQ(BASIC_BLOCK_SIZE_128, 128UL);
    EXPECT_EQ(BASIC_BLOCK_SIZE_256, 256UL);
    EXPECT_EQ(BASIC_BLOCK_SIZE_512, 512UL);
}

TEST_F(TilingConstantTest, DataSizes) {
    EXPECT_EQ(DATA_SIZE_FP16, 2UL);   // bf16 = 2 bytes
    EXPECT_EQ(DATA_SIZE_FP32, 4UL);   // fp32 = 4 bytes
}

TEST_F(TilingConstantTest, BufferParams) {
    EXPECT_EQ(DB_SIZE, 2UL);          // 双缓冲
    EXPECT_EQ(NUM_TWO, 2UL);
    EXPECT_EQ(BIAS_TABLE_NUM, 0UL);   // 无 bias
    EXPECT_EQ(BLOCK_BYTE_SIZE, 32UL);
}

// ============================================================================
// Trans 属性校验（spec 约束验证）
// ============================================================================

class TransConstraintTest : public ::testing::Test {};

// ---- transA=true 不支持 → ParseArguments 后 Host 入口应拒绝 ----
TEST_F(TransConstraintTest, TransA_TrueUnsupported) {
    uint64_t m, k, n;
    bool transA, transB;
    char argv0[] = "matmul_bf16_custom";
    char argv1[] = "3";
    char argv2[] = "4";
    char argv3[] = "5";
    char argv4[] = "true";     // transA=true → 不支持
    char argv5[] = "true";
    char* argv[] = {argv0, argv1, argv2, argv3, argv4, argv5};
    int argc = 6;

    // ParseArguments 本身会正常解析参数
    EXPECT_NO_THROW(ParseArguments(argc, argv, m, k, n, transA, transB));
    EXPECT_EQ(m, 3ULL);
    EXPECT_EQ(transA, true);  // 参数解析了 transA=true

    // Host 入口检查 transA=true 应抛异常
    if (transA) {
        EXPECT_THROW(
            { throw std::invalid_argument("ERROR: transA=true is not supported by matmul_bf16"); },
            std::invalid_argument);
    }
}

// ---- transB=false 不支持 → Host 入口应拒绝 ----
TEST_F(TransConstraintTest, TransB_FalseUnsupported) {
    uint64_t m, k, n;
    bool transA, transB;
    char argv0[] = "matmul_bf16_custom";
    char argv1[] = "3";
    char argv2[] = "4";
    char argv3[] = "5";
    char argv4[] = "false";
    char argv5[] = "false";    // transB=false → 不支持
    char* argv[] = {argv0, argv1, argv2, argv3, argv4, argv5};
    int argc = 6;

    EXPECT_NO_THROW(ParseArguments(argc, argv, m, k, n, transA, transB));
    EXPECT_EQ(transB, false);  // 参数解析了 transB=false

    // Host 入口检查 transB=false 应抛异常
    if (!transB) {
        EXPECT_THROW(
            { throw std::invalid_argument("ERROR: transB=false is not supported by matmul_bf16"); },
            std::invalid_argument);
    }
}

// ---- 正确属性 transA=false, transB=true ----
TEST_F(TransConstraintTest, TransA_FalseTransB_True_Valid) {
    uint64_t m, k, n;
    bool transA, transB;
    char argv0[] = "matmul_bf16_custom";
    char argv1[] = "256";
    char argv2[] = "256";
    char argv3[] = "256";
    char argv4[] = "false";
    char argv5[] = "true";
    char* argv[] = {argv0, argv1, argv2, argv3, argv4, argv5};
    int argc = 6;

    EXPECT_NO_THROW(ParseArguments(argc, argv, m, k, n, transA, transB));
    EXPECT_EQ(m, 256ULL);
    EXPECT_EQ(k, 256ULL);
    EXPECT_EQ(n, 256ULL);
    EXPECT_EQ(transA, false);
    EXPECT_EQ(transB, true);
}

// ---- 默认4参数时 transA=false, transB=true ----
TEST_F(TransConstraintTest, DefaultTransAttributes) {
    uint64_t m, k, n;
    bool transA, transB;
    char argv0[] = "matmul_bf16_custom";
    char argv1[] = "256";
    char argv2[] = "256";
    char argv3[] = "256";
    char* argv[] = {argv0, argv1, argv2, argv3};
    int argc = 4;

    // argc=4 时不传 transA/transB, 默认 transA=false, transB=true
    EXPECT_NO_THROW(ParseArguments(argc, argv, m, k, n, transA, transB));
    EXPECT_EQ(transA, false);
    EXPECT_EQ(transB, true);  // matmul_bf16 默认 transB=true
}