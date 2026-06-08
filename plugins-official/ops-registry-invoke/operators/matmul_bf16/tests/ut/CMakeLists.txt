# ----------------------------------------------------------------------------------------------------------
# Copyright (c) 2026 Huawei Technologies Co., Ltd.
# CMake build for matmul_bf16 operator UT tests.
# ----------------------------------------------------------------------------------------------------------

cmake_minimum_required(VERSION 3.16.0)
project(matmul_bf16_ut CXX C)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_POSITION_INDEPENDENT_CODE ON)

# =============================================================================
# CANN SDK Paths - Use official ASCEND_HOME_PATH environment variable
# =============================================================================
if(NOT DEFINED ENV{ASCEND_HOME_PATH})
    message(FATAL_ERROR "ASCEND_HOME_PATH environment variable is not set!")
endif()

message(STATUS "ASCEND_HOME_PATH: $ENV{ASCEND_HOME_PATH}")

# =============================================================================
# Detect host architecture for CANN path resolution
# =============================================================================
if(CMAKE_SYSTEM_PROCESSOR MATCHES "aarch64")
    set(ASCEND_ARCH_DIR "aarch64-linux")
else()
    set(ASCEND_ARCH_DIR "x86_64-linux")
endif()
message(STATUS "Using ASCEND_ARCH_DIR: ${ASCEND_ARCH_DIR}")

# =============================================================================
# Build Google Test with OLD ABI (Reference: ops-math/cmake/third_party/gtest.cmake)
# CRITICAL: Google Test MUST use old ABI to match CANN libraries (libplatform.so)
# =============================================================================
include(${CMAKE_CURRENT_SOURCE_DIR}/cmake/BuildGoogleTest.cmake)

# =============================================================================
# Common UT Framework Sources
# =============================================================================
set(UT_COMMON_DIR ${CMAKE_CURRENT_SOURCE_DIR}/common)
set(UT_COMMON_SRCS
    ${UT_COMMON_DIR}/infershape_case_executor.cpp
    ${UT_COMMON_DIR}/infershape_context_faker.cpp
    ${UT_COMMON_DIR}/tiling_case_executor.cpp
    ${UT_COMMON_DIR}/tiling_context_faker.cpp
)

# =============================================================================
# Common Include Directories
# =============================================================================
set(UT_COMMON_INCLUDE_DIRS
    ${UT_COMMON_DIR}
    $ENV{ASCEND_HOME_PATH}/include
    $ENV{ASCEND_HOME_PATH}/${ASCEND_ARCH_DIR}/include
    $ENV{ASCEND_HOME_PATH}/${ASCEND_ARCH_DIR}/include/aclnn
    $ENV{ASCEND_HOME_PATH}/${ASCEND_ARCH_DIR}/include/base
    $ENV{ASCEND_HOME_PATH}/${ASCEND_ARCH_DIR}/include/base/context_builder
    $ENV{ASCEND_HOME_PATH}/${ASCEND_ARCH_DIR}/asc/include
    $ENV{ASCEND_HOME_PATH}/${ASCEND_ARCH_DIR}/asc/include/tiling
    $ENV{ASCEND_HOME_PATH}/${ASCEND_ARCH_DIR}/pkg_inc
    $ENV{ASCEND_HOME_PATH}/${ASCEND_ARCH_DIR}/pkg_inc/op_common
    $ENV{ASCEND_HOME_PATH}/${ASCEND_ARCH_DIR}/pkg_inc/base
    $ENV{ASCEND_HOME_PATH}/${ASCEND_ARCH_DIR}/pkg_inc/exe_graph
    $ENV{ASCEND_HOME_PATH}/${ASCEND_ARCH_DIR}/pkg_inc/graph
)

# =============================================================================
# Common Library Directories
# =============================================================================
set(UT_COMMON_LIB_DIRS
    $ENV{ASCEND_HOME_PATH}/lib64
    $ENV{ASCEND_HOME_PATH}/${ASCEND_ARCH_DIR}/lib64
)

# =============================================================================
# Compiler Options
# =============================================================================
add_compile_options(
    -Wall
    -Wno-deprecated-declarations
    -Wno-unused-variable
    -fno-access-control
)

# =============================================================================
# Build Type
# =============================================================================
if(NOT CMAKE_BUILD_TYPE)
    set(CMAKE_BUILD_TYPE Debug)
endif()

message(STATUS "Build Type: ${CMAKE_BUILD_TYPE}")

# =============================================================================
# Add Subdirectories
# =============================================================================
add_subdirectory(op_host)
add_subdirectory(op_api)