# Add 算子需求分析文档

## 1. 需求背景

### 1.1 业务需求

Add 算子是深度学习框架中最基础且使用频率最高的算子之一，主要用于完成两个输入张量的加法计算。在神经网络中，Add 算子广泛应用于：

- **残差连接 (Residual Connection)**：ResNet 等网络的核心结构，通过 Add 算子实现特征融合
- **特征融合**：在多分支网络中合并不同路径的特征
- **偏置添加**：在卷积或线性层后添加偏置
- **梯度累加**：分布式训练中的梯度聚合

### 1.2 技术需求

华为昇腾 (Ascend) AI 处理器需要提供高性能的 Add 算子实现，以支持上层深度学习框架（如 MindSpore、PyTorch 等）的算子调用需求。

### 1.3 产品支持要求

| 产品类别 | 是否支持 |
|---------|:-------:|
| Atlas A3 训练系列产品 | √ |
| Atlas A3 推理系列产品 | √ |
| Atlas A2 训练系列产品 | √ |
| Atlas A2 推理系列产品 | √ |

---

## 2. 算子规格

### 2.1 算子功能

完成两个输入张量的加法计算。

### 2.2 计算公式

```
y = x1 + x2
```

其中：
- `x1`: 第一个输入张量
- `x2`: 第二个输入张量
- `y`: 输出张量，等于 x1 与 x2 的逐元素相加结果

### 2.3 参数说明

| 参数名 | 输入/输出 | 描述 | 数据类型 | 数据格式 |
|-------|---------|------|---------|---------|
| x1 | 输入 | 待进行加法计算的入参，公式中的 x1 | FLOAT、INT32 | ND |
| x2 | 输入 | 待进行加法计算的入参，公式中的 x2 | FLOAT、INT32 | ND |
| y | 输出 | 加法计算的出参，公式中的 y | FLOAT、INT32 | ND |

### 2.4 约束说明

无特殊约束。算子支持广播 (Broadcast) 操作，当两个输入形状不一致时，会按照广播规则进行扩展后计算。

### 2.5 目录结构

```
add_example/
├── op_host/                    # Host 侧代码
│   ├── add_example_def.cpp     # 算子定义
│   ├── add_example_infershape.cpp  # 形状推导
│   ├── arch22/                 # arch22 架构 Tiling
│   └── arch35/                 # arch35 架构 Tiling
├── op_kernel/                  # Kernel 侧代码
│   ├── arch22/                 # arch22 架构实现
│   └── arch35/                 # arch35 架构实现
├── op_api/                     # ACLNN 接口
│   ├── aclnn_add_example.cpp   # L2 API 实现
│   ├── aclnn_add_example.h     # L2 API 头文件
│   ├── add_example.cpp         # L0 API 实现
│   └── add_example.h           # L0 API 头文件
├── tests/                      # 测试代码
│   ├── ut/                     # 单元测试
│   │   ├── op_host/            # Host 侧 UT
│   │   └── op_api/             # API 侧 UT
│   └── st/                     # 系统测试
├── CMakeLists.txt              # 构建配置
└── build.sh                    # 构建脚本
```

---

## 3. API 接口定义

### 3.1 L0 API (底层接口)

L0 API 提供最底层的算子调用接口，适用于对性能有极致要求的场景。

#### 头文件

```cpp
#include "add_example.h"
```

#### 函数原型

```cpp
// 同步接口
void add_example(void* stream, const void* x1, const void* x2, void* y);

// 异步接口
void add_example_async(void* stream, const void* x1, const void* x2, void* y);
```

#### 参数说明

| 参数 | 类型 | 说明 |
|------|------|------|
| stream | void* | 算子执行的 Stream 对象 |
| x1 | const void* | 第一个输入 tensor 的数据指针 |
| x2 | const void* | 第二个输入 tensor 的数据指针 |
| y | void* | 输出 tensor 的数据指针 |

### 3.2 L2 API (高层接口)

L2 API 提供更易用的封装，支持动态获取算子信息。

#### 头文件

```cpp
#include "aclnn_add_example.h"
```

#### 函数原型

```cpp
// 获取算子执行 Workspace 大小
aclnnStatus aclnnAddExampleGetWorkspaceSize(
    const void* x1,
    const void* x2,
    void* y,
    uint64_t* workspaceSize
);

// 执行算子
aclnnStatus aclnnAddExample(
    void* workspace,
    uint64_t workspaceSize,
    void* stream,
    const void* x1,
    const void* x2,
    void* y
);
```

#### 参数说明

| 参数 | 类型 | 说明 |
|------|------|------|
| workspace | void* | 运行时工作内存指针 |
| workspaceSize | uint64_t | 工作内存大小 |
| stream | void* | 算子执行的 Stream 对象 |
| x1 | const void* | 第一个输入 tensor |
| x2 | const void* | 第二个输入 tensor |
| y | void* | 输出 tensor |

### 3.3 调用示例

```cpp
// L2 API 调用示例
void TestAclnnAdd() {
    // 1. 创建输入输出 Tensor
    // ...

    // 2. 获取工作内存大小
    uint64_t workspaceSize;
    aclnnAddExampleGetWorkspaceSize(x1, x2, y, &workspaceSize);

    // 3. 分配工作内存
    void* workspace = nullptr;
    aclnrtMalloc(&workspace, workspaceSize);

    // 4. 执行算子
    aclnnAddExample(workspace, workspaceSize, stream, x1, x2, y);
}
```

---

## 4. 验证方法

### 4.1 单元测试 (UT)

```bash
# 编译并运行 UT 测试
bash build.sh -u --soc=ascend910b
```

### 4.2 系统测试 (ST)

```bash
# 运行 ST 测试（Real 模式，需 NPU）
bash build.sh -s --soc=ascend910b

# Mock 模式测试
cd tests/st && bash run_mock.sh
```

---

## 5. 性能基准

| 硬件平台 | 数据类型 | 性能参考 |
|---------|---------|---------|
| Atlas 910B | FP32 | 待测试 |
| Atlas 910B | INT32 | 待测试 |

---

## 6. 版本历史

| 版本 | 日期 | 修改内容 |
|------|------|---------|
| 1.0.0 | 2026-05-11 | 初始版本 |
