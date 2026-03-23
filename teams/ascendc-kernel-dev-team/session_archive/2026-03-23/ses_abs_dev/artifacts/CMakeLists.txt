# ----------------------------------------------------------------------------------------------------------
# Copyright (c) 2025 Huawei Technologies Co., Ltd.
# This program is free software, you can redistribute it and/or modify it under the terms and conditions of
# CANN Open Software License Agreement Version 2.0 (the "License").
# Please refer to the License for details. You may not use this file except in compliance with the License.
# THIS SOFTWARE IS PROVIDED ON AN "AS IS" BASIS, WITHOUT WARRANTIES OF ANY KIND, EITHER EXPRESS OR IMPLIED,
# INCLUDING BUT NOT LIMITED TO NON-INFRINGEMENT, MERCHANTABILITY, OR FITNESS FOR A PARTICULAR PURPOSE.
# See LICENSE in the root of the software repository for the full text of the License.
# ----------------------------------------------------------------------------------------------------------

cmake_minimum_required(VERSION 3.16)

if(DEFINED ENV{ASCEND_HOME_PATH})
    set(ASCN_PATH $ENV{ASCEND_HOME_PATH})
elseif(DEFINED ENV{ASCEND_TOOLKIT_HOME})
    set(ASCN_PATH $ENV{ASCEND_TOOLKIT_HOME})
else()
    message(FATAL_ERROR "ASCEND_HOME_PATH or ASCEND_TOOLKIT_HOME not set")
endif()

set(ASCENDC_COMPILER_PATH ${ASCN_PATH}/aarch64-linux/ascendc)
set(CCEC_COMPILER_PATH ${ASCN_PATH}/aarch64-linux/ccec_compiler)

list(APPEND CMAKE_MODULE_PATH ${ASCENDC_COMPILER_PATH}/cmake)
find_package(ASC REQUIRED)

project(abs_custom LANGUAGES ASC CXX)

add_executable(abs_custom
    abs.asc
)

target_compile_options(abs_custom PRIVATE
    $<$<COMPILE_LANGUAGE:ASC>:--npu-arch=dav-2201>
)

target_link_libraries(abs_custom PRIVATE
    tiling_api
    register
    platform
    m
    dl
    ${ASCN_PATH}/lib64/libascendcl.so
)