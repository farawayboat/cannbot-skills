# ----------------------------------------------------------------------------------------------------------
# CMakeLists.txt — dual_level_quant_batch_matmul <<<>>> direct invoke
#
# 目录结构:
#   kernel/  - NPU 计算层 (tilingdata.h + local_deps.h + kernel 实现 .h + entry.h)
#   host/    - Host 直调层 (main.asc + tiling.h/.cpp)
#
# [CONFIG] --npu-arch: dav-3510 (bisheng compile target, 与运行时 NPU 无关)
# [CONFIG] ASCEND_HOME_PATH: CANN SDK 安装路径
# ----------------------------------------------------------------------------------------------------------

cmake_minimum_required(VERSION 3.16)

# ── Platform detection (x86_64 / aarch64) ──
if(UNIX)
    set(_ascend_processor "${CMAKE_SYSTEM_PROCESSOR}")
    if(NOT _ascend_processor)
        set(_ascend_processor "${CMAKE_HOST_SYSTEM_PROCESSOR}")
    endif()
    if(NOT _ascend_processor)
        execute_process(COMMAND uname -m OUTPUT_VARIABLE _ascend_processor OUTPUT_STRIP_TRAILING_WHITESPACE)
    endif()
    set(SYSTEM_PREFIX "${_ascend_processor}-linux")
endif()

# ── Ascend SDK path ──
if(DEFINED ENV{ASCEND_HOME_PATH})
    set(ASCEND_DIR "$ENV{ASCEND_HOME_PATH}")
else()
    set(ASCEND_DIR "/home/developer/Ascend/cann-9.0.0")
endif()

# ── Set bisheng compiler ──
set(BISHENG_COMPILER "${ASCEND_DIR}/${SYSTEM_PREFIX}/ccec_compiler/bin/bisheng")
set(CMAKE_CXX_COMPILER "${BISHENG_COMPILER}" CACHE PATH "Ascend C compiler" FORCE)

find_package(ASC REQUIRED)

project(dual_level_quant_batch_matmul_direct LANGUAGES CXX ASC)

# ── Compile options ──
# --npu-arch=dav-3510: bisheng compile target (runtime target is set separately)
set(ASCENDC_COMPILE_OPTS "-xasc" "--npu-arch=dav-3510" "-w" "-O0")

# ── Include directories ──
set(COMMON_INCLUDES
    ${CMAKE_CURRENT_SOURCE_DIR}/kernel
    ${CMAKE_CURRENT_SOURCE_DIR}/host
    # CANN SDK headers
    ${ASCEND_DIR}/include
    ${ASCEND_DIR}/asc/include
    ${ASCEND_DIR}/asc/impl
    ${ASCEND_DIR}/compiler/tikcpp/tikcfw
    ${ASCEND_DIR}/compiler/tikcpp/tikcfw/impl
    ${ASCEND_DIR}/compiler/tikcpp/tikcfw/interface
    ${ASCEND_DIR}/compiler/ascendc/include/basic_api/impl
    ${ASCEND_DIR}/compiler/ascendc/include/highlevel_api/impl
    ${ASCEND_DIR}/compiler/ascendc/impl/aicore/basic_api
)

# ── Link libraries ──
set(COMMON_LIBS m dl platform tiling_api)

# ── Executable target ──
add_executable(dual_level_quant_batch_matmul_direct
    host/main.asc
    host/dual_level_quant_batch_matmul_tiling.cpp
)

target_include_directories(dual_level_quant_batch_matmul_direct PRIVATE ${COMMON_INCLUDES})
target_compile_options(dual_level_quant_batch_matmul_direct PRIVATE ${ASCENDC_COMPILE_OPTS})
target_link_libraries(dual_level_quant_batch_matmul_direct PRIVATE ${COMMON_LIBS})
