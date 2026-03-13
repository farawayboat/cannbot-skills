# ----------------------------------------------------------------------------------------------------------
# Copyright (c) 2025 Huawei Technologies Co., Ltd.
# This program is free software, you can redistribute it and/or modify it under the terms and conditions of
# CANN Open Software License Agreement Version 2.0 (the "License").
# Please refer to the License for details. You may not use this file except in compliance with the License.
# THIS SOFTWARE IS PROVIDED ON AN "AS IS" BASIS, WITHOUT WARRANTIES OF ANY KIND, EITHER EXPRESS OR IMPLIED,
# INCLUDING BUT NOT LIMITED TO NON-INFRINGEMENT, MERCHANTABILITY, OR FITNESS FOR A PARTICULAR PURPOSE.
# See LICENSE in the root of the software repository for the full text of the License.
# ----------------------------------------------------------------------------------------------------------

cmake_minimum_required(VERSION 3.16.0)
project(add_example_op_prj)
find_package(ASC REQUIRED)

# =============================================================================
# 架构代际配置
# 参考: skills/ascendc-npu-arch/references/npu-arch-guide.md
#
# arch32 (通用架构): DAV_1001, DAV_2002, DAV_2201, DAV_3002
#   - Ascend910, Ascend310P, Ascend910B, Ascend910_93, Ascend310B
#   - 使用 add_example_arch32.cpp (标准 AscendC 实现)
#
# arch35 (Ascend950架构): DAV_3510
#   - Ascend950DT, Ascend950PR
#   - 使用 add_example_arch35.cpp (简化样例实现)
# =============================================================================

# Arch32 芯片组（使用标准 kernel）
set(ARCH32_COMPUTE_UNITS
    ascend910b
)

# Arch35 芯片组（Ascend950 系列，使用优化的 kernel）
set(ARCH35_COMPUTE_UNITS
    ascend950
)

# 如果用户未指定，则编译所有支持的芯片
if(NOT DEFINED ASCEND_COMPUTE_UNIT OR ASCEND_COMPUTE_UNIT STREQUAL "")
    set(ASCEND_COMPUTE_UNIT ${ARCH32_COMPUTE_UNITS} ${ARCH35_COMPUTE_UNITS})
endif()
set(package_name add_example_custom)

npu_op_package(${package_name}
    TYPE RUN
    CONFIG
        INSTALL_PATH ${CMAKE_BINARY_DIR}
)

if(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/op_host")
    add_subdirectory(op_host)
endif()

if(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/op_kernel")
    add_subdirectory(op_kernel)
endif()