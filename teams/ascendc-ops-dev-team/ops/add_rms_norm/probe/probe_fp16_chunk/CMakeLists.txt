cmake_minimum_required(VERSION 3.16)

find_package(ASC REQUIRED)

project(probe_fp16_chunk LANGUAGES ASC CXX)

add_executable(probe_fp16_chunk add_rms_norm_chunk.asc)
target_compile_options(probe_fp16_chunk PRIVATE
    $<$<COMPILE_LANGUAGE:ASC>:--npu-arch=dav-2201>
)

