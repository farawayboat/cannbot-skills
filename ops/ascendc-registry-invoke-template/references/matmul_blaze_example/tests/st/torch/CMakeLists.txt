# ----------------------------------------------------------------------------------------------------------
# CMakeLists.txt for quant_matmul_gelu_example ST test (PyTorch adapter)
# ----------------------------------------------------------------------------------------------------------
cmake_minimum_required(VERSION 3.10)
project(aclnn_quant_matmul_gelu_example_torch_test)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)

find_package(Torch REQUIRED)
message(STATUS "PyTorch version: ${TORCH_VERSION}")

if(NOT DEFINED ENV{ASCEND_HOME_PATH})
    message(FATAL_ERROR "ASCEND_HOME_PATH environment variable is not set!")
endif()

set(CANN_ROOT $ENV{ASCEND_HOME_PATH})
set(ASCENDCL_INCLUDE_DIRS ${CANN_ROOT}/include)
set(ASCENDCL_LIBRARIES ${CANN_ROOT}/lib64/libascendcl.so)
set(CANN_LIBRARIES ${CANN_ROOT}/lib64/libopapi.so)

execute_process(
    COMMAND python3 -c "import torch_npu; import os; print(os.path.dirname(torch_npu.__file__))"
    OUTPUT_VARIABLE TORCH_NPU_ROOT
    OUTPUT_STRIP_TRAILING_WHITESPACE
    ERROR_QUIET
)

if(TORCH_NPU_ROOT)
    set(TORCH_NPU_INCLUDE_DIR "${TORCH_NPU_ROOT}/include")
endif()

find_library(TORCH_NPU_LIBRARY torch_npu
    PATHS ${TORCH_NPU_ROOT}/lib
    PATH_SUFFIXES lib
)

find_path(CUSTOM_OP_INCLUDE_DIR
    NAMES aclnn_quant_matmul_gelu_example.h
    PATHS
        ${CANN_ROOT}/opp/vendors/quant_matmul_gelu_example_custom/op_api/include
        /usr/local/Ascend/opp/vendors/quant_matmul_gelu_example_custom/op_api/include
        $ENV{HOME}/Ascend/opp/vendors/quant_matmul_gelu_example_custom/op_api/include
)

find_library(CUSTOM_OP_LIBRARY cust_opapi
    PATHS
        ${CANN_ROOT}/opp/vendors/quant_matmul_gelu_example_custom/op_api/lib
        /usr/local/Ascend/opp/vendors/quant_matmul_gelu_example_custom/op_api/lib
        $ENV{HOME}/Ascend/opp/vendors/quant_matmul_gelu_example_custom/op_api/lib
)

add_library(torch_adapter SHARED torch_adapter.cpp)

target_include_directories(torch_adapter PRIVATE
    ${TORCH_INCLUDE_DIRS}
    ${TORCH_NPU_INCLUDE_DIR}
    ${ASCENDCL_INCLUDE_DIRS}
    ${CUSTOM_OP_INCLUDE_DIR}
)

target_link_libraries(torch_adapter PRIVATE
    ${TORCH_LIBRARIES}
    ${ASCENDCL_LIBRARIES}
    ${CANN_LIBRARIES}
    ${CANN_ROOT}/lib64/libnnopbase.so
    ${CUSTOM_OP_LIBRARY}
    ${TORCH_NPU_LIBRARY}
)

get_filename_component(CUSTOM_OP_LIB_DIR ${CUSTOM_OP_LIBRARY} DIRECTORY)
get_filename_component(TORCH_NPU_LIB_DIR ${TORCH_NPU_LIBRARY} DIRECTORY)
target_link_options(torch_adapter PRIVATE
    "-Wl,-rpath,${CUSTOM_OP_LIB_DIR}"
    "-Wl,-rpath,${CANN_ROOT}/lib64"
    "-Wl,-rpath,${TORCH_NPU_LIB_DIR}"
)

install(TARGETS torch_adapter DESTINATION lib)