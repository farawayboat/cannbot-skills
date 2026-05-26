#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <acl/acl.h>

extern "C" void tail_kernel(uint32_t blockDim, void* l2Ctrl, void* stream,
                             uint8_t* x, uint8_t* y, uint8_t* tiling);

int main() {
    int32_t deviceId = 0;
    aclrtSetDevice(deviceId);

    aclrtStream stream;
    aclrtCreateStream(&stream);

    int32_t rows = 257;
    int32_t cols = 128;
    int32_t tileRows = 128;

    size_t dataSize = rows * cols * sizeof(float);
    size_t tilingSize = sizeof(uint32_t) * 3;

    float* hX = (float*)malloc(dataSize);
    float* hY = (float*)malloc(dataSize);
    uint8_t* hTiling = (uint8_t*)malloc(tilingSize);

    for (int i = 0; i < rows * cols; i++) {
        hX[i] = 1.0f;
    }

    uint32_t* tilingData = (uint32_t*)hTiling;
    tilingData[0] = (uint32_t)rows;
    tilingData[1] = (uint32_t)cols;
    tilingData[2] = (uint32_t)tileRows;

    void* dX = nullptr;
    void* dY = nullptr;
    void* dTiling = nullptr;
    aclrtMalloc(&dX, dataSize, ACL_MEM_MALLOC_HUGE_ONLY);
    aclrtMalloc(&dY, dataSize, ACL_MEM_MALLOC_HUGE_ONLY);
    aclrtMalloc(&dTiling, tilingSize, ACL_MEM_MALLOC_HUGE_ONLY);

    aclrtMemcpy(dX, dataSize, hX, dataSize, ACL_MEMCPY_HOST_TO_DEVICE);
    aclrtMemcpy(dTiling, tilingSize, hTiling, tilingSize, ACL_MEMCPY_HOST_TO_DEVICE);

    tail_kernel(1, nullptr, stream,
                (uint8_t*)dX, (uint8_t*)dY, (uint8_t*)dTiling);

    aclrtSynchronizeStream(stream);

    aclrtMemcpy(hY, dataSize, dY, dataSize, ACL_MEMCPY_DEVICE_TO_HOST);

    int errors = 0;
    for (int i = 0; i < rows * cols; i++) {
        if (hY[i] != 2.0f) {
            errors++;
            if (errors <= 5) {
                printf("Error at %d: expected 2.0, got %f\n", i, hY[i]);
            }
        }
    }

    printf("Total errors: %d / %d\n", errors, rows * cols);

    aclrtFree(dX);
    aclrtFree(dY);
    aclrtFree(dTiling);
    free(hX);
    free(hY);
    free(hTiling);
    aclrtDestroyStream(stream);
    aclrtResetDevice(deviceId);
    return errors > 0 ? 1 : 0;
}
