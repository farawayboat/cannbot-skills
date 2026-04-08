cmake_minimum_required(VERSION 3.16)
project(all_gather_abs)

set(CMAKE_EXPORT_COMPILE_COMMANDS ON)

if(NOT CMAKE_BUILD_TYPE)
    set(CMAKE_BUILD_TYPE "Debug" CACHE STRING "Build type Release/Debug (default Debug)" FORCE)
endif()

set(SOC_VERSION "ascend950pr_957c" CACHE STRING "system on chip type")

if(DEFINED ENV{ASCEND_HOME_PATH})
    set(ASCEND_CANN_PACKAGE_PATH $ENV{ASCEND_HOME_PATH} CACHE STRING "CANN path from environment")
else()
    set(ASCEND_CANN_PACKAGE_PATH "/mnt/data/m00947052/Ascend/cann-9.0.0" CACHE STRING "CANN path (fallback)")
    message(WARNING "ASCEND_HOME_PATH not set, using fallback: ${ASCEND_CANN_PACKAGE_PATH}")
endif()

if(NOT DEFINED ENV{CMAKE_PREFIX_PATH})
    set(CMAKE_PREFIX_PATH ${ASCEND_CANN_PACKAGE_PATH}/tools/tikicpulib/lib/cmake)
endif()

file(GLOB KERNEL_FILES ${CMAKE_CURRENT_SOURCE_DIR}/all_gather_abs.cpp)

if(EXISTS ${ASCEND_CANN_PACKAGE_PATH}/compiler/tikcpp/ascendc_kernel_cmake)
    set(ASCENDC_CMAKE_DIR ${ASCEND_CANN_PACKAGE_PATH}/compiler/tikcpp/ascendc_kernel_cmake)
elseif(EXISTS ${ASCEND_CANN_PACKAGE_PATH}/tools/tikcpp/ascendc_kernel_cmake)
    set(ASCENDC_CMAKE_DIR ${ASCEND_CANN_PACKAGE_PATH}/tools/tikcpp/ascendc_kernel_cmake)
else()
    message(FATAL_ERROR "ascendc_kernel_cmake not found, check CANN installation")
endif()
include(${ASCENDC_CMAKE_DIR}/ascendc.cmake)

ascendc_library(ascendc_kernels SHARED ${KERNEL_FILES})
ascendc_include_directories(ascendc_kernels PRIVATE
    ${CMAKE_CURRENT_SOURCE_DIR}/kernel
    ${CMAKE_CURRENT_SOURCE_DIR}/include
)

add_executable(test_all_gather_abs ${CMAKE_CURRENT_SOURCE_DIR}/test/test_all_gather_abs.cpp)
target_compile_options(test_all_gather_abs PRIVATE -O2 -std=c++17 -D_GLIBCXX_USE_CXX11_ABI=0)
target_compile_definitions(test_all_gather_abs PRIVATE SOC_VERSION="${SOC_VERSION}")
target_include_directories(test_all_gather_abs PRIVATE
    ${ASCEND_CANN_PACKAGE_PATH}/pkg_inc
    ${ASCEND_CANN_PACKAGE_PATH}/include
    ${CMAKE_CURRENT_SOURCE_DIR}/kernel
    ${CMAKE_CURRENT_SOURCE_DIR}/include
)
target_link_libraries(test_all_gather_abs PRIVATE
    ascendc_kernels
    tiling_api
    platform
    pthread
    hccl
    hcomm
    register
)

install(TARGETS test_all_gather_abs
    LIBRARY DESTINATION ${CMAKE_INSTALL_LIBDIR}
    ARCHIVE DESTINATION ${CMAKE_INSTALL_LIBDIR}
    RUNTIME DESTINATION ${CMAKE_INSTALL_BINDIR}
)
