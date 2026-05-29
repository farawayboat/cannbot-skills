# ----------------------------------------------------------------------------------------------------------
# Copyright (c) 2026 Huawei Technologies Co., Ltd.
# This program is free software, you can redistribute it and/or modify it under the terms and conditions of
# CANN Open Software License Agreement Version 2.0 (the "License").
# Please refer to the License for details. You may not use this file except in compliance with the License.
# THIS SOFTWARE IS PROVIDED ON AN "AS IS" BASIS, WITHOUT WARRANTIES OF ANY KIND, EITHER EXPRESS OR IMPLIED,
# INCLUDING BUT NOT LIMITED TO NON-INFRINGEMENT, MERCHANTABILITY, OR FITNESS FOR A PARTICULAR PURPOSE.
# See LICENSE in the root of the software repository for the full text of the License.
# ----------------------------------------------------------------------------------------------------------

# ============================================================================
# CMake 构建配置 - 模板穿刺 probe_broadcast_scalar_scalar
# ============================================================================

cmake_minimum_required(VERSION 3.16)

find_package(ASC REQUIRED)

# 工程名
project(probe_broadcast_scalar_scalar LANGUAGES ASC CXX)

set(CMAKE_CXX_STANDARD 17)

if(CMAKE_SYSTEM_PROCESSOR MATCHES "aarch64")
    set(ACL_INCLUDE_DIR "$ENV{ASCEND_HOME_PATH}/aarch64-linux/include")
else()
    set(ACL_INCLUDE_DIR "$ENV{ASCEND_HOME_PATH}/x86_64-linux/include")
endif()
set(ACL_LIB_DIR "$ENV{ASCEND_HOME_PATH}/lib64")

# ============================================================================
# Target: 可执行文件（直调验证）
# ============================================================================

add_executable(probe_broadcast_scalar_scalar op_host/probe_broadcast_scalar_scalar.asc)

target_link_libraries(probe_broadcast_scalar_scalar PRIVATE
    tiling_api
    register
    platform
    unified_dlog
    dl
    m
    graph_base
)

target_include_directories(probe_broadcast_scalar_scalar PRIVATE
    ${CMAKE_CURRENT_SOURCE_DIR}/op_kernel
    ${CMAKE_CURRENT_SOURCE_DIR}/op_host
)

# NPU 架构: DAV_2201 (Ascend910B)
target_compile_options(probe_broadcast_scalar_scalar PRIVATE
    $<$<COMPILE_LANGUAGE:ASC>:--npu-arch=dav-2201>
)

# ============================================================================
# Target: CPU Mock 验证程序（无需 NPU 硬件）
# ============================================================================

add_executable(probe_broadcast_scalar_scalar_mock op_host/probe_broadcast_scalar_scalar_mock.cpp)

target_include_directories(probe_broadcast_scalar_scalar_mock PRIVATE
    ${CMAKE_CURRENT_SOURCE_DIR}/op_host
)

target_link_libraries(probe_broadcast_scalar_scalar_mock PRIVATE
    m
)
