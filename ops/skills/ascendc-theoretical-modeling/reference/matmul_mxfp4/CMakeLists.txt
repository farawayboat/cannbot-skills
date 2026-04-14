cmake_minimum_required(VERSION 3.14)
project(tiling_standalone LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)

add_executable(tiling_gen main.cpp)
target_include_directories(tiling_gen PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/include)
