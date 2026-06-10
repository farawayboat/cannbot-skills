# ----------------------------------------------------------------------------------------------------------
# Copyright (c) 2026 Huawei Technologies Co., Ltd.
# This program is free software, you can redistribute it and/or modify it under the terms and conditions of
# CANN Open Software License Agreement Version 2.0 (the "License").
# Please refer to the License for details. You may not use this file except in compliance with the License.
# THIS SOFTWARE IS PROVIDED ON AN "AS IS" BASIS, WITHOUT WARRANTIES OF ANY KIND, EITHER EXPRESS OR IMPLIED,
# INCLUDING BUT NOT LIMITED TO NON-INFRINGEMENT, MERCHANTABILITY, OR FITNESS FOR A PARTICULAR PURPOSE.
# See LICENSE in the root of the software repository for the full text of the License.
# ----------------------------------------------------------------------------------------------------------

cmake_minimum_required(VERSION 3.14)
project(ACLNN_QUANT_MATMUL_GELU_EXAMPLE_EXAMPLE)

add_compile_options(-std=c++17)

set(CMAKE_RUNTIME_OUTPUT_DIRECTORY "./bin")
set(CMAKE_CXX_FLAGS_DEBUG "-fPIC -O0 -g -Wall")
set(CMAKE_CXX_FLAGS_RELEASE "-fPIC -O2 -Wall")

# ASCEND_PATH
if(NOT "$ENV{ASCEND_HOME_PATH}" STREQUAL "")
    set(ASCEND_PATH $ENV{ASCEND_HOME_PATH})
else()
    set(ASCEND_PATH "/usr/local/Ascend/cann")
endif()

add_executable(test_aclnn_quant_matmul_gelu_example
    test_aclnn_quant_matmul_gelu_example.cpp)

# [MODIFY] 查找自定义算子头文件 — 替换 quant_matmul_gelu_example_custom 为您的算子包名
find_path(CUSTOM_OP_INCLUDE_DIR
    NAMES aclnn_quant_matmul_gelu_example.h
    PATHS
        ${ASCEND_PATH}/opp/vendors/quant_matmul_gelu_example_custom/op_api/include
        /usr/local/Ascend/opp/vendors/quant_matmul_gelu_example_custom/op_api/include
        $ENV{HOME}/Ascend/opp/vendors/quant_matmul_gelu_example_custom/op_api/include
)
if(NOT CUSTOM_OP_INCLUDE_DIR)
    message(FATAL_ERROR "未找到自定义算子头文件 aclnn_quant_matmul_gelu_example.h，请先安装算子包")
endif()
message(STATUS "自定义算子头文件目录: ${CUSTOM_OP_INCLUDE_DIR}")

# [MODIFY] 查找自定义算子库 — 替换 quant_matmul_gelu_example_custom 为您的算子包名
find_library(CUSTOM_OP_LIBRARY cust_opapi
    PATHS
        ${ASCEND_PATH}/opp/vendors/quant_matmul_gelu_example_custom/op_api/lib
        /usr/local/Ascend/opp/vendors/quant_matmul_gelu_example_custom/op_api/lib
        $ENV{HOME}/Ascend/opp/vendors/quant_matmul_gelu_example_custom/op_api/lib
)
if(NOT CUSTOM_OP_LIBRARY)
    message(FATAL_ERROR "未找到自定义算子库 libcust_opapi.so，请先安装算子包")
endif()

include_directories(
    ${ASCEND_PATH}/include
    ${CUSTOM_OP_INCLUDE_DIR}
)

target_link_libraries(test_aclnn_quant_matmul_gelu_example PRIVATE
    ${ASCEND_PATH}/lib64/libascendcl.so
    ${ASCEND_PATH}/lib64/libnnopbase.so
    ${ASCEND_PATH}/lib64/libopapi.so
    ${CUSTOM_OP_LIBRARY}
)
get_filename_component(CUSTOM_OP_LIB_DIR ${CUSTOM_OP_LIBRARY} DIRECTORY)
target_link_options(test_aclnn_quant_matmul_gelu_example PRIVATE
    "-Wl,-rpath,${CUSTOM_OP_LIB_DIR}"
)

install(TARGETS test_aclnn_quant_matmul_gelu_example DESTINATION ${CMAKE_RUNTIME_OUTPUT_DIRECTORY})