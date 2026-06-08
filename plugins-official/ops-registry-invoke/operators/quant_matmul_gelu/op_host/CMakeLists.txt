# ----------------------------------------------------------------------------------------------------------
# Copyright (c) 2026 Huawei Technologies Co., Ltd.
# Host build configuration for quant_matmul_gelu operator.
# ----------------------------------------------------------------------------------------------------------

# Detect host architecture for CANN path resolution
if(CMAKE_SYSTEM_PROCESSOR MATCHES "aarch64")
    set(ASCEND_ARCH_DIR "aarch64-linux")
else()
    set(ASCEND_ARCH_DIR "x86_64-linux")
endif()
message(STATUS "Using ASCEND_ARCH_DIR: ${ASCEND_ARCH_DIR}")

# =============================================================================
# Host source files - Op Definition
# =============================================================================
set(host_ops_def_srcs
    ${CMAKE_CURRENT_SOURCE_DIR}/quant_matmul_gelu_def.cpp
)

# =============================================================================
# Host source files - InferShape
# =============================================================================
set(host_ops_infershape_srcs
    ${CMAKE_CURRENT_SOURCE_DIR}/quant_matmul_gelu_infershape.cpp
)

# =============================================================================
# Host source files - Tiling (arch35 only)
# =============================================================================
set(host_ops_tiling_srcs
    ${CMAKE_CURRENT_SOURCE_DIR}/arch35/quant_matmul_gelu_tiling.cpp
)

# =============================================================================
# Combine all host sources
# =============================================================================
set(host_ops_srcs
    ${host_ops_def_srcs}
    ${host_ops_infershape_srcs}
    ${host_ops_tiling_srcs}
)

# =============================================================================
# Run autogen
# =============================================================================
npu_op_code_gen(
    SRC ${host_ops_srcs}
    PACKAGE ${package_name}
    OUT_DIR ${ASCEND_AUTOGEN_PATH}
    COMPILE_OPTIONS
        -std=c++17
        -I$ENV{ASCEND_HOME_PATH}/${ASCEND_ARCH_DIR}/include
        -I$ENV{ASCEND_HOME_PATH}/${ASCEND_ARCH_DIR}/asc/include/tiling
        -I$ENV{ASCEND_HOME_PATH}/${ASCEND_ARCH_DIR}/pkg_inc
        -I$ENV{ASCEND_HOME_PATH}/${ASCEND_ARCH_DIR}/pkg_inc/op_common
        -I$ENV{ASCEND_HOME_PATH}/${ASCEND_ARCH_DIR}/pkg_inc/base
        -I$ENV{ASCEND_HOME_PATH}/${ASCEND_ARCH_DIR}/pkg_inc/exe_graph
        -I$ENV{ASCEND_HOME_PATH}/${ASCEND_ARCH_DIR}/pkg_inc/graph
        -I$ENV{ASCEND_HOME_PATH}/include
        -I$ENV{ASCEND_HOME_PATH}/asc/include/tiling
        -I${CMAKE_CURRENT_SOURCE_DIR}/../op_kernel/arch35/include
        -I${CMAKE_CURRENT_SOURCE_DIR}/../op_kernel/arch35/common
        -I${CMAKE_CURRENT_SOURCE_DIR}/../op_kernel/arch35
)

npu_op_library(cust_optiling TILING
    ${host_ops_srcs}
)

target_include_directories(cust_optiling PRIVATE
    $ENV{ASCEND_HOME_PATH}/${ASCEND_ARCH_DIR}/include
    $ENV{ASCEND_HOME_PATH}/${ASCEND_ARCH_DIR}/asc/include/tiling
    $ENV{ASCEND_HOME_PATH}/${ASCEND_ARCH_DIR}/pkg_inc
    $ENV{ASCEND_HOME_PATH}/${ASCEND_ARCH_DIR}/pkg_inc/op_common
    $ENV{ASCEND_HOME_PATH}/${ASCEND_ARCH_DIR}/pkg_inc/base
    $ENV{ASCEND_HOME_PATH}/include
    $ENV{ASCEND_HOME_PATH}/asc/include/tiling
    ${CMAKE_CURRENT_SOURCE_DIR}/../op_kernel/arch35/include
    ${CMAKE_CURRENT_SOURCE_DIR}/../op_kernel/arch35/common
    ${CMAKE_CURRENT_SOURCE_DIR}/../op_kernel/arch35
)

set(SECURE_COMPILE_OPTIONS -fPIC -fstack-protector-all)
set(SECURE_LINK_OPTIONS -Wl,-z,relro -Wl,-z,now -Wl,-z,noexecstack)

