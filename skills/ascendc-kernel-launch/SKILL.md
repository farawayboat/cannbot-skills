---
name: ascendc-kernel-launch
description: |
  创建 Ascend C Kernel 直调工程。当用户需要：
  - 创建新的 Kernel 直调项目
  - 开发 Ascend C 算子的 host 调用代码
  - 设置算子的测试和验证流程
  - 理解 Kernel 直调工程的目录结构
  
  即使用户没有明确说"Kernel 直调"或"Ascend C"，只要提到创建算子工程、编写 host 调用代码、设置测试流程等，也应该使用此 skill。
---

# Ascend C Kernel 直调工程 Skill

## 概述

本 Skill 帮助你快速创建 Ascend C Kernel 直调工程项目。Kernel 直调是一种简化的算子开发方式，通过内核调用符 `<<<>>>` 直接在 host 代码中调用核函数，无需编写单独的 host 端框架代码。

## 适用场景

- **学习 Ascend C 编程**：通过完整的端到端示例理解算子开发流程
- **快速原型验证**：快速实现和测试算子逻辑
- **性能调优**：专注于 Kernel 实现细节，无需关注框架集成
- **单元测试**：为算子创建独立的测试工程

## 工程结构

一个标准的 Kernel 直调工程包含以下文件：

```
<project_name>/
├── <operator_name>.asc      # Ascend C 算子实现 + Host 调用代码
├── data_utils.h             # 数据读写工具函数
├── CMakeLists.txt           # CMake 构建配置
├── README.md                # 项目说明文档
└── scripts/
    ├── gen_data.py          # 测试数据生成脚本
    └── verify_result.py     # 结果验证脚本
```

## 创建流程

### 第一步：确认需求

在创建工程前，需要确认以下信息：

1. **算子基本信息**
   - 算子名称（如 add、mul、sub 等）
   - 算子功能描述
   - 核函数名称（通常为 `<operator_name>_custom`）

2. **输入输出规格**
   - 输入 Tensor：名称、形状、数据类型
   - 输出 Tensor：名称、形状、数据类型
   - 是否需要 Tiling 数据

3. **硬件规格**
   - 目标 NPU 架构（dav-2201、dav-3510 等）
   - 使用的 AI Core 数量
   - 是否使用 Double Buffer 等优化技术

4. **测试规格**
   - 测试数据的 Shape
   - 数据类型
   - 精度验证标准（rtol、atol 等）

### 第二步：创建工程目录

```bash
# 创建工程目录
mkdir -p <project_name>/scripts
mkdir -p <project_name>/input
mkdir -p <project_name>/output
```

### 第三步：编写核心文件

#### 1. 算子实现文件 (<operator_name>.asc)

这是核心文件，包含：
- Kernel 类定义
- 核函数实现
- Host 端调用代码
- main 函数

**关键代码结构**：

```cpp
// 1. 头文件引用
#include "kernel_operator.h"
#include "data_utils.h"

// 2. Tiling 数据结构（如需要）
struct <Operator>TilingData {
    uint32_t singleCoreLength;
    // 其他 tiling 参数
};

// 3. Kernel 类定义
class Kernel<Operator> {
public:
    __aicore__ inline Kernel<Operator>() = default;
    __aicore__ inline void Init(GM_ADDR x, GM_ADDR y, GM_ADDR z, uint32_t singleCoreLength);
    __aicore__ inline void Process();
    
private:
    AscendC::GlobalTensor<float> xGm;
    AscendC::GlobalTensor<float> yGm;
    AscendC::GlobalTensor<float> zGm;
    uint32_t loopCount;
};

// 4. 核函数定义
__global__ __vector__ void <operator_name>_custom(GM_ADDR x, GM_ADDR y, GM_ADDR z, GM_ADDR tiling)
{
    AscendC::InitSocState();
    Kernel<Operator> op;
    op.Init(x, y, z, ((__gm__ <Operator>TilingData *)tiling)->singleCoreLength);
    op.Process();
}

// 5. Host 端调用函数
void KernelCall(uint32_t numBlocks, void *stream, 
                std::vector<ArgInfo> &inputsInfo,
                std::vector<ArgInfo> &outputsInfo, 
                uint8_t *tiling);

// 6. main 函数
int32_t main(int32_t argc, char *argv[]);
```

详细模板见 `templates/operator.asc.template`。

#### 2. 数据工具文件 (data_utils.h)

提供文件读写功能，通常可以直接复用。模板见 `templates/data_utils.h`。

#### 3. CMakeLists.txt

配置编译选项，关键参数：
- `--npu-arch`：目标 NPU 架构
- `project`：项目名称
- `add_executable`：可执行文件名称

模板见 `templates/CMakeLists.txt.template`。

#### 4. 测试脚本

- `gen_data.py`：生成测试输入和期望输出
- `verify_result.py`：验证输出正确性

模板见 `templates/scripts/` 目录。

### 第四步：编译和运行

```bash
# 1. 配置环境变量
source /usr/local/Ascend/cann/set_env.sh

# 2. 编译工程
mkdir -p build && cd build
cmake ..
make -j

# 3. 生成测试数据
cd ..
python3 scripts/gen_data.py

# 4. 运行算子
cd build
./<operator_name>

# 5. 验证结果
python3 ../scripts/verify_result.py output/output.bin output/golden.bin
```

## 最佳实践

### 1. 内存分配策略

**使用 LocalMemAllocator**（推荐用于 Bank 冲突不敏感场景）：
```cpp
AscendC::LocalMemAllocator<AscendC::Hardware::UB> ubAllocator;
auto xLocal = ubAllocator.Alloc<float, TILE_LENGTH>();
```

