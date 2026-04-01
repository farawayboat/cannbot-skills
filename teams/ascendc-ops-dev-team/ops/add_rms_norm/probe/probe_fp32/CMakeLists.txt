cmake_minimum_required(VERSION 3.16)

find_package(ASC REQUIRED)

project(probe_fp32 LANGUAGES ASC CXX)

add_executable(probe_fp32 add_rms_norm_fp32.asc)
target_compile_options(probe_fp32 PRIVATE
    $<$<COMPILE_LANGUAGE:ASC>:--npu-arch=dav-2201>
)

