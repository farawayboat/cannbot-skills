# ============================================================
# CMakeLists.txt — Matmul 算子构建配置
# [MODIFY 1] project() — 修改工程名称
# [MODIFY 2] add_executable() — 修改 target 名称和源文件
# [CONFIG 1] --npu-arch — 编译目标架构（dav-3510 为 bisheng 编译架构）
# ============================================================

cmake_minimum_required(VERSION 3.16)

# 设置 bisheng 编译器路径
# [CONFIG] ASCEND_HOME_PATH 环境变量自动检测，或手动指定
if(DEFINED ENV{ASCEND_HOME_PATH})
    set(BISHENG_COMPILER "$ENV{ASCEND_HOME_PATH}/bin/bisheng")
else()
    set(BISHENG_COMPILER "/home/developer/Ascend/cann-9.0.0/bin/bisheng")
endif()
set(CMAKE_CXX_COMPILER "${BISHENG_COMPILER}" CACHE PATH "Ascend C compiler" FORCE)

find_package(ASC REQUIRED)

# [MODIFY] 工程名称
project(matmul_op LANGUAGES CXX ASC)

# [CONFIG] 编译选项
# --npu-arch=dav-3510 是 bisheng 编译器的编译目标架构，与运行时 NPU 无关
# 运行时目标通过 cannsim -s Ascend950 或实际 NPU 设备指定
set(ASCENDC_COMPILE_OPTS "-xasc" "--npu-arch=dav-3510" "-w" "-O3")

# 通用包含目录
set(COMMON_INCLUDES
    ${CMAKE_CURRENT_SOURCE_DIR}/common
    ${CMAKE_CURRENT_SOURCE_DIR}/include
    ${CMAKE_CURRENT_SOURCE_DIR}/third_party/tensor_api/include
    ${CMAKE_CURRENT_SOURCE_DIR}/third_party/tensor_api
)

# 通用链接库
set(COMMON_LIBS m dl platform tiling_api)

# ---- 单算子 target ----
# [MODIFY] target 名称和源文件
add_executable(matmul_swat src/matmul_swat.cpp)
target_include_directories(matmul_swat PRIVATE ${COMMON_INCLUDES})
target_compile_options(matmul_swat PRIVATE ${ASCENDC_COMPILE_OPTS})
target_link_libraries(matmul_swat PRIVATE ${COMMON_LIBS})

# ---- 融合算子 target（可选）----
# [EXTEND] 取消下方注释以启用融合算子构建
# add_executable(matmul_fused_swat src/matmul_fused_swat.cpp)
# target_include_directories(matmul_fused_swat PRIVATE ${COMMON_INCLUDES})
# target_compile_options(matmul_fused_swat PRIVATE ${ASCENDC_COMPILE_OPTS})
# target_link_libraries(matmul_fused_swat PRIVATE ${COMMON_LIBS})
