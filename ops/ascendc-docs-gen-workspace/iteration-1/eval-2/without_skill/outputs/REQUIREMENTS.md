# Add 算子详细设计文档

## 1. 概述

本文档详细描述 Add 算子的设计方案，作为昇腾 (Ascend) AI 处理器算子开发的参考指南。Add 算子是最基础且使用频率最高的算子之一，主要实现两个输入张量的逐元素加法运算。

## 2. 设计目标

### 2.1 功能目标

- 实现两个输入张量的逐元素加法计算
- 支持广播 (Broadcast) 机制，处理不同形状的输入
- 支持多种数据类型：FP32、FP16、INT32、INT8

### 2.2 性能目标

- 充分利用昇腾处理器的矢量计算单元
- 优化内存访问模式，最小化带宽瓶颈
- 支持大张量场景下的高效处理

### 2.3 兼容性目标

- 兼容主流深度学习框架 (MindSpore、PyTorch、TensorFlow)
- 支持 Atlas A2/A3 系列全产品线

## 3. 系统架构

### 3.1 算子层次架构

```
┌─────────────────────────────────────────┐
│           上层框架 (MindSpore等)         │
└─────────────────┬───────────────────────┘
                  │
┌─────────────────▼───────────────────────┐
│              L2 API 层                   │
│         (aclnnAddGetWorkspaceSize)       │
│            (aclnnAdd)                    │
└─────────────────┬───────────────────────┘
                  │
┌─────────────────▼───────────────────────┐
│              L0 API 层                   │
│            (Add Tiling)                  │
│            (Add Kernel)                  │
└─────────────────┬───────────────────────┘
                  │
┌─────────────────▼───────────────────────┐
│          硬件抽象层 (HAL)                 │
└─────────────────────────────────────────┘
```

### 3.2 模块设计

| 模块 | 职责 | 主要接口 |
|------|------|---------|
| op_host | 形状推导、Tiling 计算 | InferShape, GetTiling |
| op_kernel | Kernel 实现 | AddKernel |
| op_api | L0/L2 API 封装 | aclnnAdd, add |

## 4. 功能设计

### 4.1 算子数学定义

Add 算子执行逐元素加法：

```
y[i] = x1[i] + x2[i]
```

对于广播场景：

```
y[i,j] = x1[i,j] + x2[i,j]  (当形状相同时)
y[i,j] = x1[i,j] + x2[j]    (当 x2 为广播维度时)
```

### 4.2 广播规则

昇腾算子采用 NumPy 风格的广播规则：

1. 从尾部维度开始比较
2. 若维度大小相同或其中一个为 1，则兼容
3. 扩展维度为 1 的数组以匹配对方
4. 无法广播时报错

### 4.3 数据类型支持

| 数据类型 | 输入支持 | 输出支持 | 精度 |
|---------|:-------:|:-------:|------|
| FP32 | √ | √ | 单精度 |
| FP16 | √ | √ | 半精度 |
| INT32 | √ | √ | 32位整数 |
| INT8 | √ | √ | 8位整数 |

### 4.4 数据格式

仅支持 ND (N-Dimensional) 格式，这是昇腾算子最常用的数据排布方式。

## 5. 核心算法设计

### 5.1 Tiling 算法

Tiling (分块) 是昇腾算子开发的核心技术，用于将大张量分割为可并行处理的小块。

#### 5.1.1 Tiling 策略

```
┌────────────────────────────────────┐
│            输入张量                 │
│         totalSize = N              │
└──────────────┬─────────────────────┘
               │
               ▼
┌────────────────────────────────────┐
│         计算 Block 大小             │
│    blockSize = min(256, N)         │
└──────────────┬─────────────────────┘
               │
               ▼
┌────────────────────────────────────┐
│       计算 Block 数量               │
│    blockNum = ceil(N / blockSize)  │
└──────────────┬─────────────────────┘
               │
               ▼
┌────────────────────────────────────┐
│        分配 Block 到 Core          │
│   每个 Core 处理多个 Block          │
└────────────────────────────────────┘
```

#### 5.1.2 Tiling 参数

| 参数 | 说明 | 计算方式 |
|------|------|---------|
| blockSize | 单个 Block 处理的数据量 | min(256, totalSize) |
| blockNum | Block 总数 | ceil(totalSize / blockSize) |
| coreNum | 使用的 AI Core 数量 | 根据 totalSize 动态选择 |
| coreSize | 每个 Core 处理的数据量 | ceil(totalSize / coreNum) |

### 5.2 Kernel 实现

#### 5.2.1 向量化设计

利用昇腾处理器的矢量指令，一次处理多个数据元素：

