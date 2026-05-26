#ifndef ONLINE_SOFTMAX_TILING_H
#define ONLINE_SOFTMAX_TILING_H

#include <cstdint>

// 单一数据源：Tiling 结构体 + 常量，kernel 和 host 共用
struct OnlineSoftmaxTilingData {
    uint32_t D;          // head dimension
    uint32_t S2;         // K/V 序列长度
    uint32_t tileB;      // S2 方向 tile 大小
    uint32_t s2TileNum;  // tile 数量
    uint32_t lastTileB;  // 最后一个 tile 的有效大小
    float scale;         // 1/sqrt(D)
};

#endif // ONLINE_SOFTMAX_TILING_H
