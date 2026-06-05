# ----------------------------------------------------------------------------
# Copyright (c) 2026 Huawei Technologies Co., Ltd.
# UT build for matmul_bf16 op_host (Tiling / Host-utils) tests.
# ----------------------------------------------------------------------------

cmake_minimum_required(VERSION 3.16)
project(matmul_bf16_ut LANGUAGES C CXX)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)

# ---- Find GTest ----
# Use system-installed GTest (Ubuntu: apt install libgtest-dev)
find_package(GTest REQUIRED)
if(NOT GTest_FOUND)
    # Fallback: manually add GTest from known system paths
    add_library(gtest STATIC IMPORTED)
    set_target_properties(gtest PROPERTIES IMPORTED_LOCATION /usr/lib/x86_64-linux-gnu/libgtest.a)
    add_library(gtest_main STATIC IMPORTED)
    set_target_properties(gtest_main PROPERTIES IMPORTED_LOCATION /usr/lib/x86_64-linux-gnu/libgtest_main.a)
    set(GTEST_INCLUDE_DIRS /usr/include)
    set(GTEST_BOTH_LIBRARIES gtest gtest_main)
endif()

# ---- Find Ascend toolkit ----
if(DEFINED ENV{ASCEND_HOME_PATH})
    set(ASCEND_DIR $ENV{ASCEND_HOME_PATH})
else()
    if(EXISTS $ENV{HOME}/Ascend/ascend-toolkit/latest)
        set(ASCEND_DIR $ENV{HOME}/Ascend/ascend-toolkit/latest)
    elseif(EXISTS $ENV{HOME}/Ascend/latest)
        set(ASCEND_DIR $ENV{HOME}/Ascend/latest)
    elseif(EXISTS /usr/local/Ascend/ascend-toolkit/latest)
        set(ASCEND_DIR /usr/local/Ascend/ascend-toolkit/latest)
    elseif(EXISTS /usr/local/Ascend/latest)
        set(ASCEND_DIR /usr/local/Ascend/latest)
    else()
        message(FATAL_ERROR "Ascend toolkit not found. Set ASCEND_HOME_PATH.")
    endif()
endif()

if(UNIX)
    set(_ascend_processor "${CMAKE_SYSTEM_PROCESSOR}")
    if(NOT _ascend_processor)
        set(_ascend_processor "${CMAKE_HOST_SYSTEM_PROCESSOR}")
    endif()
    if(NOT _ascend_processor)
        execute_process(COMMAND uname -m
            OUTPUT_VARIABLE _ascend_processor
            OUTPUT_STRIP_TRAILING_WHITESPACE)
    endif()
    set(SYSTEM_PREFIX "${_ascend_processor}-linux")
endif()

message(STATUS "Using Ascend toolkit path: ${ASCEND_DIR}")
message(STATUS "System prefix: ${SYSTEM_PREFIX}")

# Ascend include directories (for platform_ascendc.h, kernel_tiling.h, etc.)
set(ASCEND_UT_INCLUDE_DIRS
    ${ASCEND_DIR}/${SYSTEM_PREFIX}/asc/include
    ${ASCEND_DIR}/${SYSTEM_PREFIX}/asc/include/tiling
    ${ASCEND_DIR}/${SYSTEM_PREFIX}/asc/include/tiling/platform
    ${ASCEND_DIR}/${SYSTEM_PREFIX}/asc/include/utils
    ${ASCEND_DIR}/${SYSTEM_PREFIX}/asc/include/utils/tiling
    ${ASCEND_DIR}/${SYSTEM_PREFIX}/asc/include/utils/tiling/platform
    ${ASCEND_DIR}/${SYSTEM_PREFIX}/ascendc/include/highlevel_api
    ${ASCEND_DIR}/${SYSTEM_PREFIX}/ascendc/include/highlevel_api/kernel_tiling
    ${ASCEND_DIR}/${SYSTEM_PREFIX}/asc/include/adv_api
    ${ASCEND_DIR}/${SYSTEM_PREFIX}/asc/include/adv_api/utils
    ${ASCEND_DIR}/include
    ${ASCEND_DIR}/include/acl
)

# Operator source include directories
set(OP_SOURCE_DIR "${CMAKE_CURRENT_SOURCE_DIR}/../..")
set(OP_INCLUDE_DIRS
    ${OP_SOURCE_DIR}/include
    ${OP_SOURCE_DIR}/include/tiling
    ${OP_SOURCE_DIR}/include/utils
    ${OP_SOURCE_DIR}/include/block
    ${OP_SOURCE_DIR}/include/kernel
    ${OP_SOURCE_DIR}/include/policy
    ${OP_SOURCE_DIR}/common
    ${OP_SOURCE_DIR}/common/host_utils
    ${OP_SOURCE_DIR}/common/kernel_utils
    ${OP_SOURCE_DIR}/third_party/tensor_api
    ${OP_SOURCE_DIR}/third_party/tensor_api/include
)

# Build test executable
add_executable(matmul_bf16_ut_ophost
    op_host/test_matmul_tiling.cpp
    op_host/test_host_utils.cpp
)

target_include_directories(matmul_bf16_ut_ophost PRIVATE
    ${ASCEND_UT_INCLUDE_DIRS}
    ${OP_INCLUDE_DIRS}
)

# Link against GTest and Ascend libs
# Ascend library directories
target_link_directories(matmul_bf16_ut_ophost PRIVATE
    ${ASCEND_DIR}/${SYSTEM_PREFIX}/lib64
    ${ASCEND_DIR}/${SYSTEM_PREFIX}/devlib/linux/x86_64
)

if(GTest_FOUND)
    target_link_libraries(matmul_bf16_ut_ophost PRIVATE GTest::GTest GTest::Main)
else()
    target_include_directories(matmul_bf16_ut_ophost PRIVATE ${GTEST_INCLUDE_DIRS})
    target_link_libraries(matmul_bf16_ut_ophost PRIVATE ${GTEST_BOTH_LIBRARIES})
endif()
target_link_libraries(matmul_bf16_ut_ophost PRIVATE tiling_api platform unified_dlog)

# Add test
include(GoogleTest)
gtest_discover_tests(matmul_bf16_ut_ophost)