/**
 * Copyright (c) 2026 Huawei Technologies Co., Ltd.
 * This program is free software, you can redistribute it and/or modify it
 * under the terms and conditions of the CANN Open Software License Agreement
 * Version 2.0 (the "License").
 * See LICENSE in the root of the software repository for the full text of the License.
 */

/**
 * matmul_bf16 Tiling UT 测试
 *
 * 测试对象: MatmulTilingSwat::GetTilingData()
 * 测试范围: 迭代一核心路径 — 标准对齐 shape 的 tiling 输出正确性
 *
 * 验证点:
 *  1. TilingData 字段完整性 (m/n/k/baseM/baseN/baseK/usedCoreNum/kL1/l0cDB 全部有值)
 *  2. 对齐约束 (baseM/baseN/baseK 16 对齐, kL1 是 baseK 整数倍)
 *  3. 内存容量约束 (L1 双缓冲容量, L0C 容量)
 *  4. 核数约束 (usedCoreNum <= aicNum 且 > 0)
 *  5. 典型 shape 的 tiling 输出合理性
 */

#include <gtest/gtest.h>
#include <cstdint>
#include <cmath>
#include <string>
#include <iostream>

#include "tiling/matmul_tiling.h"
#include "tiling/matmul_tiling_data.h"
#include "tiling/matmul_tiling_base.h"
#include "utils/matmul_tiling_constant.h"
#include "platform/platform_ascendc.h"

// ============================================================================
// 辅助函数：从 PlatformAscendCManager 获取当前设备的硬件参数
// ============================================================================

struct DeviceHardwareInfo {
    uint32_t aicNum;
    uint64_t l1Size;
    uint64_t l0aSize;
    uint64_t l0bSize;
    uint64_t l0cSize;
};

DeviceHardwareInfo GetDeviceHardwareInfo() {
    DeviceHardwareInfo info;
    auto ascendcPlatform = platform_ascendc::PlatformAscendCManager::GetInstance();
    info.aicNum = ascendcPlatform->GetCoreNumAic();
    ascendcPlatform->GetCoreMemSize(platform_ascendc::CoreMemType::L1, info.l1Size);
    ascendcPlatform->GetCoreMemSize(platform_ascendc::CoreMemType::L0_A, info.l0aSize);
    ascendcPlatform->GetCoreMemSize(platform_ascendc::CoreMemType::L0_B, info.l0bSize);
    ascendcPlatform->GetCoreMemSize(platform_ascendc::CoreMemType::L0_C, info.l0cSize);
    return info;
}

// ============================================================================
// 辅助函数：CeilDiv / Align (Host 端版本, 与 common_utils.h 一致)
// ============================================================================

uint64_t CeilDiv(uint64_t a, uint64_t b) {
    if (b == 0) return a;
    return a / b + static_cast<uint64_t>(a % b != 0);
}

uint64_t Align(uint64_t a, uint64_t b) {
    return CeilDiv(a, b) * b;
}

uint64_t FloorAlign(uint64_t a, uint64_t b) {
    if (b == 0) return a;
    return a / b * b;
}

// ============================================================================
// Tiling 通用验证函数
// ============================================================================

void ValidateTilingDataBasic(const MatmulTilingData& td, uint64_t m, uint64_t n, uint64_t k) {
    // 1. 字段完整性：m/n/k 必须与输入一致
    EXPECT_EQ(td.m, static_cast<uint32_t>(m)) << "TilingData.m 不匹配";
    EXPECT_EQ(td.n, static_cast<uint32_t>(n)) << "TilingData.n 不匹配";
    EXPECT_EQ(td.k, static_cast<uint32_t>(k)) << "TilingData.k 不匹配";

    // 2. 核心字段不为零
    EXPECT_GT(td.baseM, 0u) << "baseM 不能为 0";
    EXPECT_GT(td.baseN, 0u) << "baseN 不能为 0";
    EXPECT_GT(td.baseK, 0u) << "baseK 不能为 0";
    EXPECT_GT(td.usedCoreNum, 0u) << "usedCoreNum 不能为 0";
    EXPECT_GT(td.kL1, 0u) << "kL1 不能为 0";

    // 3. 16 对齐约束
    EXPECT_EQ(td.baseM % BASIC_BLOCK_SIZE_16, 0u) << "baseM 应 16 对齐";
    EXPECT_EQ(td.baseN % BASIC_BLOCK_SIZE_16, 0u) << "baseN 应 16 对齐";
    EXPECT_EQ(td.baseK % BASIC_BLOCK_SIZE_16, 0u) << "baseK 应 16 对齐";

    // 4. kL1 是 baseK 整数倍
    EXPECT_EQ(td.kL1 % td.baseK, 0u) << "kL1 应是 baseK 的整数倍";

    // 5. 核数 <= aicNum
    auto hw = GetDeviceHardwareInfo();
    EXPECT_LE(td.usedCoreNum, hw.aicNum) << "usedCoreNum 不能超过 aicNum";

    // 6. l0cDB 只能是 1 或 2
    EXPECT_TRUE(td.l0cDB == 1 || td.l0cDB == 2) << "l0cDB 只能是 1 或 2";

    // 7. l1BufferNum 应为 2（双缓冲）
    EXPECT_EQ(td.l1BufferNum, 2) << "NO_FULL_LOAD_MODE l1BufferNum 应为 2";
}

