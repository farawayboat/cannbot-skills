# ----------------------------------------------------------------------------------------------------------
# Copyright (c) 2026 Huawei Technologies Co., Ltd.
# op_api UT build configuration for matmul_bf16 operator.
# ----------------------------------------------------------------------------------------------------------

# =============================================================================
# Configuration
# =============================================================================
set(OP_NAME matmul_bf16)
set(UT_EXE ${OP_NAME}_op_api_ut)

# Default SOC version for UT - matmul_bf16 only supports Ascend950
if(NOT DEFINED SOC_VERSION)
    set(SOC_VERSION "Ascend950")
endif()

message(STATUS "Building op_api UT for SOC_VERSION: ${SOC_VERSION}")

# =============================================================================
# Op API Source Files
# =============================================================================
set(OP_API_DIR ${CMAKE_CURRENT_SOURCE_DIR}/../../../op_api)

set(OP_API_SRCS
    ${OP_API_DIR}/${OP_NAME}.cpp
    ${OP_API_DIR}/aclnn_${OP_NAME}.cpp
)

# =============================================================================
# UT Test Sources
# =============================================================================
set(UT_TEST_SRCS
    test_${OP_NAME}.cpp
    test_aclnn_${OP_NAME}.cpp
)

# =============================================================================
# UT Test Utilities
# =============================================================================
set(UT_UTIL_SRCS
    # No .cpp files for utilities (header-only)
)

# =============================================================================
# UT Test Main
# =============================================================================
set(UT_MAIN_SRC ${CMAKE_CURRENT_SOURCE_DIR}/test_op_api_main.cpp)

# =============================================================================
# Build UT Executable
# =============================================================================
add_executable(${UT_EXE}
    ${UT_MAIN_SRC}
    ${UT_TEST_SRCS}
    ${OP_API_SRCS}
    ${UT_UTIL_SRCS}
)

# =============================================================================
# Include Directories for UT
# =============================================================================
target_include_directories(${UT_EXE} PRIVATE
    ${UT_COMMON_INCLUDE_DIRS}
    $ENV{ASCEND_HOME_PATH}/include
    ${OP_API_DIR}
    ${CMAKE_CURRENT_SOURCE_DIR}/../../../op_kernel/arch35
    ${CMAKE_CURRENT_SOURCE_DIR}/../../../op_kernel/arch35/include
    ${CMAKE_CURRENT_SOURCE_DIR}/../../../op_kernel/arch35/common
    ${CMAKE_CURRENT_SOURCE_DIR}/../../../op_host
    ${CMAKE_CURRENT_SOURCE_DIR}/../../../op_host/arch35
)

# =============================================================================
# Compile Definitions for UT
# Key: Use old ABI to match CANN libraries
# =============================================================================
target_compile_definitions(${UT_EXE} PRIVATE
    BUILD_SOC_VERSION=${SOC_VERSION}
    _GLIBCXX_USE_CXX11_ABI=0
)

# =============================================================================
# Compile Options
# =============================================================================
target_compile_options(${UT_EXE} PUBLIC
    -fPIE
    -fno-access-control
)

# =============================================================================
# Link Directories for UT
# =============================================================================
target_link_directories(${UT_EXE} PRIVATE
    ${UT_COMMON_LIB_DIRS}
)

# =============================================================================
# Link Libraries for UT
# =============================================================================
target_link_libraries(${UT_EXE} PRIVATE
    # Google Test (built with old ABI)
    gtest
    gmock
    
    -Wl,--no-as-needed
    
    # CANN op_api layer libraries
    $ENV{ASCEND_HOME_PATH}/lib64/libnnopbase.so
    $ENV{ASCEND_HOME_PATH}/lib64/libopapi.so
    
    # CANN metadef libraries
    $ENV{ASCEND_HOME_PATH}/lib64/libmetadef.so
    $ENV{ASCEND_HOME_PATH}/lib64/libunified_dlog.so
    $ENV{ASCEND_HOME_PATH}/lib64/libopp_registry.so
    $ENV{ASCEND_HOME_PATH}/lib64/libregister.so
    $ENV{ASCEND_HOME_PATH}/lib64/libgraph.so
    $ENV{ASCEND_HOME_PATH}/lib64/libgraph_base.so
    $ENV{ASCEND_HOME_PATH}/lib64/libplatform.so
    $ENV{ASCEND_HOME_PATH}/lib64/libc_sec.so
    $ENV{ASCEND_HOME_PATH}/lib64/libmmpa.so
    
    # Standard libraries
    dl
    pthread
)

# =============================================================================
# Set RPATH for UT
# =============================================================================
set_target_properties(${UT_EXE} PROPERTIES
    INSTALL_RPATH "$ORIGIN;$ENV{ASCEND_HOME_PATH}/lib64"
    BUILD_WITH_INSTALL_RPATH TRUE
)

# =============================================================================
# Print Summary
# =============================================================================
message(STATUS "")
message(STATUS "=== op_api UT Build Configuration ===")
message(STATUS "  UT Executable: ${UT_EXE}")
message(STATUS "  SOC Version: ${SOC_VERSION}")
message(STATUS "  Source Files:")
foreach(src ${OP_API_SRCS})
    message(STATUS "    - ${src}")
endforeach()
message(STATUS "  Test Files:")
foreach(test ${UT_TEST_SRCS})
    message(STATUS "    - ${test}")
endforeach()
message(STATUS "  ABI: OLD (_GLIBCXX_USE_CXX11_ABI=0)")
message(STATUS "=====================================================================")
message(STATUS "")