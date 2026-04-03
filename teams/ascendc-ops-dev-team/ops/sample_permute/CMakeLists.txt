cmake_minimum_required(VERSION 3.16)

find_package(ASC REQUIRED)

project(sample_permute_custom LANGUAGES ASC CXX)

add_executable(sample_permute_custom sample_permute.asc)

target_link_libraries(sample_permute_custom PRIVATE
    tiling_api
    register
    platform
    unified_dlog
    dl
    m
    graph_base
)

target_include_directories(sample_permute_custom PRIVATE
    ${CMAKE_CURRENT_SOURCE_DIR}
)

target_compile_options(sample_permute_custom PRIVATE
    $<$<COMPILE_LANGUAGE:ASC>:--npu-arch=dav-2201>
)
