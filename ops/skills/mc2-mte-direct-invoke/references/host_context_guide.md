# Host 侧 Context 构造指南

MC2 MTE 通信算子的 Host 侧与普通 Kernel 直调有显著差异：需要初始化 HCCL 通信域、构造通信 Tiling、分配通信资源、生成 mc2Context。本文档详述这些步骤。

## 与普通算子 Host 侧的对比

| 步骤 | 普通算子 (add_kernel) | MC2 MTE 算子 |
|------|----------------------|-------------|
| 初始化 | `aclInit` + `aclrtSetDevice` | `aclInit` + `aclrtSetDevice` + **HCCL 通信域** |
| Tiling | 自定义结构体 | `Mc2InitTiling` + `Mc2CcTiling` + 自定义 |
| Context | 无 | **`HcclAllocComResourceByTiling` → mc2Context** |
| 内存 | `aclrtMalloc` 输入/输出 | `aclrtMalloc` 输入/输出 + **workspace** |
| Kernel 参数 | `x, y, z, tiling` | `x, y, workspace, mc2Context, tiling` |
| 多卡 | 单卡单进程 | **多 rank 多进程/多线程** |
| 环境变量 | `ASCEND_HOME_PATH` | `ASCEND_HOME_PATH` + **`RANK_TABLE_FILE`** |

## 完整初始化流程

### Step 1：环境准备

```bash
# 必需环境变量
export ASCEND_HOME_PATH=/path/to/cann
source ${ASCEND_HOME_PATH}/set_env.sh
export RANK_TABLE_FILE=/path/to/ranktable.json
```

`RANK_TABLE_FILE` 是一个 JSON 文件，描述参与通信的所有 NPU 设备信息。

### Step 2：ACL + HCCL 初始化

```cpp
// 1. ACL 初始化
aclInit(nullptr);
aclrtSetDevice(rankId);
aclrtCreateContext(&context, rankId);
aclrtCreateStream(&stream);

// 2. HCCL 通信域初始化
HcclCommConfig config;
HcclCommConfigInit(&config);
config.hcclDeterministic = 1;
config.hcclBufferSize = hcclBufferSize;  // Win Area 大小（MB）
strcpy_s(config.hcclCommName, COMM_NAME_MAX_LENGTH - 1, "hccl_comm_my_op");

const char* rankTableFile = getenv("RANK_TABLE_FILE");
HcclComm comms;
HcclCommInitClusterInfoConfig(rankTableFile, rankId, &config, &comms);
```

**关键参数说明：**

| 参数 | 说明 |
|------|------|
| `hcclDeterministic` | 确定性通信，设为 1 |
| `hcclBufferSize` | Win Area 大小（MB），影响可传输的数据量上限。从环境变量 `HCCL_BUFFSIZE` 获取，未设置时默认 200。示例：`export HCCL_BUFFSIZE=2048` |
| `hcclCommName` | 通信域名称，同一通信组内所有 rank 使用相同名称 |

### Step 3：获取 hcomName

```cpp
char hcomName[128] = {0};
HcclGetCommName(comms, hcomName);
```

`hcomName` 是 HCCL 内部分配的通信组名称，后续 `Mc2CcTilingConfig` 构造函数需要它。

### Step 4：构造 Tiling 数据

[MODIFY] Tiling 结构体定义（`include/tiling_data.h`）：

```cpp
struct YourOpTilingInfo {
    uint64_t perRankLen;     // 每个 rank 的数据长度（元素数）
    uint64_t aivNum;         // AIV 核数量
    uint64_t totalWinSize;   // Win Area 大小（MB）
    // [MODIFY] 添加你的算子特定参数
};

struct YourOpTilingData {
    Mc2InitTiling mc2InitTiling;     // 必须是第一个字段
    Mc2CcTiling mc2CcTiling;         // 通信任务 Tiling
    YourOpTilingInfo tilingInfo;     // 自定义 Tiling
};
```

**约束**：`Mc2InitTiling` 必须是 Tiling 结构体的第一个字段。

填充 Tiling：

```cpp
YourOpTilingData *tilingData = new YourOpTilingData();
*tilingData = {};

// [MODIFY] 填充自定义字段
tilingData->tilingInfo.perRankLen = dataLen / rankSize;
tilingData->tilingInfo.aivNum = BLOCK_NUM;  // 通常 64
tilingData->tilingInfo.totalWinSize = hcclBufferSize;

// 填充 HCCL Tiling（通过 Mc2CcTilingConfig API）
//
// 构造函数参数：
//   hcomName:   通信域名称
//   opType:     6 = HCCL_CMD_ALLGATHER（参见 HcclCMDType 枚举）
//   algConfig:  算法配置（Ascend 950 仅支持 FullMesh，该参数为预留字段）
//
AscendC::Mc2CcTilingConfig mc2Config(hcomName, 6,
    "AlltoAll=level0:fullmesh;level1:pairwise");

// [关键] 设置通信引擎为 MTE（值 = 3）
mc2Config.SetCommEngine(3);

mc2Config.GetTiling(tilingData->mc2InitTiling);
mc2Config.GetTiling(tilingData->mc2CcTiling);
```

**通信引擎说明**：

| 值 | 引擎 | 说明 |
|----|------|------|
| 0 | 默认 | 由框架选择 |
| 1 | RDMA | 远程直接内存访问 |
| 3 | MTE | 本 skill 使用，MTE 引擎直接读写 Win Area |

