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
 * \file kernel_{{OPS_NAME}}.cpp
 * \brief {{OPS_NAME}} kernel implementation
 */

// TODO: 根据 {{REQUIREMENT_NAME}} 需求实现 kernel 函数
// 参考文档: DevelopmentRequirement/{{PROJECT_NAME}}.md
// 提示: 
//   1. 使用 Ascend C API 或 Tensor API 实现算子逻辑
//   2. 参考 /tensor-api-knowledge 了解 API 使用方法
//   3. 使用 /ascendc-kernel-develop-workflow skill 进行系统化开发

/**
 * @brief {{OPS_NAME}} kernel launch 函数
 * @param deviceInput0 设备侧输入数据 0
 * @param deviceInput1 设备侧输入数据 1
 * @param deviceOutput 设备侧输出数据
 * @param m 矩阵 A 的行数
 * @param k 矩阵 A 的列数 / 矩阵 B 的行数
 * @param n 矩阵 B 的列数
 * @param stream ACL stream
 * @return 0 表示成功，非 0 表示失败
 */
int {{OPS_NAME}}KernelLaunch(
    uint8_t* deviceInput0,
    uint8_t* deviceInput1,
    uint8_t* deviceOutput,
    int m, int k, int n,
    void* stream
) {
    // TODO: 实现算子逻辑
    // 提示:
    //   1. 使用 Ascend C API 进行数据搬运和计算
    //   2. 参考官方示例: asc-devkit/examples/
    //   3. 使用 AscendC::printf 调试（仅限调试时使用）
    
    return 0;  // 占位返回值
}
