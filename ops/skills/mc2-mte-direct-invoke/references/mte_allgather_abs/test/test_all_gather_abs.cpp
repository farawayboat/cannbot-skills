
#include <thread>
#include <iostream>
#include <vector>
#include <string>
#include <cstring>
#include <getopt.h>
#include <fstream>
#include <unistd.h>
#include <sys/file.h>
#include <sys/stat.h>
#include <cmath>
#include <cstdlib>
#include "hccl/hccl.h"
#include "acl/acl.h"
#include "hccl/hcom.h"
#include "securec.h"
#include "tiling/hccl/hccl_tiling.h"
#include "tiling_data.h"

using namespace std;
using namespace AllGatherAbsImpl;

static constexpr size_t FP16_SIZE = 2;

static inline float FP16ToFloat(uint16_t h)
{
    uint32_t sign = (h >> 15) & 0x1;
    uint32_t exponent = (h >> 10) & 0x1F;
    uint32_t mantissa = h & 0x3FF;
    float result;
    if (exponent == 0) {
        if (mantissa == 0) {
            result = 0.0f;
        } else {
            result = ldexpf((float)mantissa / 1024.0f, -14);
        }
    } else if (exponent == 31) {
        result = (mantissa == 0) ? INFINITY : NAN;
    } else {
        result = ldexpf(1.0f + (float)mantissa / 1024.0f, (int)exponent - 15);
    }
    return sign ? -result : result;
}

static inline uint16_t FloatToFP16(float f)
{
    uint32_t x;
    memcpy(&x, &f, sizeof(float));
    uint32_t sign = (x >> 16) & 0x8000;
    int32_t exponent = ((x >> 23) & 0xFF) - 127 + 15;
    uint32_t mantissa = (x >> 13) & 0x3FF;
    if (exponent <= 0) {
        if (exponent < -10) return sign;
        mantissa = (mantissa | 0x400) >> (1 - exponent);
        return sign | mantissa;
    } else if (exponent >= 31) {
        return sign | 0x7C00;
    }
    return sign | (exponent << 10) | mantissa;
}

#define CHECK_RET(cond, return_expr) \
    do {                             \
        if (!(cond)) {               \
            return_expr;             \
        }                            \
    } while (0)

