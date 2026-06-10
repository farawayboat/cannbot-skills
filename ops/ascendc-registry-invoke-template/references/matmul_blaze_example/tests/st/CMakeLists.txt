# ----------------------------------------------------------------------------------------------------------
# Copyright (c) 2026 Huawei Technologies Co., Ltd.
# CMakeLists.txt for quant_matmul_gelu_example ST test
# ----------------------------------------------------------------------------------------------------------
cmake_minimum_required(VERSION 3.10)
project(aclnn_quant_matmul_gelu_example_test)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)

option(USE_MOCK "Use mock aclnn for testing without real operator" OFF)

if(USE_MOCK)
    add_definitions(-DUSE_MOCK_ACLNN)
    message(STATUS "Building with MOCK aclnn - CPU golden only")
else()
    message(STATUS "Building with REAL aclnn - NPU required")
endif()

if(NOT USE_MOCK)
    if(NOT DEFINED ENV{ASCEND_HOME_PATH})
        message(FATAL_ERROR "ASCEND_HOME_PATH environment variable is not set!")
    endif()
    
    set(CANN_ROOT $ENV{ASCEND_HOME_PATH})
    set(ASCENDCL_INCLUDE_DIRS ${CANN_ROOT}/include)
    set(ASCENDCL_LIBRARIES ${CANN_ROOT}/lib64/libascendcl.so)
    set(CANN_INCLUDE_DIRS ${CANN_ROOT}/include)
    set(CANN_LIBRARIES ${CANN_ROOT}/lib64/libopapi.so)
endif()

add_executable(test_aclnn_quant_matmul_gelu_example test_aclnn_quant_matmul_gelu_example.cpp)

if(NOT USE_MOCK)
    find_path(CUSTOM_OP_INCLUDE_DIR
        NAMES aclnn_quant_matmul_gelu_example.h
        PATHS 
            ${CANN_ROOT}/opp/vendors/quant_matmul_gelu_example_custom/op_api/include
            /usr/local/Ascend/opp/vendors/quant_matmul_gelu_example_custom/op_api/include
            $ENV{HOME}/Ascend/opp/vendors/quant_matmul_gelu_example_custom/op_api/include
    )
    
    if(CUSTOM_OP_INCLUDE_DIR)
        message(STATUS "Found custom operator include dir: ${CUSTOM_OP_INCLUDE_DIR}")
    else()
        message(FATAL_ERROR "Custom operator include directory not found. Install operator first.")
    endif()
    
    target_include_directories(test_aclnn_quant_matmul_gelu_example PRIVATE 
        ${ASCENDCL_INCLUDE_DIRS}
        ${CANN_INCLUDE_DIRS}
        ${CUSTOM_OP_INCLUDE_DIR}
    )
    
    find_library(CUSTOM_OP_LIBRARY cust_opapi
        PATHS 
            ${CANN_ROOT}/opp/vendors/quant_matmul_gelu_example_custom/op_api/lib
            /usr/local/Ascend/opp/vendors/quant_matmul_gelu_example_custom/op_api/lib
            $ENV{HOME}/Ascend/opp/vendors/quant_matmul_gelu_example_custom/op_api/lib
    )
    
    target_link_libraries(test_aclnn_quant_matmul_gelu_example 
        ${ASCENDCL_LIBRARIES}
        ${CANN_LIBRARIES}
        ${CANN_ROOT}/lib64/libnnopbase.so
        ${CUSTOM_OP_LIBRARY}
    )
endif()

install(TARGETS test_aclnn_quant_matmul_gelu_example DESTINATION bin)