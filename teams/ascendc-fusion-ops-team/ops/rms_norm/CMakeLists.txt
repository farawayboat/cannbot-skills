cmake_minimum_required(VERSION 3.16)

find_package(ASC REQUIRED)

project(rms_norm LANGUAGES ASC CXX)

# Detect CANN paths
if(DEFINED ENV{ASCEND_HOME_PATH})
    set(ASCEND_DIR $ENV{ASCEND_HOME_PATH})
elseif(DEFINED ENV{ASCEND_TOOLKIT_HOME})
    set(ASCEND_DIR $ENV{ASCEND_TOOLKIT_HOME})
else()
    set(ASCEND_DIR "/usr/local/Ascend/ascend-toolkit/latest")
endif()

set(ASCEND_LINUX "${ASCEND_DIR}/aarch64-linux")

add_executable(rms_norm rms_norm.asc)

target_compile_options(rms_norm PRIVATE
    $<$<COMPILE_LANGUAGE:ASC>:--npu-arch=dav-2201>
)

target_include_directories(rms_norm PRIVATE
    ${CMAKE_CURRENT_SOURCE_DIR}
    ${ASCEND_LINUX}/include
    ${ASCEND_LINUX}/asc/include
    ${ASCEND_LINUX}/asc/include/experiment
)

target_link_directories(rms_norm PRIVATE
    ${ASCEND_LINUX}/lib64
    ${ASCEND_LINUX}/lib64/device
)

target_link_libraries(rms_norm PRIVATE
    ascendcl runtime
)
