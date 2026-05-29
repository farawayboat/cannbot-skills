# aclnnAddCustom — ACLNN 接口文档

## 接口声明

### GetWorkspaceSize 接口

```cpp
aclnnStatus aclnnAddCustomGetWorkspaceSize(
    const aclTensor* input1,
    const aclTensor* input2,
    aclTensor* output,
    uint64_t* workspaceSize,
    aclOpExecutor** executor);
```

### 执行接口

```cpp
aclnnStatus aclnnAddCustom(
    void* workspace,
    uint64_t workspaceSize,
    aclOpExecutor* executor,
    aclrtStream stream);
```

## 参数说明

| 参数 | 类型 | 输入/输出 | 说明 |
|------|------|-----------|------|
| input1 | const aclTensor\* | 输入 | 第一个输入张量 |
| input2 | const aclTensor\* | 输入 | 第二个输入张量 |
| output | aclTensor\* | 输出 | 输出张量 |
| workspaceSize | uint64_t\* | 输出 | 所需 workspace 大小（字节） |
| executor | aclOpExecutor\*\* | 输出 | 算子执行器 |
| workspace | void\* | 输入 | workspace 内存指针 |
| stream | aclrtStream | 输入 | ACL 计算流 |

## 两段式调用流程

```
第一段：aclnnAddCustomGetWorkspaceSize()
    ├── 输入：input1, input2, output
    ├── 内部：参数校验 → Tiling 计算 → 资源估算
    └── 输出：workspaceSize, executor

第二段：aclnnAddCustom()
    ├── 输入：workspace, workspaceSize, executor, stream
    ├── 内部：Kernel 加载 → Kernel 执行
    └── 输出：计算结果写入 output
```

## 数据类型约束

| 规则 | 描述 |
|------|------|
| 输入 dtype | input1 和 input2 的 dtype 必须相同 |
| 输出 dtype | 与 input1 的 dtype 相同 |
| 支持组合 | float16+float16→float16, bfloat16+bfloat16→bfloat16, float32+float32→float32 |

## Shape 约束

| 规则 | 描述 |
|------|------|
| 维度范围 | 0-8 维 |
| 广播规则 | numpy 广播语义 |
| 不合规 shape | 返回 `aclnnStatus` 错误码 |

## 错误码

| 错误码 | 说明 |
|--------|------|
| ACLNN_SUCCESS (0) | 执行成功 |
| ACLNN_ERROR_NULL_PTR | 输入参数为空指针 |
| ACLNN_ERROR_SHAPE_MISMATCH | shape 不合法（广播规则不兼容） |
| ACLNN_ERROR_TYPE_MISMATCH | 输入 dtype 不匹配 |

## 调用示例

### 示例 1：基础用法（float16, shape [8]）

