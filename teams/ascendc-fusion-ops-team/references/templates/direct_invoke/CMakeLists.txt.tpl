cmake_minimum_required(VERSION 3.16)

find_package(ASC REQUIRED)

project({{op_name}} LANGUAGES ASC CXX)

add_executable({{op_name}} {{op_name}}.asc)
target_compile_options({{op_name}} PRIVATE
    $<$<COMPILE_LANGUAGE:ASC>:--npu-arch={{npu_arch}}>
)