#define LOG_PRINT(message, ...)         \
    do {                                \
        printf(message, ##__VA_ARGS__); \
    } while (0)

constexpr int64_t BLOCK_NUM = 64;
int streamWithTimeout = 10000;

int gRankId = 0;
int gRankSize = 2;
int64_t gDataLen = 1024;
int64_t gWorkSpaceSize = 256 * 1024 * 1024;
int64_t gHcclBufferSize = []() {
    const char* envStr = getenv("HCCL_BUFFSIZE");
    return (envStr != nullptr) ? atoll(envStr) : 200;
}();
std::string gOutputDir = ".";

extern "C" void all_gather_abs_demo(uint32_t blockDim, void* stream,
    uint8_t* x, uint8_t* y, uint8_t* workspaceGM, uint8_t* mc2Context, uint8_t* tilingGM);

extern "C" HcclResult HcclAllocComResourceByTiling(HcclComm comm, void *stream, void *mc2Tiling, void **commContext);

int64_t GetShapeSize(const std::vector<int64_t> &shape)
{
    int64_t shape_size = 1;
    for (auto i : shape) {
        shape_size *= i;
    }
    return shape_size;
}

void GenerateRandomFP16Data(uint16_t* data, int64_t count)
{
    srand(42 + gRankId);
    for (int64_t i = 0; i < count; ++i) {
        float val = ((float)rand() / RAND_MAX) * 2.0f - 1.0f;
        data[i] = FloatToFP16(val);
    }
}

void CPUReferenceAllGatherAbs(uint16_t** inputs, uint16_t* output, int64_t rankDim, int64_t perRankLen)
{
    for (int r = 0; r < rankDim; ++r) {
        for (int64_t i = 0; i < perRankLen; ++i) {
            float fval = FP16ToFloat(inputs[r][i]);
            float absval = fabsf(fval);
            output[r * perRankLen + i] = FloatToFP16(absval);
        }
    }
}

int WriteFile(const std::string &filePath, const void *buffer, size_t size)
{
    if (buffer == nullptr) {
        printf("Write file failed. Buffer is nullptr.\n");
        return -1;
    }
    int fd = open(filePath.c_str(), O_RDWR | O_CREAT, 0666);
    if (fd < 0) {
        printf("Open file failed. path = %s\n", filePath.c_str());
        return -1;
    }
    if (flock(fd, LOCK_EX) == -1) {
        close(fd);
        return -1;
    }
    if (lseek(fd, 0, SEEK_SET) == -1) {
        flock(fd, LOCK_UN);
        close(fd);
        return -1;
    }
    ssize_t written = write(fd, static_cast<const char *>(buffer), size);
    if (written < 0 || static_cast<size_t>(written) != size) {
        flock(fd, LOCK_UN);
        close(fd);
        return -1;
    }
    flock(fd, LOCK_UN);
    close(fd);
    return ACL_SUCCESS;
}

int CreateTilingDataAndContext(const char* hcomName, aclrtStream stream,
    void **deviceTilingAddr, void **deviceContextAddr)
{
    AllGatherAbsTilingData *tilingData = new AllGatherAbsTilingData();
    if (tilingData == nullptr) {
        LOG_PRINT("[ERROR] tilingData is nullptr\n");
        return -1;
    }
    *tilingData = {};

    tilingData->tilingInfo.perRankLen = gDataLen / gRankSize;
    tilingData->tilingInfo.aivNum = BLOCK_NUM;
    tilingData->tilingInfo.totalWinSize = gHcclBufferSize;

    AscendC::Mc2CcTilingConfig mc2CcTilingConfig(hcomName, 6, "AlltoAll=level0:fullmesh;level1:pairwise");
    mc2CcTilingConfig.SetCommEngine(3);

    int ret = mc2CcTilingConfig.GetTiling(tilingData->mc2InitTiling);
    CHECK_RET(ret == ACL_SUCCESS, LOG_PRINT("[ERROR] GetTiling mc2InitTiling failed. ret = %d\n", ret); return ret);
    ret = mc2CcTilingConfig.GetTiling(tilingData->mc2CcTiling);
    CHECK_RET(ret == ACL_SUCCESS, LOG_PRINT("[ERROR] GetTiling mc2CcTiling failed. ret = %d\n", ret); return ret);

    int tilingSize = sizeof(AllGatherAbsTilingData);
    ret = aclrtMalloc(deviceTilingAddr, tilingSize, ACL_MEM_MALLOC_HUGE_FIRST);
    CHECK_RET(ret == ACL_SUCCESS, LOG_PRINT("[ERROR] aclrtMalloc TilingData failed. ret: %d\n", ret); return ret);
    ret = aclrtMemcpy(*deviceTilingAddr, tilingSize, tilingData, tilingSize, ACL_MEMCPY_HOST_TO_DEVICE);
    CHECK_RET(ret == ACL_SUCCESS, LOG_PRINT("[ERROR] aclrtMemcpy TilingData failed. ret: %d\n", ret); return ret);

    HcclComm commHandle;
    ret = HcomGetCommHandleByGroup(hcomName, &commHandle);
    CHECK_RET(ret == ACL_SUCCESS, LOG_PRINT("[ERROR] HcomGetCommHandleByGroup failed. ret = %d\n", ret); return ret);

    void *mc2Context = nullptr;
    ret = HcclAllocComResourceByTiling(commHandle, stream, tilingData, &mc2Context);
    CHECK_RET(ret == ACL_SUCCESS, LOG_PRINT("[ERROR] HcclAllocComResourceByTiling failed. ret = %d\n", ret); return ret);

    if (mc2Context == nullptr) {
        LOG_PRINT("[ERROR] mc2Context is nullptr\n");
        return -1;
    }

    constexpr size_t mc2ContextSize = sizeof(AllGatherAbsImpl::HcclA5OpResParam);
    ret = aclrtMalloc(deviceContextAddr, mc2ContextSize, ACL_MEM_MALLOC_HUGE_FIRST);
    CHECK_RET(ret == ACL_SUCCESS, LOG_PRINT("[ERROR] aclrtMalloc Mc2Context failed. ret: %d\n", ret); return ret);
    ret = aclrtMemcpy(*deviceContextAddr, mc2ContextSize, mc2Context, mc2ContextSize, ACL_MEMCPY_HOST_TO_DEVICE);
    CHECK_RET(ret == ACL_SUCCESS, LOG_PRINT("[ERROR] aclrtMemcpy Mc2Context failed. ret: %d\n", ret); return ret);

    delete tilingData;
    return ACL_SUCCESS;
}

struct Args {
    uint32_t rankId;
    HcclComm hcclComm;
    aclrtStream stream;
    aclrtContext context;
};

int LaunchOneThread(Args &args)
{
    int ret = aclrtSetCurrentContext(args.context);
    CHECK_RET(ret == ACL_SUCCESS, LOG_PRINT("[ERROR] aclrtSetCurrentContext failed. ret = %d\n", ret); return ret);

    char hcomName[128] = {0};
    ret = HcclGetCommName(args.hcclComm, hcomName);
    CHECK_RET(ret == ACL_SUCCESS, LOG_PRINT("[ERROR] HcclGetCommName failed. ret = %d\n", ret); return ret);
    LOG_PRINT("[INFO] rank = %d, hcomName = %s\n", args.rankId, hcomName);

    void *xDeviceAddr = nullptr;
    void *yDeviceAddr = nullptr;
    void *workspaceAddr = nullptr;
    void *tilingAddr = nullptr;
    void *mc2ContextAddr = nullptr;

    ret = CreateTilingDataAndContext(hcomName, args.stream, &tilingAddr, &mc2ContextAddr);
    CHECK_RET(ret == ACL_SUCCESS, LOG_PRINT("[ERROR] CreateTilingDataAndContext failed. ret = %d\n", ret); return ret);

    int64_t perRankLen = gDataLen / gRankSize;
    int64_t totalBytes = gDataLen * FP16_SIZE;

    ret = aclrtMalloc(&xDeviceAddr, perRankLen * FP16_SIZE, ACL_MEM_MALLOC_HUGE_FIRST);
    CHECK_RET(ret == ACL_SUCCESS, LOG_PRINT("[ERROR] aclrtMalloc x failed. ret: %d\n", ret); return ret);

    uint16_t *xHost;
    aclrtMallocHost(reinterpret_cast<void**>(&xHost), perRankLen * FP16_SIZE);
    GenerateRandomFP16Data(xHost, perRankLen);
    ret = aclrtMemcpy(xDeviceAddr, perRankLen * FP16_SIZE, xHost, perRankLen * FP16_SIZE, ACL_MEMCPY_HOST_TO_DEVICE);
    CHECK_RET(ret == ACL_SUCCESS, LOG_PRINT("[ERROR] aclrtMemcpy x failed. ret: %d\n", ret); return ret);

    ret = aclrtMalloc(&yDeviceAddr, totalBytes, ACL_MEM_MALLOC_HUGE_FIRST);
    CHECK_RET(ret == ACL_SUCCESS, LOG_PRINT("[ERROR] aclrtMalloc y failed. ret: %d\n", ret); return ret);

    if (gWorkSpaceSize > 0) {
        ret = aclrtMalloc(&workspaceAddr, gWorkSpaceSize, ACL_MEM_MALLOC_HUGE_FIRST);
        CHECK_RET(ret == ACL_SUCCESS, LOG_PRINT("[ERROR] aclrtMalloc workspace failed. ret: %d\n", ret); return ret);
    }

    LOG_PRINT("[INFO] rank=%d Launching kernel: dataLen=%ld, rankDim=%d, blockDim=%ld\n",
        args.rankId, gDataLen, gRankSize, BLOCK_NUM);

    all_gather_abs_demo(BLOCK_NUM, args.stream,
        (uint8_t*)xDeviceAddr, (uint8_t*)yDeviceAddr,
        (uint8_t*)workspaceAddr, (uint8_t*)mc2ContextAddr, (uint8_t*)tilingAddr);

    ret = aclrtSynchronizeStreamWithTimeout(args.stream, streamWithTimeout);
    CHECK_RET(ret == ACL_SUCCESS, LOG_PRINT("[ERROR] aclrtSynchronizeStreamWithTimeout failed. ret = %d\n", ret); return ret);
    LOG_PRINT("[INFO] rank=%d kernel executed successfully\n", args.rankId);

    uint16_t *yHost;
    aclrtMallocHost(reinterpret_cast<void**>(&yHost), totalBytes);
    ret = aclrtMemcpy(yHost, totalBytes, yDeviceAddr, totalBytes, ACL_MEMCPY_DEVICE_TO_HOST);
    CHECK_RET(ret == ACL_SUCCESS, LOG_PRINT("[ERROR] aclrtMemcpy y failed. ret: %d\n", ret); return ret);

    std::string outFile = gOutputDir + "/output_rank" + std::to_string(args.rankId) + ".bin";
    WriteFile(outFile, yHost, totalBytes);

    LOG_PRINT("[INFO] rank=%d output written to %s\n", args.rankId, outFile.c_str());

    std::string inFile = gOutputDir + "/input_rank" + std::to_string(args.rankId) + ".bin";
    WriteFile(inFile, xHost, perRankLen * FP16_SIZE);
    LOG_PRINT("[INFO] rank=%d input written to %s\n", args.rankId, inFile.c_str());

    aclrtFreeHost(xHost);
    aclrtFreeHost(yHost);
    aclrtFree(xDeviceAddr);
    aclrtFree(yDeviceAddr);
    if (workspaceAddr) aclrtFree(workspaceAddr);
    aclrtFree(mc2ContextAddr);
    aclrtFree(tilingAddr);

    return ACL_SUCCESS;
}

int main(int argc, char *argv[])
{
    static const struct option longOptions[] = {
        {"rank_id",     1, 0, 'a'},
        {"rank_size",   1, 0, 's'},
        {"data_len",    1, 0, 'l'},
        {"output_dir",  1, 0, 'o'},
        {0, 0, 0, 0}
    };

    int opt;
    while ((opt = getopt_long(argc, argv, "a:s:l:o:", longOptions, nullptr)) != -1) {
        switch (opt) {
            case 'a': gRankId = atoi(optarg); break;
            case 's': gRankSize = atoi(optarg); break;
            case 'l': gDataLen = atoll(optarg); break;
            case 'o': gOutputDir = optarg; break;
        }
    }

    LOG_PRINT("[INFO] Config: rankId=%d, rankSize=%d, dataLen=%ld\n", gRankId, gRankSize, gDataLen);

    int ret = aclInit(nullptr);
    CHECK_RET(ret == ACL_SUCCESS, LOG_PRINT("[ERROR] aclInit failed. ret = %d\n", ret); return ret);

    aclrtStream stream;
    aclrtContext context;
    HcclComm comms;

    ret = aclrtSetDevice(gRankId);
    CHECK_RET(ret == ACL_SUCCESS, LOG_PRINT("[ERROR] aclrtSetDevice failed. ret = %d\n", ret); return ret);

    ret = aclrtCreateContext(&context, gRankId);
    CHECK_RET(ret == ACL_SUCCESS, LOG_PRINT("[ERROR] aclrtCreateContext failed. ret = %d\n", ret); return ret);

    ret = aclrtCreateStream(&stream);
    CHECK_RET(ret == ACL_SUCCESS, LOG_PRINT("[ERROR] aclrtCreateStream failed. ret = %d\n", ret); return ret);

    HcclCommConfig config;
    HcclCommConfigInit(&config);
    config.hcclDeterministic = 1;
    config.hcclBufferSize = gHcclBufferSize;
    // config.hcclOpExpansionMode = 3;  // 通常不需要，SetCommEngine(3) 已足够
    ret = strcpy_s(config.hcclCommName, COMM_NAME_MAX_LENGTH - 1, "hccl_comm_all_gather");
    CHECK_RET(ret == ACL_SUCCESS, LOG_PRINT("[ERROR] hcclCommName strcpy failed.\n"); return ret);

    const char* rankTableFile = getenv("RANK_TABLE_FILE");
    CHECK_RET(rankTableFile != nullptr, LOG_PRINT("[ERROR] RANK_TABLE_FILE not set.\n"); return -1);

    ret = HcclCommInitClusterInfoConfig(rankTableFile, gRankId, &config, &comms);
    CHECK_RET(ret == ACL_SUCCESS, LOG_PRINT("[ERROR] HcclCommInitClusterInfoConfig failed. ret = %d\n", ret); return ret);

    Args args;
    args.rankId = gRankId;
    args.hcclComm = comms;
    args.stream = stream;
    args.context = context;

    ret = LaunchOneThread(args);
    CHECK_RET(ret == ACL_SUCCESS, LOG_PRINT("[ERROR] LaunchOneThread failed. ret = %d\n", ret); return ret);

    HcclCommDestroy(comms);
    aclrtDestroyStream(stream);
    aclrtDestroyContext(context);
    aclrtResetDevice(gRankId);
    aclFinalize();

    LOG_PRINT("[INFO] rank=%d completed successfully\n", gRankId);
    return 0;
}