```cpp
#include <iostream>
#include <vector>
#include "acl/acl.h"
#include "aclnn/aclnn_base.h"
#include "aclnn_add_custom.h"

#define CHECK_RET(cond, msg) do { \
    if (!(cond)) { \
        std::cerr << "[ERROR] " << msg << std::endl; \
        return -1; \
    } \
} while (0)

int main()
{
    // 1. 初始化 ACL
    int32_t deviceId = 0;
    aclrtStream stream = nullptr;
    aclrtContext context = nullptr;

    aclError ret = aclInit(nullptr);
    CHECK_RET(ret == ACL_SUCCESS, "aclInit failed");

    ret = aclrtSetDevice(deviceId);
    CHECK_RET(ret == ACL_SUCCESS, "aclrtSetDevice failed");

    ret = aclrtCreateContext(&context, deviceId);
    CHECK_RET(ret == ACL_SUCCESS, "aclrtCreateContext failed");

    ret = aclrtCreateStream(&stream);
    CHECK_RET(ret == ACL_SUCCESS, "aclrtCreateStream failed");

    // 2. 准备数据
    std::vector<int64_t> shape = {8};
    std::vector<uint16_t> input1Data = {0x3C00, 0x4000, 0x4200, 0x4400,
                                        0x4500, 0x4600, 0x4700, 0x4800}; // fp16: 1-8
    std::vector<uint16_t> input2Data = {0x4800, 0x4700, 0x4600, 0x4500,
                                        0x4400, 0x4200, 0x4000, 0x3C00}; // fp16: 8-1
    std::vector<uint16_t> outputData(8, 0);

    // 3. 创建 tensor
    auto input1 = aclCreateTensor(shape.data(), shape.size(), ACL_FLOAT16,
                                  nullptr, 0, ACL_FORMAT_ND,
                                  shape.data(), shape.size(), nullptr);
    auto input2 = aclCreateTensor(shape.data(), shape.size(), ACL_FLOAT16,
                                  nullptr, 0, ACL_FORMAT_ND,
                                  shape.data(), shape.size(), nullptr);
    auto output = aclCreateTensor(shape.data(), shape.size(), ACL_FLOAT16,
                                  nullptr, 0, ACL_FORMAT_ND,
                                  shape.data(), shape.size(), nullptr);

    // 4. 分配 device 内存
    int64_t dataBytes = 8 * 2; // 8 elements * 2 bytes (fp16)
    auto input1Device = aclrtMalloc(dataBytes, ACL_MEM_MALLOC_HUGE_FIRST);
    auto input2Device = aclrtMalloc(dataBytes, ACL_MEM_MALLOC_HUGE_FIRST);
    auto outputDevice = aclrtMalloc(dataBytes, ACL_MEM_MALLOC_HUGE_FIRST);

    aclrtMemcpy(input1Device, dataBytes, input1Data.data(), dataBytes, ACL_MEMCPY_HOST_TO_DEVICE);
    aclrtMemcpy(input2Device, dataBytes, input2Data.data(), dataBytes, ACL_MEMCPY_HOST_TO_DEVICE);

    aclSetTensorData(input1, input1Device, dataBytes);
    aclSetTensorData(input2, input2Device, dataBytes);
    aclSetTensorData(output, outputDevice, dataBytes);

    // 5. 两段式调用
    uint64_t workspaceSize = 0;
    aclOpExecutor* executor = nullptr;

    ret = aclnnAddCustomGetWorkspaceSize(input1, input2, output,
                                        &workspaceSize, &executor);
    CHECK_RET(ret == ACLNN_SUCCESS, "aclnnAddCustomGetWorkspaceSize failed");

    void* workspaceAddr = nullptr;
    if (workspaceSize > 0) {
        ret = aclrtMalloc(&workspaceAddr, workspaceSize, ACL_MEM_MALLOC_HUGE_FIRST);
        CHECK_RET(ret == ACL_SUCCESS, "aclrtMalloc workspace failed");
    }

    ret = aclnnAddCustom(workspaceAddr, workspaceSize, executor, stream);
    CHECK_RET(ret == ACLNN_SUCCESS, "aclnnAddCustom failed");

    ret = aclrtSynchronizeStream(stream);
    CHECK_RET(ret == ACL_SUCCESS, "aclrtSynchronizeStream failed");

    // 6. 取回结果
    aclrtMemcpy(outputData.data(), dataBytes, outputDevice, dataBytes, ACL_MEMCPY_DEVICE_TO_HOST);

    // 7. 打印结果
    std::cout << "AddCustom example result:" << std::endl;
    for (int i = 0; i < 8; i++) {
        std::cout << "  output[" << i << "] = 0x" << std::hex << outputData[i] << std::dec << std::endl;
    }

    // 8. 清理
    aclrtFree(input1Device);
    aclrtFree(input2Device);
    aclrtFree(outputDevice);
    aclDestroyTensor(input1);
    aclDestroyTensor(input2);
    aclDestroyTensor(output);
    if (workspaceAddr) aclrtFree(workspaceAddr);
    aclrtDestroyStream(stream);
    aclrtDestroyContext(context);
    aclrtResetDevice(deviceId);
    aclFinalize();

    return 0;
}
```

### 示例 2：广播场景（标量 + tensor）

```cpp
// shape: input1=[], input2=[4]
std::vector<int64_t> shape1 = {};    // 标量
std::vector<int64_t> shape2 = {4};
// input1: float16 值 2.0
// input2: float16 值 [1.0, 2.0, 3.0, 4.0]
// output: float16 值 [3.0, 4.0, 5.0, 6.0]
```

### 示例 3：float32 输入

```cpp
// dtype 改为 ACL_FLOAT32
std::vector<int64_t> shape = {4};
std::vector<float> input1Data = {1.0f, 2.0f, 3.0f, 4.0f};
std::vector<float> input2Data = {4.0f, 3.0f, 2.0f, 1.0f};
// output: [5.0, 5.0, 5.0, 5.0]
```

## 完整示例代码

完整可编译运行示例见 [examples/test_aclnn_add_custom.cpp](../examples/test_aclnn_add_custom.cpp)。