void ValidateL1Capacity(const MatmulTilingData& td) {
    auto hw = GetDeviceHardwareInfo();
    // L1 双缓冲容量约束: (baseM + baseN) * kL1 * sizeof(bf16) * 2 <= L1_SIZE
    uint64_t halfL1 = hw.l1Size / DB_SIZE;
    uint64_t aL1Occupied = static_cast<uint64_t>(td.baseM) * td.kL1 * DATA_SIZE_FP16;
    uint64_t bL1Occupied = static_cast<uint64_t>(td.baseN) * td.kL1 * DATA_SIZE_FP16;
    uint64_t totalHalfL1 = aL1Occupied + bL1Occupied;
    EXPECT_LE(totalHalfL1, halfL1)
        << "L1 半区超限: baseM=" << td.baseM << ", baseN=" << td.baseN
        << ", kL1=" << td.kL1 << ", 占用=" << totalHalfL1 << " > 半区=" << halfL1;
}

void ValidateL0CCapacity(const MatmulTilingData& td) {
    auto hw = GetDeviceHardwareInfo();
    // L0C 容量: baseM * baseN * sizeof(fp32) * l0cDB <= L0C_SIZE
    uint64_t l0cOccupied = static_cast<uint64_t>(td.baseM) * td.baseN * DATA_SIZE_FP32 * td.l0cDB;
    EXPECT_LE(l0cOccupied, hw.l0cSize)
        << "L0C 超限: baseM=" << td.baseM << ", baseN=" << td.baseN
        << ", l0cDB=" << td.l0cDB << ", 占用=" << l0cOccupied << " > L0C=" << hw.l0cSize;
}

void ValidateL0ACapacity(const MatmulTilingData& td) {
    auto hw = GetDeviceHardwareInfo();
    // L0A 双缓冲: baseM * baseK * sizeof(bf16) * 2 <= L0A_SIZE
    uint64_t l0aOccupied = static_cast<uint64_t>(td.baseM) * td.baseK * DATA_SIZE_FP16 * DB_SIZE;
    EXPECT_LE(l0aOccupied, hw.l0aSize)
        << "L0A 超限: baseM=" << td.baseM << ", baseK=" << td.baseK
        << ", 占用=" << l0aOccupied << " > L0A=" << hw.l0aSize;
}

void ValidateL0BCapacity(const MatmulTilingData& td) {
    auto hw = GetDeviceHardwareInfo();
    // L0B 双缓冲: baseN * baseK * sizeof(bf16) * 2 <= L0B_SIZE
    uint64_t l0bOccupied = static_cast<uint64_t>(td.baseN) * td.baseK * DATA_SIZE_FP16 * DB_SIZE;
    EXPECT_LE(l0bOccupied, hw.l0bSize)
        << "L0B 超限: baseN=" << td.baseN << ", baseK=" << td.baseK
        << ", 占用=" << l0bOccupied << " > L0B=" << hw.l0bSize;
}

// ============================================================================
// 迭代一核心路径: 标准对齐 shape Tiling 测试
// ============================================================================

class MatmulTilingTest : public ::testing::Test {
protected:
    MatmulTilingSwat tilingEngine;
    MatmulTilingData tilingData;

    void RunTiling(uint64_t m, uint64_t n, uint64_t k) {
        tilingData = {};
        tilingEngine.GetTilingData(m, n, k, tilingData);
    }
};

// ---- T1: 小尺寸 16 对齐 (16x16x16) ----
TEST_F(MatmulTilingTest, T1_SmallAligned_16x16x16) {
    RunTiling(16, 16, 16);
    ValidateTilingDataBasic(tilingData, 16, 16, 16);
    ValidateL1Capacity(tilingData);
    ValidateL0CCapacity(tilingData);
    ValidateL0ACapacity(tilingData);
    ValidateL0BCapacity(tilingData);

    // 验证 baseM <= Align(m, 16) = 16
    EXPECT_LE(tilingData.baseM, 16u);
    EXPECT_LE(tilingData.baseN, 16u);
}

