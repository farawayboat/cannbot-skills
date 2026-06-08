# ----------------------------------------------------------------------------------------------------------
# Copyright (c) 2026 Huawei Technologies Co., Ltd.
# This program is free software, you can redistribute it and/or modify it under the terms and conditions of
# CANN Open Software License Agreement Version 2.0 (the "License").
# Please refer to the License for details. You may not use this file except in compliance with the License.
# THIS SOFTWARE IS PROVIDED ON AN "AS IS" BASIS, WITHOUT WARRANTIES OF ANY KIND, EITHER EXPRESS OR IMPLIED,
# INCLUDING BUT NOT LIMITED TO NON-INFRINGEMENT, MERCHANTABILITY, OR FITNESS FOR A PARTICULAR PURPOSE.
# See LICENSE in the root of the software repository for the full text of the License.
# ----------------------------------------------------------------------------------------------------------

# =============================================================================
# Kernel sources - Arch35 only (Ascend950 / DAV_3510)
# =============================================================================

npu_op_kernel_sources(ascendc_kernels
    OP_TYPE BlazeMatmulExample
    KERNEL_DIR .
    KERNEL_FILE blaze_matmul_example_arch35.cpp
)

# =============================================================================
# Blaze/tensor_api include paths
# =============================================================================
npu_op_kernel_options(ascendc_kernels BlazeMatmulExample
    OPTIONS
        -I${CMAKE_CURRENT_SOURCE_DIR}/arch35/include
        -I${CMAKE_CURRENT_SOURCE_DIR}/arch35/common
        -I${CMAKE_CURRENT_SOURCE_DIR}/../third_party/tensor_api
        -I${CMAKE_CURRENT_SOURCE_DIR}/../third_party/tensor_api/include
        -I${CMAKE_CURRENT_SOURCE_DIR}/../third_party/tensor_api/impl
)

# =============================================================================
# custom_compile_options.ini - opbuild 编译时使用的 include 路径
# opbuild 不读取 CMakeLists.txt 中的 npu_op_kernel_options，
# 因此需要在此文件中单独声明。
# =============================================================================
# (由 custom_compile_options.ini 文件提供)

# =============================================================================
# Build kernel library
# =============================================================================
npu_op_kernel_library(ascendc_kernels
    SRC_BASE ${CMAKE_CURRENT_SOURCE_DIR}
    TILING_LIBRARY cust_optiling
)

# =============================================================================
# Add to package
# =============================================================================
npu_op_package_add(${package_name}
    LIBRARY
        ascendc_kernels
)