### Step 5：分配通信资源（获取 mc2Context）

这是 MC2 算子特有的关键步骤：

```cpp
// 获取通信句柄
HcclComm commHandle;
HcomGetCommHandleByGroup(hcomName, &commHandle);

// 分配通信资源，获取 mc2Context（包含所有 rank 的 Win Area 地址）
void *mc2Context = nullptr;
HcclAllocComResourceByTiling(commHandle, stream, tilingData, &mc2Context);
```

`HcclAllocComResourceByTiling` 做了什么：
1. 根据 Tiling 中的 `hcclBufferSize` 分配每个 rank 的 Win Area
2. 建立 rank 间的地址映射（`windowsIn[]`、`windowsOut[]`）
3. 返回 `HcclA5OpResParam` 结构体指针

### Step 6：拷贝到 Device 并启动 Kernel

```cpp
// 拷贝 Tiling 数据到 Device
void *deviceTilingAddr = nullptr;
aclrtMalloc(&deviceTilingAddr, sizeof(YourOpTilingData), ACL_MEM_MALLOC_HUGE_FIRST);
aclrtMemcpy(deviceTilingAddr, sizeof(YourOpTilingData),
    tilingData, sizeof(YourOpTilingData), ACL_MEMCPY_HOST_TO_DEVICE);

// 拷贝 mc2Context 到 Device
constexpr size_t mc2ContextSize = sizeof(HcclA5OpResParam);
void *deviceContextAddr = nullptr;
aclrtMalloc(&deviceContextAddr, mc2ContextSize, ACL_MEM_MALLOC_HUGE_FIRST);
aclrtMemcpy(deviceContextAddr, mc2ContextSize,
    mc2Context, mc2ContextSize, ACL_MEMCPY_HOST_TO_DEVICE);

// 启动 Kernel
your_op_demo(BLOCK_NUM, stream,
    (uint8_t*)xDeviceAddr, (uint8_t*)yDeviceAddr,
    (uint8_t*)workspaceAddr, (uint8_t*)deviceContextAddr,
    (uint8_t*)deviceTilingAddr);

// 同步等待
aclrtSynchronizeStreamWithTimeout(stream, 10000);
```

### Step 7：多 Rank 运行

MC2 算子需要在多个 rank 上同时运行。有两种方式：

**方式 A：多进程（推荐用于测试）**
```bash
# 在不同终端或通过脚本启动多个进程
for rank in $(seq 0 $((RANK_SIZE - 1))); do
    ./test_your_op --rank_id ${rank} --rank_size ${RANK_SIZE} &
done
wait
```

**方式 B：多线程（代码内）**
```cpp
// 与 HCCL 高阶 API 通算融合的方式类似
std::vector<std::thread> threads;
for (int rank = 0; rank < rankSize; ++rank) {
    threads.emplace_back(LaunchOneThread, args[rank]);
}
for (auto &t : threads) t.join();
```

## 编译配置

MC2 MTE 算子**不能用 bisheng 编译**（HCCL/HCOM 头文件不被 bisheng 支持），必须用 CMake：

```cmake
# CMakeLists.txt 关键配置
set(SOC_VERSION "ascend950pr_957c" CACHE STRING "system on chip type")

# 使用 ascendc 编译系统
include("${ASCENDC_CMAKE_DIR}/ascendc.cmake")

# Kernel 编译（通过 ascendc_library）
ascendc_library(ascendc_kernels SHARED ${CMAKE_CURRENT_SOURCE_DIR}/your_op.cpp)
ascendc_include_directories(ascendc_kernels PRIVATE ${INCLUDE_DIRS})

# Host 测试编译（通过标准 C++ 编译）
add_executable(test_your_op ${CMAKE_CURRENT_SOURCE_DIR}/test/test_your_op.cpp)
target_compile_options(test_your_op PRIVATE -O2 -std=c++17 -D_GLIBCXX_USE_CXX11_ABI=0)
target_link_libraries(test_your_op PRIVATE
    ascendc_kernels
    tiling_api
    platform
    pthread
    hccl       # [关键] HCCL 通信库
    hcomm      # [关键] HCOM 通信库
)
```

### 与普通算子 CMakeLists.txt 的差异

| 差异 | 普通算子 | MC2 MTE 算子 |
|------|---------|-------------|
| 编译系统 | `find_package(ASC)` | `ascendc.cmake` |
| 源文件 | `.asc` | `.cpp` |
| 链接库 | `tiling_api, register, platform` | `tiling_api, platform, **hccl, hcomm**, pthread` |
| 构建函数 | `add_executable` | `ascendc_library` + `add_executable` |
| SOC 版本 | 通用 | `ascend950pr_957c` |

## 常见问题

### Q: mc2Context 为 nullptr？
检查 `HcclAllocComResourceByTiling` 返回值。常见原因：
- `RANK_TABLE_FILE` 未设置或路径错误
- `hcclBufferSize` 设置不合理
- 通信域未正确初始化

### Q: Kernel 超时？
- 检查所有 rank 是否都启动了（缺少任一 rank 会导致状态同步死锁）
- 检查 `aclrtSynchronizeStreamWithTimeout` 的超时值是否足够

### Q: 链接错误找不到 hccl/hcomm？
- 确认 `source ${ASCEND_HOME_PATH}/set_env.sh` 已执行
- 检查 `LD_LIBRARY_PATH` 包含 HCCL 库路径