target_compile_options(cust_optiling PRIVATE ${SECURE_COMPILE_OPTIONS})
target_link_options(cust_optiling PRIVATE ${SECURE_LINK_OPTIONS})

# =============================================================================
# ACLNN library (hand-written)
# =============================================================================
set(op_api_dir ${CMAKE_CURRENT_SOURCE_DIR}/../op_api)
set(op_api_srcs
    ${op_api_dir}/aclnn_quant_matmul_gelu.cpp
    ${op_api_dir}/quant_matmul_gelu.cpp
)
npu_op_library(cust_opapi ACLNN
    ${op_api_srcs}
)

target_include_directories(cust_opapi PRIVATE
    ${op_api_dir}
    $ENV{ASCEND_HOME_PATH}/${ASCEND_ARCH_DIR}/include
    $ENV{ASCEND_HOME_PATH}/${ASCEND_ARCH_DIR}/include/aclnn
    $ENV{ASCEND_HOME_PATH}/${ASCEND_ARCH_DIR}/asc/include
    $ENV{ASCEND_HOME_PATH}/${ASCEND_ARCH_DIR}/pkg_inc
    $ENV{ASCEND_HOME_PATH}/${ASCEND_ARCH_DIR}/pkg_inc/op_common
    $ENV{ASCEND_HOME_PATH}/${ASCEND_ARCH_DIR}/pkg_inc/base
    $ENV{ASCEND_HOME_PATH}/${ASCEND_ARCH_DIR}/pkg_inc/aicpu
    $ENV{ASCEND_HOME_PATH}/include
    $ENV{ASCEND_HOME_PATH}/include/aclnn
)

target_compile_options(cust_opapi PRIVATE ${SECURE_COMPILE_OPTIONS})
target_link_options(cust_opapi PRIVATE ${SECURE_LINK_OPTIONS})

# l0op::Contiguous / l0op::ViewCopy 等 L0 辅助算子定义在 libopapi.so 中，
# 必须显式链接以将其登记为 DT_NEEDED，否则安装校验阶段 dlopen 会报 undefined symbol。
find_library(CANN_NNOPBASE_LIB nnopbase
    PATHS $ENV{ASCEND_HOME_PATH}/${ASCEND_ARCH_DIR}/lib64 $ENV{ASCEND_HOME_PATH}/lib64)
find_library(CANN_OPAPI_LIB opapi
    PATHS $ENV{ASCEND_HOME_PATH}/${ASCEND_ARCH_DIR}/lib64 $ENV{ASCEND_HOME_PATH}/lib64)
target_link_libraries(cust_opapi PRIVATE ${CANN_NNOPBASE_LIB} ${CANN_OPAPI_LIB})

# =============================================================================
# Graph proto library (auto-generated)
# =============================================================================
file(GLOB proto_src ${ASCEND_AUTOGEN_PATH}/op_proto.cc)
set_source_files_properties(${proto_src} PROPERTIES GENERATED TRUE)
npu_op_library(cust_op_proto GRAPH
    ${host_ops_srcs}
    ${proto_src}
)

target_include_directories(cust_op_proto PRIVATE
    $ENV{ASCEND_HOME_PATH}/${ASCEND_ARCH_DIR}/include
    $ENV{ASCEND_HOME_PATH}/${ASCEND_ARCH_DIR}/asc/include/tiling
    $ENV{ASCEND_HOME_PATH}/${ASCEND_ARCH_DIR}/pkg_inc
    $ENV{ASCEND_HOME_PATH}/${ASCEND_ARCH_DIR}/pkg_inc/op_common
    $ENV{ASCEND_HOME_PATH}/${ASCEND_ARCH_DIR}/pkg_inc/base
    $ENV{ASCEND_HOME_PATH}/include
    ${CMAKE_CURRENT_SOURCE_DIR}/../op_kernel/arch35/include
    ${CMAKE_CURRENT_SOURCE_DIR}/../op_kernel/arch35/common
    ${CMAKE_CURRENT_SOURCE_DIR}/../op_kernel/arch35
)

target_compile_options(cust_op_proto PRIVATE ${SECURE_COMPILE_OPTIONS})
target_link_options(cust_op_proto PRIVATE ${SECURE_LINK_OPTIONS})

# =============================================================================
# Add libraries to package
# =============================================================================
npu_op_package_add(${package_name}
    LIBRARY
        cust_optiling
        cust_opapi
        cust_op_proto
)