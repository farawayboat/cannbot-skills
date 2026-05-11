# aclnnAdd 算子 API 接口文档

## 1. 概述

aclnnAdd 是华为昇腾 (Ascend) AI 处理器提供的 L2 级算子 API，用于实现两个输入张量的逐元素加法运算。该 API 是 ACLNN (Ascend Cloud Neural Network) 接口库的核心组成部分，为上层深度学习框架提供统一的算子调用接口。

### 1.1 主要特性

- **逐元素加法**: 支持两个张量的逐元素相加
- **广播机制**: 自动处理不同形状输入的广播操作
- **多数据类型**: 支持 FP32、FP16、INT32、INT8 等数据类型
- **异步执行**: 基于 Stream 的异步执行机制

### 1.2 适用场景

- 残差连接 (Residual Connection)
- 特征融合
- 偏置添加
- 梯度聚合

---

## 2. API 接口定义

### 2.1 头文件

```cpp
#include "aclnn.h"
```

### 2.2 函数原型

#### aclnnAddGetWorkspaceSize

获取算子执行所需的工作内存大小。

```cpp
aclnnStatus aclnnAddGetWorkspaceSize(
    const aclnnTensorDescriptor x1,
    const aclnnTensorDescriptor x2,
    aclnnTensorDescriptor y,
    uint64_t* workspaceSize
);
```

#### aclnnAdd

执行加法算子。

```cpp
aclnnStatus aclnnAdd(
    void* workspace,
    uint64_t workspaceSize,
    void* stream,
    const aclnnTensorDescriptor x1,
    const aclnnTensorDescriptor x2,
    aclnnTensorDescriptor y
);
```

---

## 3. 参数说明

### 3.1 aclnnAddGetWorkspaceSize 参数

| 参数名 | 类型 | 输入/输出 | 描述 |
|-------|------|---------|------|
| x1 | const aclnnTensorDescriptor | 输入 | 第一个输入张量的描述符，包含张量的形状、数据类型、数据格式和数据指针等信息 |
| x2 | const aclnnTensorDescriptor | 输入 | 第二个输入张量的描述符，描述方式同 x1 |
| y | aclnnTensorDescriptor | 输入/输出 | 输出张量的描述符，用于存储加法运算的结果 |
| workspaceSize | uint64_t* | 输出 | 返回算子执行所需的工作内存大小（字节） |

### 3.2 aclnnAdd 参数

| 参数名 | 类型 | 输入/输出 | 描述 |
|-------|------|---------|------|
| workspace | void* | 输入 | 工作内存指针，由 aclnnAddGetWorkspaceSize 获取大小后分配 |
| workspaceSize | uint64_t | 输入 | 工作内存大小，必须与 aclnnAddGetWorkspaceSize 返回值一致 |
| stream | void* | 输入 | 异步执行流，用于管理算子的异步执行和同步 |
| x1 | const aclnnTensorDescriptor | 输入 | 第一个输入张量的描述符 |
| x2 | const aclnnTensorDescriptor | 输入 | 第二个输入张量的描述符 |
| y | aclnnTensorDescriptor | 输入/输出 | 输出张量的描述符，存放计算结果 |

### 3.3 aclnnTensorDescriptor 结构体

```cpp
typedef struct {
    void* data;              // 数据指针，指向实际张量数据
    int64_t* shape;          // 形状数组，描述每个维度的大小
    int64_t shapeNum;        // 维度数量
    aclnnDataType dtype;     // 数据类型
    aclnnFormat format;      // 数据格式 (ND/NC1HWC0 等)
} aclnnTensorDescriptor;
```

#### 字段说明

| 字段 | 类型 | 描述 |
|------|------|------|
| data | void* | 指向张量数据的内存指针 |
| shape | int64_t* | 维度大小数组，如 {32, 64, 128} 表示三维张量 |
| shapeNum | int64_t | 维度数量，如 3 表示三维张量 |
| dtype | aclnnDataType | 数据类型，支持 ACLNN_DTYPE_FLOAT32、ACLNN_DTYPE_FLOAT16、ACLNN_DTYPE_INT32、ACLNN_DTYPE_INT8 等 |
| format | aclnnFormat | 数据格式，常用值包括 ACLNN_FORMAT_ND、ACLNN_FORMAT_NC1HWC0 等 |

---

## 4. 数据类型支持

### 4.1 支持的数据类型

| 数据类型 | aclnnDataType 常量 | 精度 |
|---------|-------------------|------|
| FP32 | ACLNN_DTYPE_FLOAT32 | 单精度浮点 |
| FP16 | ACLNN_DTYPE_FLOAT16 | 半精度浮点 |
| INT32 | ACLNN_DTYPE_INT32 | 32位整数 |
| INT8 | ACLNN_DTYPE_INT8 | 8位整数 |

### 4.2 支持的数据格式

| 格式 | aclnnFormat 常量 | 描述 |
|------|-----------------|------|
| ND | ACLNN_FORMAT_ND | N维数组格式，最通用 |
| NC1HWC0 | ACLNN_FORMAT_NC1HWC0 | 5D 张量格式，适配 AI Core |

---

## 5. 广播规则

aclnnAdd 支持 NumPy 风格的广播机制：

1. **维度对齐**: 从尾部维度开始比较两个输入的形状
2. **兼容条件**: 若对应维度大小相同或其中一个为 1，则兼容
3. **扩展策略**: 将维度为 1 的数组沿该维度扩展
4. **错误条件**: 若维度大小不同且都不为 1，则返回错误

### 5.1 广播示例