```cpp
// FP32 矢量处理示例 (一次处理 16 个 float)
void AddKernel_fp32(void* x1, void* x2, void* y, int32_t count) {
    float* input1 = (float*)x1;
    float* input2 = (float*)x2;
    float* output = (float*)y;
    
    int32_t vectorCount = count / 16;
    int32_t remainder = count % 16;
    
    // 矢量处理主循环
    for (int32_t i = 0; i < vectorCount; i++) {
        // 使用矢量加载指令
        vecInput1 = vload(input1 + i * 16);
        vecInput2 = vload(input2 + i * 16);
        
        // 矢量加法
        vecOutput = vadd(vecInput1, vecInput2);
        
        // 矢量存储
        vstore(output + i * 16, vecOutput);
    }
    
    // 处理尾部剩余数据
    for (int32_t i = 0; i < remainder; i++) {
        output[vectorCount * 16 + i] = 
            input1[vectorCount * 16 + i] + 
            input2[vectorCount * 16 + i];
    }
}
```

#### 5.2.2 多核并行策略

```
┌────────────────────────────────────────────────┐
│                  AI Core 0                     │
│   处理数据范围: [0, coreSize)                   │
├────────────────────────────────────────────────┤
│                  AI Core 1                     │
│   处理数据范围: [coreSize, 2*coreSize)          │
├────────────────────────────────────────────────┤
│                  AI Core 2                     │
│   处理数据范围: [2*coreSize, 3*coreSize)        │
├────────────────────────────────────────────────┤
│                   ...                          │
├────────────────────────────────────────────────┤
│                  AI Core N                     │
│   处理数据范围: [N*coreSize, totalSize)         │
└────────────────────────────────────────────────┘
```

### 5.3 边界处理

| 场景 | 处理策略 |
|------|---------|
| 输入形状完全相同 | 直接逐元素加法 |
| 存在维度为 1 | 广播该维度 |
| 完全不兼容 | 返回错误码 |
| 数据量为 0 | 直接返回成功 |

## 6. 接口设计

### 6.1 L0 API 接口

L0 API 提供底层算子调用接口，直接与内核交互。

#### 6.1.1 函数原型

```cpp
// 同步接口
void add(void* stream, const void* x1, const void* x2, void* y, int64_t count);

// 异步接口  
void add_async(void* stream, const void* x1, const void* x2, void* y, int64_t count);
```

#### 6.1.2 参数说明

| 参数 | 类型 | 说明 |
|------|------|------|
| stream | void* | 异步执行流 |
| x1 | const void* | 输入张量1数据指针 |
| x2 | const void* | 输入张量2数据指针 |
| y | void* | 输出张量数据指针 |
| count | int64_t | 元素总数 |

### 6.2 L2 API 接口

L2 API 提供更高级的封装，自动处理内存和调度。

#### 6.2.1 函数原型

```cpp
// 获取工作内存大小
aclnnStatus aclnnAddGetWorkspaceSize(
    const aclnnTensorDescriptor x1,
    const aclnnTensorDescriptor x2,
    aclnnTensorDescriptor y,
    uint64_t* workspaceSize
);

// 算子执行
aclnnStatus aclnnAdd(
    void* workspace,
    uint64_t workspaceSize,
    void* stream,
    const aclnnTensorDescriptor x1,
    const aclnnTensorDescriptor x2,
    aclnnTensorDescriptor y
);
```

#### 6.2.2 Tensor 描述符

```cpp
typedef struct {
    void* data;           // 数据指针
    int64_t* shape;       // 形状数组
    int64_t shapeNum;     // 维度数量
    aclnnDataType dtype;  // 数据类型
    aclnnFormat format;   // 数据格式
} aclnnTensorDescriptor;
```

### 6.3 Host 侧接口

Host 侧负责形状推导和 Tiling 计算。

#### 6.3.1 形状推导

```cpp
aclnnStatus aclnnAddInferShape(
    const aclnnTensorDescriptor x1,
    const aclnnTensorDescriptor x2,
    aclnnTensorDescriptor y
);
```

#### 6.3.2 Tiling 计算

```cpp
aclnnStatus aclnnAddGetTiling(
    const aclnnTensorDescriptor x1,
    const aclnnTensorDescriptor x2,
    aclnnTensorDescriptor y,
    AddTilingData* tiling
);
```

## 7. 内存设计

### 7.1 内存布局

```
┌─────────────────────────────────────────────────┐
│                  输入缓冲区                      │
│  ┌─────────────────┐  ┌─────────────────┐       │
│  │      x1         │  │      x2         │       │
│  └─────────────────┘  └─────────────────┘       │
│  [data1]              [data2]                   │
└─────────────────────────────────────────────────┘
                         │
                         ▼
┌─────────────────────────────────────────────────┐
│               工作内存 (Workspace)               │
│  - 用于临时计算                                  │
│  - 大小由 GetWorkspaceSize 返回                  │
└─────────────────────────────────────────────────┘
                         │
                         ▼
┌─────────────────────────────────────────────────┐
│                  输出缓冲区                      │
│  ┌─────────────────┐                           │
│  │       y         │                           │
│  └─────────────────┘                           │
│  [result]                                       │
└─────────────────────────────────────────────────┘
```