**手动分配**（用于精细控制 Bank 冲突）：
```cpp
AscendC::TPipe pipe;
AscendC::TQue<AscendC::TPosition::VECIN, BUFFER_NUM> queue;
pipe.InitBuffer(queue, BUFFER_NUM, BUFFER_SIZE);
auto xLocal = queue.AllocTensor<float>();
```

### 2. Double Buffer 优化

使用 Double Buffer 提高 Memory Transfer 效率：

```cpp
// 使用两个 Event ID 交替进行 MTE2 和 MTE3
AscendC::SetFlag<AscendC::HardEvent::MTE3_MTE2>(EVENT_ID0);
AscendC::SetFlag<AscendC::HardEvent::MTE3_MTE2>(EVENT_ID1);

for (uint32_t i = 0; i < loopCount; i++) {
    int32_t eventID = (i % 2 == 0 ? EVENT_ID0 : EVENT_ID1);
    AscendC::WaitFlag<AscendC::HardEvent::MTE3_MTE2>(eventID);
    // ... 数据搬运和计算
    AscendC::SetFlag<AscendC::HardEvent::MTE3_MTE2>(eventID);
}
```

### 3. 事件同步模式

推荐使用 **MTE2 等待 MTE3** 的同步方式（减少分支判断）：

```cpp
// 不推荐：反向同步（MTE3 等待 MTE2）
AscendC::SetFlag<AscendC::HardEvent::MTE2_MTE3>(EVENT_ID0);
// ... MTE2 操作
AscendC::WaitFlag<AscendC::HardEvent::MTE2_MTE3>(EVENT_ID0);
// ... MTE3 操作

// 推荐：正向同步（MTE2 等待 MTE3）
AscendC::SetFlag<AscendC::HardEvent::MTE3_MTE2>(EVENT_ID0);
// ... 上一轮 MTE3 操作
AscendC::WaitFlag<AscendC::HardEvent::MTE3_MTE2>(EVENT_ID0);
// ... 当前轮 MTE2 操作
```

### 4. Host 端内存管理

遵循标准的 ACL 内存管理流程：

```cpp
// 1. 分配 Host 内存
aclrtMallocHost((void **)&hostPtr, size);

// 2. 分配 Device 内存
aclrtMalloc((void **)&devicePtr, size, ACL_MEM_MALLOC_HUGE_FIRST);

// 3. 数据拷贝 H2D
aclrtMemcpy(devicePtr, size, hostPtr, size, ACL_MEMCPY_HOST_TO_DEVICE);

// 4. 执行 Kernel
kernel<<<numBlocks, nullptr, stream>>>(args...);

// 5. 同步 Stream
aclrtSynchronizeStream(stream);

// 6. 数据拷贝 D2H
aclrtMemcpy(hostPtr, size, devicePtr, size, ACL_MEMCPY_DEVICE_TO_HOST);

// 7. 释放内存
aclrtFree(devicePtr);
aclrtFreeHost(hostPtr);
```

### 5. Tiling 设计原则

- **数据对齐**：确保每个 Core 处理的数据量是 TILE_LENGTH 的整数倍
- **负载均衡**：尽量让每个 Core 处理相同数量的数据
- **避免边界问题**：处理好最后一个 tile 的边界情况

```cpp
struct TilingData {
    uint32_t singleCoreLength;  // 每个 Core 处理的数据长度
    uint32_t totalLength;       // 总数据长度
    uint32_t tileLength;        // 单次搬运的数据长度
    uint32_t loopCount;         // 每个 Core 的循环次数
};
```

## 常见问题

### Q1: 如何选择 NPU 架构参数？

根据目标硬件选择：
- **Atlas A2 系列**：`dav-2201`
- **Atlas A3 系列**：`dav-3510`

在 CMakeLists.txt 中配置：
```cmake
target_compile_options(<operator_name> PRIVATE
    $<$<COMPILE_LANGUAGE:ASC>:--npu-arch=dav-2201>
)
```

### Q2: 如何确定使用的 Core 数量？

- 通常使用 8 个 Core（`numBlocks = 8`）
- 确保总数据量可以被 Core 数量整除
- 每个 Core 处理的数据量 = 总数据量 / numBlocks

### Q3: 如何调试算子？

1. **使用打印日志**（仅 host 端）：
```cpp
std::cout << "Debug info: " << value << std::endl;
```

2. **检查中间结果**：
   - 在 gen_data.py 中保存中间结果
   - 分步骤验证计算正确性

3. **使用 aclrtSynchronizeStream** 确保操作完成后再检查结果

### Q4: 如何处理不同数据类型？

修改模板参数和数据类型：

```cpp
// half 类型
AscendC::GlobalTensor<half> xGm;
AscendC::LocalTensor<half> xLocal;

// int32 类型
AscendC::GlobalTensor<int32_t> xGm;
AscendC::LocalTensor<int32_t> xLocal;
```

在 Python 脚本中对应修改：
```python
# half 类型
input_x = np.random.uniform(1, 100, shape).astype(np.float16)

# int32 类型
input_x = np.random.randint(1, 100, shape).astype(np.int32)
```

## 参考资源

- [Ascend C 编程指南](references/ascendc_programming_guide.md)
- [Kernel 直调详细说明](references/kernel_launch_details.md)
- [常见算子模板](templates/)
- [官方示例代码](https://gitee.com/ascend/samples)

## 辅助脚本

本 Skill 提供以下辅助脚本（见 `scripts/` 目录）：

- `init_project.py`：初始化 Kernel 直调工程
- `validate_project.py`：验证工程结构和配置
- `run_test.py`：自动化测试流程

使用方法：
```bash
python3 scripts/init_project.py --name <project_name> --operator <operator_name>
```
