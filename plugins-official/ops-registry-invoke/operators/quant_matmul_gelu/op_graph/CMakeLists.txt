# ----------------------------------------------------------------------------------------------------------
# Copyright (c) 2026 Huawei Technologies Co., Ltd.
# Graph build configuration for quant_matmul_gelu operator.
# ----------------------------------------------------------------------------------------------------------

# =============================================================================
# Verify proto header exists
# =============================================================================
file(GLOB proto_headers "${CMAKE_CURRENT_SOURCE_DIR}/*_proto.h")
if(NOT proto_headers)
    message(FATAL_ERROR "op_graph/ directory must contain at least one *_proto.h file with REG_OP definition")
endif()

# =============================================================================
# Add proto headers to GRAPH library include path
# =============================================================================
if(TARGET cust_op_proto)
    target_include_directories(cust_op_proto PRIVATE
        ${CMAKE_CURRENT_SOURCE_DIR}
    )
endif()