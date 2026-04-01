# =============================================================================
# Kernel sources - Architecture-specific
# =============================================================================

# Arch32 chips: ascend910b
npu_op_kernel_sources(ascendc_kernels
    OP_TYPE AddRmsNormCustom
    KERNEL_DIR .
    KERNEL_FILE add_rms_norm_arch32.cpp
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
