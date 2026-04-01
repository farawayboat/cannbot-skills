cmake_minimum_required(VERSION 3.16)

find_package(ASC REQUIRED)

project(probe_bf16 LANGUAGES ASC CXX)

add_executable(probe_bf16 add_rms_norm_bf16.asc)
target_compile_options(probe_bf16 PRIVATE
    $<$<COMPILE_LANGUAGE:ASC>:--npu-arch=dav-2201>
)
