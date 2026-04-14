/**
 * Standalone common utilities extracted from matmul_recipes.
 */

#ifndef COMMON_UTILS_H
#define COMMON_UTILS_H
#include <cstdint>
#include <iostream>
#include <stdexcept>
#include <string>

#define CHECK_COND(cond, msg)                                                                                  \
    do {                                                                                                       \
        if (!(cond)) {                                                                                         \
            throw std::runtime_error(                                                                          \
                std::string("Error: ") + msg + "\nFile: " + __FILE__ + "\nLine: " + std::to_string(__LINE__)); \
        }                                                                                                      \
    } while (0)

template <typename T>
inline T CeilDiv(T a, T b)
{
    if (b == 0) {
        return a;
    }
    return (a + b - 1) / b;
}

template <typename T>
inline T Align(T a, T b)
{
    return CeilDiv(a, b) * b;
}

template <typename T>
inline T FloorAlign(T a, T b)
{
    if (b == 0) {
        return a;
    }
    return a / b * b;
}

enum class DataType {
    FP4,
    FP8
};

template <DataType dataType, typename T>
constexpr T GetShapeWithDataType(T size)
{
    if constexpr (dataType == DataType::FP4) {
        return size << 1;
    } else {
        return size;
    }
}

template <DataType dataType, typename T>
constexpr T GetSizeWithDataType(T shape)
{
    if constexpr (dataType == DataType::FP4) {
        return (shape + 1) >> 1;
    } else {
        return shape;
    }
}

#endif // COMMON_UTILS_H