| x1 形状 | x2 形状 | 结果形状 | 说明 |
|--------|--------|---------|------|
| (3, 4) | (3, 4) | (3, 4) | 形状相同，直接对应元素相加 |
| (3, 1) | (1, 4) | (3, 4) | 广播后相加 |
| (4,) | (3, 4) | (3, 4) | 标量广播 |
| (2, 3, 4) | (3, 4) | (2, 3, 4) | 右侧广播 |

---

## 6. 错误码

| 错误码 | 值 | 描述 | 处理建议 |
|--------|---|------|---------|
| ACLNN_STATUS_SUCCESS | 0 | 操作成功 | 正常返回 |
| ACLNN_STATUS_INVALID_PARAM | 1 | 参数无效 | 检查输入参数有效性 |
| ACLNN_STATUS_NULL_PTR | 2 | 空指针 | 检查指针是否为 nullptr |
| ACLNN_STATUS_BAD_ALLOC | 3 | 内存分配失败 | 增加可用内存或重试 |
| ACLNN_STATUS_NOT_SUPPORT | 4 | 不支持的操作 | 检查数据类型和格式 |
| ACLNN_STATUS_EXEC_FAILED | 5 | 执行失败 | 检查算子状态 |

---

## 7. 使用示例

### 7.1 完整调用示例

```cpp
#include "aclnn.h"
#include <stdio.h>
#include <stdlib.h>

void test_aclnn_add() {
    // 1. 创建 Stream
    void* stream;
    aclnrtStreamCreate(&stream);

    // 2. 准备输入数据
    int64_t shape[] = {32, 64};
    int64_t shapeNum = 2;

    float* x1_data = (float*)aclnnMalloc(32 * 64 * sizeof(float));
    float* x2_data = (float*)aclnnMalloc(32 * 64 * sizeof(float));
    float* y_data = (float*)aclnnMalloc(32 * 64 * sizeof(float));

    // 初始化数据
    for (int i = 0; i < 32 * 64; i++) {
        x1_data[i] = (float)i;
        x2_data[i] = (float)(i * 2);
    }

    // 3. 创建 Tensor 描述符
    aclnnTensorDescriptor x1, x2, y;

    x1.data = x1_data;
    x1.shape = shape;
    x1.shapeNum = shapeNum;
    x1.dtype = ACLNN_DTYPE_FLOAT32;
    x1.format = ACLNN_FORMAT_ND;

    x2.data = x2_data;
    x2.shape = shape;
    x2.shapeNum = shapeNum;
    x2.dtype = ACLNN_DTYPE_FLOAT32;
    x2.format = ACLNN_FORMAT_ND;

    y.data = y_data;
    y.shape = shape;
    y.shapeNum = shapeNum;
    y.dtype = ACLNN_DTYPE_FLOAT32;
    y.format = ACLNN_FORMAT_ND;

    // 4. 获取工作内存大小
    uint64_t workspaceSize;
    aclnnAddGetWorkspaceSize(&x1, &x2, &y, &workspaceSize);

    // 5. 分配工作内存
    void* workspace = aclnnMalloc(workspaceSize);

    // 6. 执行算子
    aclnnStatus status = aclnnAdd(workspace, workspaceSize, stream, &x1, &x2, &y);

    if (status == ACLNN_STATUS_SUCCESS) {
        printf("Add算子执行成功\n");
    } else {
        printf("Add算子执行失败: %d\n", status);
    }

    // 7. 同步等待执行完成
    aclnrtStreamSynchronize(stream);

    // 8. 释放资源
    aclnnFree(workspace);
    aclnnFree(x1_data);
    aclnnFree(x2_data);
    aclnnFree(y_data);
    aclnrtStreamDestroy(stream);
}
```

### 7.2 广播场景示例

```cpp
void test_aclnn_add_broadcast() {
    void* stream;
    aclnrtStreamCreate(&stream);

    // x1: (3, 4)
    int64_t shape1[] = {3, 4};
    // x2: (1, 4) - 将在第一维广播
    int64_t shape2[] = {1, 4};

    // 创建描述符...
    aclnnTensorDescriptor x1, x2, y;
    // 设置 x1.shape = {3, 4}, x2.shape = {1, 4}
    // 结果 y.shape 将自动推导为 {3, 4}

    // 执行加法
    uint64_t workspaceSize;
    aclnnAddGetWorkspaceSize(&x1, &x2, &y, &workspaceSize);
    void* workspace = aclnnMalloc(workspaceSize);
    aclnnAdd(workspace, workspaceSize, stream, &x1, &x2, &y);

    aclnrtStreamSynchronize(stream);
    // 释放资源...
}
```

---

## 8. 性能优化建议

### 8.1 内存对齐

- 数据指针建议按 64 字节对齐
- 工作内存按 128 字节对齐
- 对齐可提升矢量指令访问效率

### 8.2 Stream 复用

- 重复使用同一 Stream 减少开销
- 批量提交多个算子到同一 Stream

### 8.3 异步执行

- 使用异步接口避免 CPU 等待
- 通过 aclnrtStreamSynchronize 控制同步点

---

## 9. 注意事项

1. **内存管理**: 输入输出内存由用户分配和释放，工作内存由 API 内部管理
2. **数据类型匹配**: 输入输出数据类型必须一致
3. **形状兼容性**: 输入形状必须满足广播规则
4. **Stream 同步**: 在读取输出前需确保算子执行完成
5. **错误处理**: 始终检查返回值并适当处理错误

---

## 10. 版本信息

| 版本 | 日期 | 修改内容 |
|------|------|---------|
| 1.0.0 | 2026-05-11 | 初始版本，定义基本 API 接口 |

---

**文档信息**

- 创建日期: 2026-05-11
- 文档版本: 1.0.0
