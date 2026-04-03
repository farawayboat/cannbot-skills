cmake_minimum_required(VERSION 3.16)

find_package(ASC REQUIRED)

project(probe_bf16_fullload LANGUAGES ASC CXX)

add_executable(probe_bf16_fullload sample_permute_bf16_fullload.asc)
target_compile_options(probe_bf16_fullload PRIVATE
    $<$<COMPILE_LANGUAGE:ASC>:--npu-arch=dav-2201>
)