### 7.2 内存分配策略

| 内存类型 | 分配方式 | 释放时机 |
|---------|---------|---------|
| 输入内存 | 用户传入 | 用户管理 |
| 输出内存 | 用户传入 | 用户管理 |
| 工作内存 | GetWorkspaceSize 后分配 | 算子执行完成后释放 |

### 7.3 内存对齐

- 数据指针按 64 字节对齐
- 工作内存按 128 字节对齐
- 确保矢量指令的 SIMD 访问效率

## 8. 错误处理

### 8.1 错误码定义

| 错误码 | 含义 | 处理方式 |
|-------|------|---------|
| ACLNN_STATUS_SUCCESS | 成功 | 正常返回 |
| ACLNN_STATUS_INVALID_PARAM | 参数无效 | 检查输入参数 |
| ACLNN_STATUS_NULL_PTR | 空指针 | 检查指针有效性 |
| ACLNN_STATUS_BAD_ALLOC | 内存分配失败 | 重试或返回错误 |
| ACLNN_STATUS_NOT_SUPPORT | 不支持的操作 | 返回错误并说明原因 |

### 8.2 参数校验

```cpp
// 参数校验伪代码
if (x1 == nullptr || x2 == nullptr || y == nullptr) {
    return ACLNN_STATUS_NULL_PTR;
}

if (x1->shapeNum != x2->shapeNum && !CanBroadcast(x1, x2)) {
    return ACLNN_STATUS_INVALID_PARAM;
}

if (!IsSupportedDtype(x1->dtype)) {
    return ACLNN_STATUS_NOT_SUPPORT;
}
```

## 9. 测试设计

### 9.1 单元测试 (UT)

| 测试用例 | 验证内容 |
|---------|---------|
| test_add_fp32_same_shape | FP32 相同形状加法 |
| test_add_fp32_broadcast | FP32 广播加法 |
| test_add_fp16 | FP16 数据类型 |
| test_add_int32 | INT32 数据类型 |
| test_add_edge_cases | 边界条件 |

### 9.2 系统测试 (ST)

| 测试场景 | 说明 |
|---------|------|
| 真实 NPU 测试 | 在 Atlas 设备上执行完整流程 |
| Mock 测试 | 使用模拟数据进行功能验证 |
| 性能测试 | 评估不同数据规模下的性能 |

## 10. 性能优化策略

### 10.1 计算优化

- **向量化**: 使用 SIMD 指令一次处理多个数据
- **指令级并行**: 充分利用处理器的流水线能力
- **编译器优化**: 开启 -O3 编译优化

### 10.2 内存优化

- **数据预取**: 提前加载下一批次数据
- **内存对齐**: 保证矢量访问效率
- **缓存友好**: 优化数据访问模式

### 10.3 并行优化

- **多核调度**: 根据数据量动态分配 AI Core
- **负载均衡**: 均匀分配计算任务
- **减少同步**: 最小化核间同步开销

## 11. 目录结构

```
add/
├── op_host/                              # Host 侧代码
│   ├── add_def.cpp                      # 算子定义
│   ├── add_infershape.cpp               # 形状推导
│   ├── add_tile.cpp                     # Tiling 计算
│   ├── arch22/                          # arch22 架构
│   │   ├── tiling.h
│   │   └── tiling.cpp
│   └── arch35/                          # arch35 架构
│       ├── tiling.h
│       └── tiling.cpp
├── op_kernel/                           # Kernel 侧代码
│   ├── add_kernel.cpp                   # Kernel 实现
│   ├── add_kernel.h                     # Kernel 头文件
│   ├── arch22/                          # arch22 架构优化
│   │   └── add_kernel_impl.cpp
│   └── arch35/                          # arch35 架构优化
│       └── add_kernel_impl.cpp
├── op_api/                              # API 封装
│   ├── aclnn_add.cpp                    # L2 API 实现
│   ├── aclnn_add.h                      # L2 API 头文件
│   ├── add.cpp                          # L0 API 实现
│   └── add.h                            # L0 API 头文件
├── tests/                               # 测试代码
│   ├── ut/                              # 单元测试
│   │   ├── test_add.cpp
│   │   └── CMakeLists.txt
│   └── st/                              # 系统测试
│       ├── test_add_st.cpp
│       └── run_mock.sh
├── CMakeLists.txt                       # 构建配置
└── build.sh                             # 构建脚本
```

## 12. 版本历史

| 版本 | 日期 | 修改内容 |
|------|------|---------|
| 1.0.0 | 2026-05-11 | 初始版本，定义基本框架 |
| 1.1.0 | - | (预留) 优化 Tiling 算法 |
| 1.2.0 | - | (预留) 支持更多数据类型 |

---

**文档信息**

- 作者: Claude Code
- 创建日期: 2026-05-11
- 文档版本: 1.0.0
