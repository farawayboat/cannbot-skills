cmake_minimum_required(VERSION 3.16.0)
project(sample_permute_ut CXX C)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_POSITION_INDEPENDENT_CODE ON)

# =============================================================================
# CANN SDK Paths
# =============================================================================
if(NOT DEFINED ENV{ASCEND_HOME_PATH})
    message(FATAL_ERROR "ASCEND_HOME_PATH environment variable is not set!")
endif()

message(STATUS "ASCEND_HOME_PATH: $ENV{ASCEND_HOME_PATH}")

# Detect actual CANN SDK root (handles nested cann-x.y.z/cann-x.y.z/ layout)
set(CANN_ROOT $ENV{ASCEND_HOME_PATH})
if(NOT EXISTS "${CANN_ROOT}/lib64/libplatform.so")
    # Try nested layout: ASCEND_HOME_PATH/cann-x.y.z/
    file(GLOB CANN_NESTED_DIRS "${CANN_ROOT}/cann-*")
    foreach(NESTED_DIR ${CANN_NESTED_DIRS})
        if(EXISTS "${NESTED_DIR}/lib64/libplatform.so")
            set(CANN_ROOT ${NESTED_DIR})
            break()
        endif()
    endforeach()
endif()
message(STATUS "CANN_ROOT (resolved): ${CANN_ROOT}")

# =============================================================================
# Build Google Test with OLD ABI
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
set(NLOHMANN_JSON_INCLUDE_DIR "")
# Search for nlohmann/json.hpp in common locations
foreach(JSON_SEARCH_PATH
    "/mnt/workspace/gitCode/cann/ops-math/third_party/json/include"
    "/mnt/workspace/mycode/ops-nn/build/third_party/json/include"
    "/mnt/workspace/mycode/ops-transformer/third_party/json/include")
    if(EXISTS "${JSON_SEARCH_PATH}/nlohmann/json.hpp")
        set(NLOHMANN_JSON_INCLUDE_DIR ${JSON_SEARCH_PATH})
        break()
    endif()
endforeach()

if(NLOHMANN_JSON_INCLUDE_DIR STREQUAL "")
    message(FATAL_ERROR "nlohmann/json.hpp not found! Please set NLOHMANN_JSON_INCLUDE_DIR.")
endif()
message(STATUS "nlohmann/json.hpp found at: ${NLOHMANN_JSON_INCLUDE_DIR}")

set(UT_COMMON_INCLUDE_DIRS
    ${UT_COMMON_DIR}
    ${NLOHMANN_JSON_INCLUDE_DIR}
    ${CANN_ROOT}/include
    ${CANN_ROOT}/aarch64-linux/include
    ${CANN_ROOT}/aarch64-linux/include/base
    ${CANN_ROOT}/aarch64-linux/include/base/context_builder
    ${CANN_ROOT}/aarch64-linux/asc/include
    ${CANN_ROOT}/aarch64-linux/asc/include/tiling
    ${CANN_ROOT}/aarch64-linux/pkg_inc
    ${CANN_ROOT}/aarch64-linux/pkg_inc/op_common
    ${CANN_ROOT}/aarch64-linux/pkg_inc/base
    ${CANN_ROOT}/aarch64-linux/pkg_inc/exe_graph
    ${CANN_ROOT}/aarch64-linux/pkg_inc/graph
)

# =============================================================================
# Common Library Directories
# =============================================================================
set(UT_COMMON_LIB_DIRS
    ${CANN_ROOT}/lib64
    ${CANN_ROOT}/aarch64-linux/lib64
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
