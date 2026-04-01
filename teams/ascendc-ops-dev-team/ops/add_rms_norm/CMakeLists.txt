cmake_minimum_required(VERSION 3.16.0)
project(add_rms_norm_op_prj)
find_package(ASC REQUIRED)

# =============================================================================
# Architecture configuration
# arch32: ascend910b -> add_rms_norm_arch32.cpp
# =============================================================================

set(ARCH32_COMPUTE_UNITS ascend910b)

# Default: compile for all supported chips
if(NOT DEFINED ASCEND_COMPUTE_UNIT OR ASCEND_COMPUTE_UNIT STREQUAL "")
    set(ASCEND_COMPUTE_UNIT ${ARCH32_COMPUTE_UNITS})
endif()
set(package_name add_rms_norm_custom)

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

message(WARNING "cmake 'make' does NOT build kernel binary by default. Use: bash build.sh --soc=<soc>")
