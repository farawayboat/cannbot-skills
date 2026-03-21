# Ascend C Kernel 直调详解

## 目录

- [什么是 Kernel 直调](#什么是-kernel-直调)
- [核心概念](#核心概念)
- [编程模型](#编程模型)
- [性能优化](#性能优化)
- [Host 端编程](#host-端编程)
- [调试技巧](#调试技巧)
- [常见问题](#常见问题)
- [参考资源](#参考资源)

## 什么是 Kernel 直调

Kernel 直调是一种简化的 Ascend C 算子开发方式，通过内核调用符 `<<<>>>` 直接在 host 代码中调用核函数，无需编写复杂的 host 端框架代码。

### 与传统方式的区别

| 特性 | Kernel 直调 | 传统框架集成 |
|------|------------|------------|
| 代码结构 | 单文件（.asc） | 分离的 host/kernel 代码 |
| 调用方式 | `<<<>>>` 内核调用符 | 通过算子原型调用 |
| 适用场景 | 学习、原型验证、单元测试 | 生产环境、算子库集成 |
| 开发复杂度 | 低 | 高 |
| 性能 | 适合调试 | 生产优化 |

## 核心概念

### 1. 核函数 (Kernel Function)

核函数是在 NPU 上执行的函数，使用 `__global__ __vector__` 修饰符：

```cpp
__global__ __vector__ void add_custom(GM_ADDR x, GM_ADDR y, GM_ADDR z, GM_ADDR tiling)
{
    // 初始化 SoC 状态
    AscendC::InitSocState();
    
    // 创建 Kernel 对象并执行
    KernelAdd op;
    op.Init(x, y, z, tiling);
    op.Process();
}
```

**关键点**：
- `__global__`: 表示这是一个核函数
- `__vector__`: 表示使用矢量计算单元
- `GM_ADDR`: Global Memory 地址类型
- 必须调用 `AscendC::InitSocState()` 初始化

### 2. 内核调用符

使用 `<<<>>>` 语法调用核函数：

```cpp
kernel_name<<<numBlocks, sharedMem, stream>>>(args...);
```

**参数说明**：
- `numBlocks`: 使用的 AI Core 数量（通常为 8）
- `sharedMem`: 共享内存大小（Kernel 直调中通常为 `nullptr`）
- `stream`: ACL Stream 对象
- `args...`: 核函数参数

### 3. 内存层次结构

Ascend NPU 有多级内存：

```
┌─────────────────────────────────────┐
│        Global Memory (GM)           │  大容量，高延迟
│        (HBM/DDR)                    │
├─────────────────────────────────────┤
│        Local Memory (UB)            │  小容量，低延迟
│        (Unified Buffer)             │  用于计算
├─────────────────────────────────────┤
│        Registers                    │  最快，最少
└─────────────────────────────────────┘
```

**数据流**：
1. Global Memory → Local Memory (CopyIn)
2. Local Memory 计算 (Compute)
3. Local Memory → Global Memory (CopyOut)

### 4. Tiling 数据

Tiling 数据用于向核函数传递运行时参数：

```cpp
struct TilingData {
    uint32_t singleCoreLength;  // 每个 Core 处理的数据量
    uint32_t totalLength;       // 总数据量
    uint32_t tileLength;        // 单次搬运的数据量
    // ... 其他参数
};
```

## 编程模型

### 1. Kernel 类结构

标准的 Kernel 类包含两个核心方法：

```cpp
class KernelAdd {
public:
    __aicore__ inline KernelAdd() = default;
    
    // 初始化：设置 Global Memory 指针和计算参数
    __aicore__ inline void Init(GM_ADDR x, GM_ADDR y, GM_ADDR z, uint32_t length);
    
    // 执行：完成 CopyIn → Compute → CopyOut 流程
    __aicore__ inline void Process();
    
private:
    // Global Tensor 用于访问 Global Memory
    AscendC::GlobalTensor<float> xGm;
    AscendC::GlobalTensor<float> yGm;
    AscendC::GlobalTensor<float> zGm;
    
    // 计算参数
    uint32_t loopCount;
};
```

### 2. Init 方法

Init 方法负责：
- 设置 Global Tensor 的地址和长度
- 计算循环次数等参数

```cpp
__aicore__ inline void Init(GM_ADDR x, GM_ADDR y, GM_ADDR z, uint32_t singleCoreLength)
{
    // 每个 Core 处理一段数据，根据 BlockIdx 偏移
    xGm.SetGlobalBuffer(
        (__gm__ float *)x + AscendC::GetBlockIdx() * singleCoreLength,
        singleCoreLength
    );
    yGm.SetGlobalBuffer(
        (__gm__ float *)y + AscendC::GetBlockIdx() * singleCoreLength,
        singleCoreLength
    );
    zGm.SetGlobalBuffer(
        (__gm__ float *)z + AscendC::GetBlockIdx() * singleCoreLength,
        singleCoreLength
    );
    
    // 计算循环次数
    loopCount = singleCoreLength / TILE_LENGTH;
}
```

### 3. Process 方法

Process 方法完成实际计算，通常包含三个阶段：

```cpp
__aicore__ inline void Process()
{
    // 阶段 0: 内存分配
    AscendC::LocalMemAllocator<AscendC::Hardware::UB> ubAllocator;
    auto xLocal = ubAllocator.Alloc<float, TILE_LENGTH>();
    auto yLocal = ubAllocator.Alloc<float, TILE_LENGTH>();
    auto zLocal = ubAllocator.Alloc<float, TILE_LENGTH>();
    
    for (uint32_t i = 0; i < loopCount; i++) {
        // 阶段 1: CopyIn (GM → UB)
        AscendC::DataCopy(xLocal, xGm[i * TILE_LENGTH], TILE_LENGTH);
        AscendC::DataCopy(yLocal, yGm[i * TILE_LENGTH], TILE_LENGTH);
        
        // 阶段 2: Compute
        AscendC::Add(zLocal, xLocal, yLocal, TILE_LENGTH);
        
        // 阶段 3: CopyOut (UB → GM)
        AscendC::DataCopy(zGm[i * TILE_LENGTH], zLocal, TILE_LENGTH);
    }
}
```

## 性能优化

### 1. Double Buffer

Double Buffer 通过重叠内存搬运和计算来提高性能：

```
时间轴:  |------|------|------|------|------|
Buffer A: [MTE2] [COMP] [MTE3] [MTE2] [COMP] ...
Buffer B:        [MTE2] [COMP] [MTE3] [MTE2] ...
                 ↑ A 输出时，B 开始输入
```

**实现方式**：
```cpp
// 使用两个 Event ID 交替执行
AscendC::SetFlag<AscendC::HardEvent::MTE3_MTE2>(EVENT_ID0);
AscendC::SetFlag<AscendC::HardEvent::MTE3_MTE2>(EVENT_ID1);

for (uint32_t i = 0; i < loopCount; i++) {
    int32_t eventID = (i % 2 == 0 ? EVENT_ID0 : EVENT_ID1);
    
    AscendC::WaitFlag<AscendC::HardEvent::MTE3_MTE2>(eventID);
    // CopyIn + Compute + CopyOut
    AscendC::SetFlag<AscendC::HardEvent::MTE3_MTE2>(eventID);
}
```

### 2. 事件同步

使用硬件事件确保操作顺序：

```cpp
// MTE3 → MTE2: 等待上一轮输出完成
AscendC::WaitFlag<AscendC::HardEvent::MTE3_MTE2>(eventID);

// MTE2 → V: 等待数据搬运完成
AscendC::SetFlag<AscendC::HardEvent::MTE2_V>(eventID);
AscendC::WaitFlag<AscendC::HardEvent::MTE2_V>(eventID);

// V → MTE3: 等待计算完成
AscendC::SetFlag<AscendC::HardEvent::V_MTE3>(eventID);
AscendC::WaitFlag<AscendC::HardEvent::V_MTE3>(eventID);

// MTE3 → MTE2: 为下一轮设置同步
AscendC::SetFlag<AscendC::HardEvent::MTE3_MTE2>(eventID);
```

### 3. 内存分配策略

**LocalMemAllocator**（推荐）：
- 简单易用，线性分配
- 适用于 Bank 冲突不敏感场景
- 代码更简洁

```cpp
AscendC::LocalMemAllocator<AscendC::Hardware::UB> ubAllocator;
auto xLocal = ubAllocator.Alloc<float, TILE_LENGTH>();
```

**手动分配**（高级）：
- 精确控制 Bank 冲突
- 使用 TQue 管理 Tensor
- 适用于性能敏感场景

```cpp
AscendC::TPipe pipe;
AscendC::TQue<AscendC::TPosition::VECIN, 2> queue;
pipe.InitBuffer(queue, 2, TILE_LENGTH * sizeof(float));
auto xLocal = queue.AllocTensor<float>();
```

## Host 端编程

### 1. ACL 初始化流程

```cpp
// 1. 初始化 ACL
aclInit(nullptr);

// 2. 设置设备
int32_t deviceId = 0;
aclrtSetDevice(deviceId);

// 3. 创建 Stream
aclrtStream stream = nullptr;
aclrtCreateStream(&stream);

// 4. 调用核函数
kernel<<<numBlocks, nullptr, stream>>>(args...);

// 5. 同步 Stream
aclrtSynchronizeStream(stream);

// 6. 清理资源
aclrtDestroyStream(stream);
aclrtResetDevice(deviceId);
aclrtFinalize();
```

### 2. 内存管理

```cpp
// 分配 Host 内存
void *hostPtr;
aclrtMallocHost(&hostPtr, size);

// 分配 Device 内存
void *devicePtr;
aclrtMalloc(&devicePtr, size, ACL_MEM_MALLOC_HUGE_FIRST);

// 数据拷贝
aclrtMemcpy(devicePtr, size, hostPtr, size, ACL_MEMCPY_HOST_TO_DEVICE);

// 释放内存
aclrtFree(devicePtr);
aclrtFreeHost(hostPtr);
```

### 3. KernelCall 封装

推荐将核函数调用封装为函数：

```cpp
void KernelCall(
    uint32_t numBlocks,
    void *stream,
    std::vector<ArgInfo> &inputsInfo,
    std::vector<ArgInfo> &outputsInfo,
    uint8_t *tiling
) {
    // 1. 分配 Tiling 内存
    // 2. 处理输入数据
    // 3. 分配输出内存
    // 4. 调用核函数
    // 5. 拷贝输出数据
    // 6. 释放内存
}
```

## 调试技巧

### 1. 分步验证

1. **验证数据生成**：检查 gen_data.py 生成的数据是否正确
2. **验证 CopyIn**：在 Kernel 中只做数据搬运，验证输入数据
3. **验证 Compute**：逐步添加计算逻辑
4. **验证 CopyOut**：检查输出数据格式和大小

### 2. 日志输出

在 host 端添加日志：

```cpp
std::cout << "Data length: " << dataLen << std::endl;
std::cout << "Core count: " << numBlocks << std::endl;
std::cout << "Tile count: " << loopCount << std::endl;
```

### 3. 精度验证

使用 verify_result.py 脚本：

```bash
python3 scripts/verify_result.py output/output.bin output/golden.bin
```

调整容差参数：
```python
RELATIVE_TOL = 1e-4  # 相对容差
ABSOLUTE_TOL = 1e-5  # 绝对容差
ERROR_TOL = 1e-4     # 错误率容差
```

## 常见问题

### Q: 如何处理不对齐的数据？

A: 在 Tiling 中添加参数处理边界情况：

```cpp
struct TilingData {
    uint32_t totalLength;      // 总长度
    uint32_t alignedLength;    // 对齐长度
    uint32_t lastTileLength;   // 最后一个 tile 的长度
};
```

### Q: 如何支持多输入多输出？

A: 修改函数签名和 KernelCall 逻辑：

```cpp
// 核函数
__global__ __vector__ void kernel_custom(
    GM_ADDR input0, GM_ADDR input1, GM_ADDR input2,
    GM_ADDR output0, GM_ADDR output1,
    GM_ADDR tiling
);

// KernelCall
std::vector<ArgInfo> inputsInfo = {
    {"./input/input0.bin", size0},
    {"./input/input1.bin", size1},
    {"./input/input2.bin", size2}
};
std::vector<ArgInfo> outputsInfo = {
    {"./output/output0.bin", size0},
    {"./output/output1.bin", size1}
};
```

### Q: 如何选择 TILE_LENGTH？

A: 考虑以下因素：
- Local Memory 大小限制
- 数据对齐要求
- Double Buffer 需要额外空间

常用值：
- float32: 4096 或 8192
- float16: 8192 或 16384

## 参考资源

- [Ascend C 编程指南](https://www.hiascend.com/document)
- [CANN 开发文档](https://www.hiascend.com/document)
- [Ascend C 示例代码](https://gitcode.com/cann/asc-devkit/tree/master/examples)