// ---- T2: 中等尺寸 16 对齐 (64x64x64) ----
TEST_F(MatmulTilingTest, T2_MediumAligned_64x64x64) {
    RunTiling(64, 64, 64);
    ValidateTilingDataBasic(tilingData, 64, 64, 64);
    ValidateL1Capacity(tilingData);
    ValidateL0CCapacity(tilingData);
    ValidateL0ACapacity(tilingData);
    ValidateL0BCapacity(tilingData);

    // baseM/baseN 应 <= min(Align(m,16), 256) 
    EXPECT_LE(tilingData.baseM, 256u);
    EXPECT_LE(tilingData.baseN, 256u);
}

// ---- T3: 标准参考 shape (256x256x256) — DESIGN.md 典型 shape ----
TEST_F(MatmulTilingTest, T3_StandardRef_256x256x256) {
    RunTiling(256, 256, 256);
    ValidateTilingDataBasic(tilingData, 256, 256, 256);
    ValidateL1Capacity(tilingData);
    ValidateL0CCapacity(tilingData);
    ValidateL0ACapacity(tilingData);
    ValidateL0BCapacity(tilingData);

    // 对齐 shape 256x256: baseM/baseN 应 16 对齐且 <= Align(m,16)=256
    // 注意: Tiling 引擎根据核数动态切分，baseM/baseN 可能 != 256
    EXPECT_EQ(tilingData.baseM % BASIC_BLOCK_SIZE_16, 0u);
    EXPECT_EQ(tilingData.baseN % BASIC_BLOCK_SIZE_16, 0u);
    EXPECT_LE(tilingData.baseM, 256u);
    EXPECT_LE(tilingData.baseN, 256u);

    // 验证 kL1 = baseK * stepK，且 stepK >= 1
    EXPECT_GE(tilingData.kL1, tilingData.baseK);
}

// ---- T4: M≠N 非对称矩阵 (32x64x128) ----
TEST_F(MatmulTilingTest, T4_Asymmetric_32x64x128) {
    RunTiling(32, 64, 128);
    ValidateTilingDataBasic(tilingData, 32, 64, 128);
    ValidateL1Capacity(tilingData);
    ValidateL0CCapacity(tilingData);
    ValidateL0ACapacity(tilingData);
    ValidateL0BCapacity(tilingData);
}

// ---- T5: 大 M 小 N (512x32x64) — 小 N 场景核数不多 ----
TEST_F(MatmulTilingTest, T5_LargeMSmallN_512x32x64) {
    RunTiling(512, 32, 64);
    ValidateTilingDataBasic(tilingData, 512, 32, 64);
    ValidateL1Capacity(tilingData);
    ValidateL0CCapacity(tilingData);
    ValidateL0ACapacity(tilingData);
    ValidateL0BCapacity(tilingData);
}

// ---- T6: 大 K 验证 fp32 累加 kL1 切分 (128x128x1024) ----
TEST_F(MatmulTilingTest, T6_LargeK_128x128x1024) {
    RunTiling(128, 128, 1024);
    ValidateTilingDataBasic(tilingData, 128, 128, 1024);
    ValidateL1Capacity(tilingData);
    ValidateL0CCapacity(tilingData);
    ValidateL0ACapacity(tilingData);
    ValidateL0BCapacity(tilingData);

    // K 很大时，kL1 >= baseK（K-L1 流式切分）
    // 注意: kL1 可能 >= k（因为 kL1 = baseK * stepK，stepK 由 L1 预算决定）
    EXPECT_GE(tilingData.kL1, tilingData.baseK);
    // baseK <= k（baseK 不超过总 K）
    EXPECT_LE(tilingData.baseK, 1024u);
}

// ---- T7: 非对齐 shape (3x5x4) — spec.yaml boundary 标准矩阵乘法 ----
TEST_F(MatmulTilingTest, T7_NonAligned_3x5x4) {
    RunTiling(3, 5, 4);
    ValidateTilingDataBasic(tilingData, 3, 5, 4);
    ValidateL1Capacity(tilingData);
    ValidateL0CCapacity(tilingData);
    ValidateL0ACapacity(tilingData);
    ValidateL0BCapacity(tilingData);

    // 非对齐 shape 的 baseM/baseN 应对齐到 16（Tiling 兜底对齐）
    EXPECT_EQ(tilingData.baseM % BASIC_BLOCK_SIZE_16, 0u);
    EXPECT_EQ(tilingData.baseN % BASIC_BLOCK_SIZE_16, 0u);
    EXPECT_EQ(tilingData.baseK % BASIC_BLOCK_SIZE_16, 0u);
}

