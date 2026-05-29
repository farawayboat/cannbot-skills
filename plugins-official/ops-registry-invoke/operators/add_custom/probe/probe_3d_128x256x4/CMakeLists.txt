# ============================================================================
# CMake 构建配置 - AddCustom 穿刺验证 (probe_3d_128x256x4)
# 目标: 验证多维 [4,128,256] 展平后 Elementwise (TK_ELEWISE) 正确性
# ============================================================================

cmake_minimum_required(VERSION 3.16)

find_package(ASC REQUIRED)

project(add_custom_probe LANGUAGES ASC CXX)

set(CMAKE_CXX_STANDARD 17)

set(ACL_INCLUDE_DIR "$ENV{ASCEND_HOME_PATH}/aarch64-linux/include")
set(ACL_LIB_DIR "$ENV{ASCEND_HOME_PATH}/lib64")

# ============================================================================
# 可执行文件（直调验证）
# ============================================================================
add_executable(add_custom_probe op_host/add_custom.asc)

target_link_libraries(add_custom_probe PRIVATE
    tiling_api
    register
    platform
    unified_dlog
    dl
    m
    graph_base
)

target_include_directories(add_custom_probe PRIVATE
    ${CMAKE_CURRENT_SOURCE_DIR}/op_kernel
    ${CMAKE_CURRENT_SOURCE_DIR}/op_host
)

# NPU 架构: Ascend910B (DAV_2201)
target_compile_options(add_custom_probe PRIVATE
    $<$<COMPILE_LANGUAGE:ASC>:--npu-arch=dav-2201>
)
