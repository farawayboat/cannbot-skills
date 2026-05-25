cmake_minimum_required(VERSION 3.16)

find_package(ASC REQUIRED)

project(conv2d_group LANGUAGES ASC CXX)

add_executable(conv2d_group
    conv2d_group.asc
    op_host/conv2d_tiling.cpp
)

target_include_directories(conv2d_group PRIVATE
    ${CMAKE_CURRENT_SOURCE_DIR}
    /home/hanrui/workspaces/cann-9.0.0/x86_64-linux/asc/include/basic_api
    /home/hanrui/workspaces/cann-9.0.0/x86_64-linux/asc/include
)

target_link_libraries(conv2d_group PRIVATE
    intf_pub
    ascendc_runtime
    ascendcl
    tiling_api
    register
    platform
    unified_dlog
    c_sec
    mmpa
    profapi
    runtime
    m
)

target_compile_options(conv2d_group PRIVATE
    $<$<COMPILE_LANGUAGE:ASC>:--npu-arch=dav-3510>
)

# Test: ops-nn runtime-tiling path (simulates conv2d_v2.cpp call chain)
add_executable(test_ops_nn_path
    test_ops_nn_path.asc
    op_host/conv2d_tiling.cpp
)

target_include_directories(test_ops_nn_path PRIVATE
    ${CMAKE_CURRENT_SOURCE_DIR}
    /home/hanrui/workspaces/cann-9.0.0/x86_64-linux/asc/include/basic_api
    /home/hanrui/workspaces/cann-9.0.0/x86_64-linux/asc/include
)

target_link_libraries(test_ops_nn_path PRIVATE
    intf_pub
    ascendc_runtime
    ascendcl
    tiling_api
    register
    platform
    unified_dlog
    c_sec
    mmpa
    profapi
    runtime
    m
)

target_compile_options(test_ops_nn_path PRIVATE
    $<$<COMPILE_LANGUAGE:ASC>:--npu-arch=dav-3510>
)

# Test: ops-nn header compatibility (includes ops-nn tiling types + our kernel)
add_executable(test_ops_compat
    test_ops_compat.asc
)

target_include_directories(test_ops_compat PRIVATE
    ${CMAKE_CURRENT_SOURCE_DIR}
    /home/hanrui/workspaces/ops-nn/conv/conv2d_v2/tests/ut/op_kernel
    /home/hanrui/workspaces/cann-9.0.0/x86_64-linux/asc/include/basic_api
    /home/hanrui/workspaces/cann-9.0.0/x86_64-linux/asc/include
)

target_link_libraries(test_ops_compat PRIVATE
    intf_pub
    ascendc_runtime
    ascendcl
    tiling_api
    register
    platform
    unified_dlog
    c_sec
    mmpa
    profapi
    runtime
    m
)

target_compile_options(test_ops_compat PRIVATE
    $<$<COMPILE_LANGUAGE:ASC>:--npu-arch=dav-3510>
)
