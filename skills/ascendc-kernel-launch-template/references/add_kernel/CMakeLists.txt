# ============================================================================
# CMake 构建配置 - Ascend C Kernel 直调
# ============================================================================
#
# [MODIFY] 创建新算子时修改:
# 1. add_executable 的目标名和源文件名
# 2. target_compile_options 中的目标名
# ============================================================================

cmake_minimum_required(VERSION 3.16)

find_package(ASC REQUIRED)

project(kernel_samples LANGUAGES ASC CXX)

# [MODIFY] 目标名 add → <your_op>，源文件 add.asc → <your_op>.asc
add_executable(add add.asc)

# [CONFIG] NPU 架构配置
# - dav-2201: Atlas A2 系列（默认）
# - dav-3510: Atlas A3 系列
# 更多架构详见 ascendc-npu-arch skill
target_compile_options(add PRIVATE
    $<$<COMPILE_LANGUAGE:ASC>:--npu-arch=dav-2201>
)
