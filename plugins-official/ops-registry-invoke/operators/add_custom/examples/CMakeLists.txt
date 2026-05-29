# ----------------------------------------------------------------------------------------------------------
# Copyright (c) 2026 Huawei Technologies Co., Ltd.
# This program is free software, you can redistribute it and/or modify it under the terms and conditions of
# CANN Open Software License Agreement Version 2.0 (the "License").
# Please refer to the License for details. You may not use this file except in compliance with the License.
# THIS SOFTWARE IS PROVIDED ON AN "AS IS" BASIS, WITHOUT WARRANTIES OF ANY KIND, EITHER EXPRESS OR IMPLIED,
# INCLUDING BUT NOT LIMITED TO NON-INFRINGEMENT, MERCHANTABILITY, OR FITNESS FOR A PARTICULAR PURPOSE.
# See LICENSE in the root of the software repository for the full text of the License.
# ----------------------------------------------------------------------------------------------------------
# CMakeLists.txt for add_custom example
cmake_minimum_required(VERSION 3.10)
project(aclnn_add_custom_example)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)

# Set CANN paths (use official ASCEND_HOME_PATH)
if(NOT DEFINED ENV{ASCEND_HOME_PATH})
    message(FATAL_ERROR "ERROR: ASCEND_HOME_PATH not set. "
                        "source set_env.sh in CANN install directory first.")
endif()

set(CANN_ROOT $ENV{ASCEND_HOME_PATH})
set(ASCENDCL_INCLUDE_DIRS ${CANN_ROOT}/include)
set(ASCENDCL_LIBRARIES ${CANN_ROOT}/lib64/libascendcl.so)
set(CANN_INCLUDE_DIRS ${CANN_ROOT}/include)
set(CANN_LIBRARIES ${CANN_ROOT}/lib64/libopapi.so)

message(STATUS "CANN_ROOT: ${CANN_ROOT}")

add_executable(test_aclnn_add_custom test_aclnn_add_custom.cpp)

# Find custom operator include directory
find_path(CUSTOM_OP_INCLUDE_DIR
    NAMES aclnn_add_custom.h
    PATHS
        ${CANN_ROOT}/opp/vendors/add_custom_custom/op_api/include
        /usr/local/Ascend/opp/vendors/add_custom_custom/op_api/include
        $ENV{HOME}/Ascend/opp/vendors/add_custom_custom/op_api/include
)

if(CUSTOM_OP_INCLUDE_DIR)
    message(STATUS "Found custom operator include dir: ${CUSTOM_OP_INCLUDE_DIR}")
else()
    message(FATAL_ERROR "Custom operator include not found. Install the operator package first.")
endif()

target_include_directories(test_aclnn_add_custom PRIVATE
    ${ASCENDCL_INCLUDE_DIRS}
    ${CANN_INCLUDE_DIRS}
    ${CUSTOM_OP_INCLUDE_DIR}
)

# Find custom operator library
find_library(CUSTOM_OP_LIBRARY cust_opapi
    PATHS
        ${CANN_ROOT}/opp/vendors/add_custom_custom/op_api/lib
        /usr/local/Ascend/opp/vendors/add_custom_custom/op_api/lib
        $ENV{HOME}/Ascend/opp/vendors/add_custom_custom/op_api/lib
)

target_link_libraries(test_aclnn_add_custom
    ${ASCENDCL_LIBRARIES}
    ${CANN_LIBRARIES}
    ${CUSTOM_OP_LIBRARY}
)

# Install target
install(TARGETS test_aclnn_add_custom DESTINATION bin)
