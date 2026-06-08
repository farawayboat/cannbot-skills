# ----------------------------------------------------------------------------------------------------------
# Copyright (c) 2026 Huawei Technologies Co., Ltd.
# Kernel build configuration for quant_matmul_gelu operator.
# ----------------------------------------------------------------------------------------------------------

# =============================================================================
# Kernel sources - Arch35 only (Ascend950 / DAV_3510)
# =============================================================================
npu_op_kernel_sources(ascendc_kernels
    OP_TYPE QuantMatmulGelu
    KERNEL_DIR .
    KERNEL_FILE quant_matmul_gelu_arch35.cpp
)

# =============================================================================
# Add Blaze/tensor_api include paths via kernel compile options
# =============================================================================
npu_op_kernel_options(ascendc_kernels QuantMatmulGelu
    OPTIONS
        -I${CMAKE_CURRENT_SOURCE_DIR}/arch35/include
        -I${CMAKE_CURRENT_SOURCE_DIR}/arch35/common
        -I${CMAKE_CURRENT_SOURCE_DIR}/../third_party/tensor_api
        -I${CMAKE_CURRENT_SOURCE_DIR}/../third_party/tensor_api/include
        -I${CMAKE_CURRENT_SOURCE_DIR}/../third_party/tensor_api/impl
)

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