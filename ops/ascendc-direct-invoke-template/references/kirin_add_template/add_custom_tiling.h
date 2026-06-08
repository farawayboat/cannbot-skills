#ifndef ADD_CUSTOM_TILING_H
#define ADD_CUSTOM_TILING_H

constexpr uint32_t TILE_LENGTH = 1024;
constexpr int32_t  DOUBLE_BUFFER = 2;   

struct AddTilingData {
    uint32_t totalLength;
    uint32_t blockNum;
    uint32_t numPerCore;
    uint32_t tailNumLastCore;
};

#endif // ADD_CUSTOM_TILING_H