// ---- T8: 极小 shape (1x1x1) — 最小合法输入 ----
TEST_F(MatmulTilingTest, T8_Minimal_1x1x1) {
    RunTiling(1, 1, 1);
    ValidateTilingDataBasic(tilingData, 1, 1, 1);
    // 最小 shape 的 baseM/baseN/baseK 应至少为 16（16 对齐兜底）
    EXPECT_GE(tilingData.baseM, 16u);
    EXPECT_GE(tilingData.baseN, 16u);
    EXPECT_GE(tilingData.baseK, 16u);
}

// ---- T9: 较大 shape (128x256x256) — spec L0_005 对应 ----
TEST_F(MatmulTilingTest, T9_LargeShape_128x256x256) {
    RunTiling(128, 256, 256);
    ValidateTilingDataBasic(tilingData, 128, 256, 256);
    ValidateL1Capacity(tilingData);
    ValidateL0CCapacity(tilingData);
    ValidateL0ACapacity(tilingData);
    ValidateL0BCapacity(tilingData);
}

// ---- T10: dbL0c 双缓冲验证 — 小 baseM*baseN 场景 ----
TEST_F(MatmulTilingTest, T10_DbL0cDoubleBuffer_SmallBase) {
    RunTiling(16, 16, 16);
    // 小 shape: baseM*baseN = 16*16 = 256, 
    // L0C 双缓冲条件: baseM*baseN*4*2 <= L0C_SIZE
    // 256*4*2 = 2048 <= 262144 → l0cDB 应为 2
    auto hw = GetDeviceHardwareInfo();
    uint64_t l0cNeeded = static_cast<uint64_t>(tilingData.baseM) * tilingData.baseN * DATA_SIZE_FP32 * DB_SIZE;
    if (l0cNeeded <= hw.l0cSize) {
        EXPECT_EQ(tilingData.l0cDB, 2) << "小 shape 应启用 L0C 双缓冲";
    }
}

// ============================================================================
// TilingData 结构体测试
// ============================================================================

class TilingDataStructTest : public ::testing::Test {};

// ---- S1: MatmulTilingData 默认初始化全为零/1 ----
TEST_F(TilingDataStructTest, S1_DefaultInitialization) {
    MatmulTilingData td;
    EXPECT_EQ(td.m, 0u);
    EXPECT_EQ(td.n, 0u);
    EXPECT_EQ(td.k, 0u);
    EXPECT_EQ(td.baseM, 0u);
    EXPECT_EQ(td.baseN, 0u);
    EXPECT_EQ(td.baseK, 0u);
    EXPECT_EQ(td.usedCoreNum, 0u);
    EXPECT_EQ(td.mBaseTailSplitCnt, 1u);
    EXPECT_EQ(td.nBaseTailSplitCnt, 1u);
    EXPECT_EQ(td.l0cDB, 1);
    EXPECT_EQ(td.l1BufferNum, 0);
}

// ---- S2: MatmulTilingData 8字节对齐验证 ----
TEST_F(TilingDataStructTest, S2_Alignas8Alignment) {
    EXPECT_EQ(sizeof(MatmulTilingData) % 8, 0u)
        << "MatmulTilingData 应 8 字节对齐, 实际 size=" << sizeof(MatmulTilingData);
}

// ---- S3: MatmulTilingData 字段赋值正确性 ----
TEST_F(TilingDataStructTest, S3_FieldAssignment) {
    MatmulTilingData td;
    td = {};  // 零初始化
    td.m = 256;
    td.n = 256;
    td.k = 256;
    td.baseM = 256;
    td.baseN = 256;
    td.baseK = 64;
    td.kL1 = 128;
    td.usedCoreNum = 4;
    td.l1BufferNum = 2;
    td.l0cDB = 1;

    EXPECT_EQ(td.m, 256u);
    EXPECT_EQ(td.n, 256u);
    EXPECT_EQ(td.k, 256u);
    EXPECT_EQ(td.baseM, 256u);
    EXPECT_EQ(td.baseN, 256u);
    EXPECT_EQ(td.baseK, 64u);
    EXPECT_EQ(td.kL1, 128u);
    EXPECT_EQ(td.usedCoreNum, 4u);
    EXPECT_EQ(td.l1BufferNum, 2);
    EXPECT_EQ(td.l0cDB, 1);
}