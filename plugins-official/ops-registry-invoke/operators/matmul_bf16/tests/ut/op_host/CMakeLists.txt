# ----------------------------------------------------------------------------------------------------------
# Copyright (c) 2026 Huawei Technologies Co., Ltd.
# Host UT build configuration for matmul_bf16 operator.
# ----------------------------------------------------------------------------------------------------------

# =============================================================================
# Configuration (ops-math mode)
# =============================================================================
set(OP_NAME matmul_bf16)
set(UT_EXE ${OP_NAME}_op_host_ut)

# Default SOC version for UT - matmul_bf16 only supports Ascend950
if(NOT DEFINED SOC_VERSION)
    set(SOC_VERSION "Ascend950")
endif()

message(STATUS "Building op_host UT for SOC_VERSION: ${SOC_VERSION}")

# =============================================================================
# Op Host Source Files (compile into .so for registry loading)
# =============================================================================
set(OP_HOST_DIR ${CMAKE_CURRENT_SOURCE_DIR}/../../../op_host)

# matmul_bf16 only has arch35 (Ascend950), no arch22
set(TILING_SRC ${OP_HOST_DIR}/arch35/${OP_NAME}_tiling.cpp)
set(TILING_DATA_H ${CMAKE_CURRENT_SOURCE_DIR}/../../../op_kernel/arch35/${OP_NAME}_tiling_data.h)

set(OP_HOST_SRCS
    ${OP_HOST_DIR}/${OP_NAME}_def.cpp
    ${OP_HOST_DIR}/${OP_NAME}_infershape.cpp
    ${TILING_SRC}
)

# =============================================================================
# UT Test Sources
# =============================================================================
set(UT_TEST_SRCS
    test_${OP_NAME}_infershape.cpp
    test_${OP_NAME}_tiling.cpp
)

# =============================================================================
# UT Test Main
# =============================================================================
set(UT_MAIN_SRC ${CMAKE_CURRENT_SOURCE_DIR}/test_op_host_main.cpp)

# =============================================================================
# Build op_host as SHARED library (ops-math mode)
# This .so contains all registration code, loaded via AddSoToRegistry()
# =============================================================================
set(OP_HOST_SO ${OP_NAME}_op_host_ut_lib)

add_library(${OP_HOST_SO} SHARED
    ${OP_HOST_SRCS}
)

# Include Directories for .so
target_include_directories(${OP_HOST_SO} PRIVATE
    ${UT_COMMON_INCLUDE_DIRS}
    /usr/include
    ${OP_HOST_DIR}
    ${OP_HOST_DIR}/arch35
    ${CMAKE_CURRENT_SOURCE_DIR}/../../../op_kernel/arch35
    ${CMAKE_CURRENT_SOURCE_DIR}/../../../op_kernel/arch35/include
    ${CMAKE_CURRENT_SOURCE_DIR}/../../../op_kernel/arch35/common
    ${CMAKE_CURRENT_SOURCE_DIR}/../../../third_party/tensor_api
    ${CMAKE_CURRENT_SOURCE_DIR}/../../../third_party/tensor_api/include
    ${CMAKE_CURRENT_SOURCE_DIR}/../../../third_party/tensor_api/impl
)

# Compile Definitions for .so
# Key: Use old ABI to match libplatform.so and libtiling_api.a
target_compile_definitions(${OP_HOST_SO} PRIVATE
    BUILD_SOC_VERSION=${SOC_VERSION}
    _GLIBCXX_USE_CXX11_ABI=0
)

# Link Libraries for .so (ops-math mode)
target_link_libraries(${OP_HOST_SO} PRIVATE
    -Wl,--no-as-needed
    
    # Whole-archive link static libraries
    -Wl,--whole-archive
        $ENV{ASCEND_HOME_PATH}/lib64/librt2_registry.a
        $ENV{ASCEND_HOME_PATH}/lib64/libtiling_api.a
    -Wl,--no-whole-archive
    
    # Other required libraries
    $ENV{ASCEND_HOME_PATH}/lib64/libopp_registry.so
    $ENV{ASCEND_HOME_PATH}/lib64/libregister.so
    $ENV{ASCEND_HOME_PATH}/lib64/libmmpa.so
)

# =============================================================================
# Build UT Executable (ops-math mode)
# =============================================================================
add_executable(${UT_EXE}
    ${UT_MAIN_SRC}
    ${UT_TEST_SRCS}
    ${UT_COMMON_SRCS}
)

# Include Directories for UT
target_include_directories(${UT_EXE} PRIVATE
    ${UT_COMMON_INCLUDE_DIRS}
    /usr/include
    ${OP_HOST_DIR}
    ${OP_HOST_DIR}/arch35
    ${CMAKE_CURRENT_SOURCE_DIR}/../../../op_kernel/arch35
    ${CMAKE_CURRENT_SOURCE_DIR}/../../../op_kernel/arch35/include
    ${CMAKE_CURRENT_SOURCE_DIR}/../../../op_kernel/arch35/common
)

# Compile Definitions for UT
target_compile_definitions(${UT_EXE} PRIVATE
    BUILD_SOC_VERSION=${SOC_VERSION}
    _GLIBCXX_USE_CXX11_ABI=0
)

# Compile Options
target_compile_options(${UT_EXE} PUBLIC
    -fPIE
    -fno-access-control
)

# Link Directories for UT
target_link_directories(${UT_EXE} PRIVATE
    ${UT_COMMON_LIB_DIRS}
    ${CMAKE_CURRENT_BINARY_DIR}  # Find .so in build directory
)

# =============================================================================
# Link Libraries for UT (ops-math mode)
# =============================================================================
target_link_libraries(${UT_EXE} PRIVATE
    gtest
    gtest_main
    
    -Wl,--no-as-needed
    
    # CANN metadef libraries (ops-math order)
    $ENV{ASCEND_HOME_PATH}/lib64/libmetadef.so
    $ENV{ASCEND_HOME_PATH}/lib64/libunified_dlog.so
    $ENV{ASCEND_HOME_PATH}/lib64/libopp_registry.so
    $ENV{ASCEND_HOME_PATH}/lib64/libregister.so
    $ENV{ASCEND_HOME_PATH}/lib64/libgraph.so
    $ENV{ASCEND_HOME_PATH}/lib64/libgraph_base.so
    $ENV{ASCEND_HOME_PATH}/lib64/libplatform.so
    $ENV{ASCEND_HOME_PATH}/lib64/libc_sec.so
    $ENV{ASCEND_HOME_PATH}/lib64/libmmpa.so
    
    dl
    pthread
)

# =============================================================================
# Set RPATH for UT (ensure .so can be found at runtime)
# =============================================================================
set_target_properties(${UT_EXE} PROPERTIES
    INSTALL_RPATH "$ORIGIN;$ENV{ASCEND_HOME_PATH}/lib64"
    BUILD_WITH_INSTALL_RPATH TRUE
)

# =============================================================================
# Print Summary
# =============================================================================
message(STATUS "")
message(STATUS "=== UT Build Configuration (ops-math mode) ===")
message(STATUS "  UT Executable: ${UT_EXE}")
message(STATUS "  OP Host Library: lib${OP_HOST_SO}.so")
message(STATUS "  SOC Version: ${SOC_VERSION}")
message(STATUS "  Tiling Source: ${TILING_SRC}")
message(STATUS "  Tiling Data Header: ${TILING_DATA_H}")
message(STATUS "  ABI: OLD (_GLIBCXX_USE_CXX11_ABI=0)")
message(STATUS "=====================================================================")
message(STATUS "")