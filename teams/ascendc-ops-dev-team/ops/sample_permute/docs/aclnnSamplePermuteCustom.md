# aclnnSamplePermuteCustom

## 1. 产品支持情况

| 产品型号 | 芯片 | 支持情况 |
|---------|------|---------|
| Atlas A2 训练/推理系列 | Ascend910B | 支持 |

---

## 2. 功能说明

对二维输入矩阵执行转置，再将值 clamp 到 [-1, 1]，经线性缩放映射到 [0, 255]，四舍五入后转为 uint8 输出。

计算公式：

```
x_transpose = x.transpose(1, 0)            // [m, n] -> [n, m]
x_transpose = max(x_transpose, -1)
x_transpose = min(x_transpose, 1)
x_transpose = x_transpose * 0.5 + 0.5      // 映射到 [0, 1]
x_transpose = x_transpose * 255             // 映射到 [0, 255]
x_transpose = round(x_transpose)
y = x_transpose.to(uint8)
```

---

## 3. 函数原型

### 3.1 第一段接口：aclnnSamplePermuteCustomGetWorkspaceSize

```cpp
aclnnStatus aclnnSamplePermuteCustomGetWorkspaceSize(
    const aclTensor *x,
    const aclTensor *y,
    uint64_t *workspaceSize,
    aclOpExecutor **executor);
```

### 3.2 第二段接口：aclnnSamplePermuteCustom

```cpp
aclnnStatus aclnnSamplePermuteCustom(
    void *workspace,
    uint64_t workspaceSize,
    aclOpExecutor *executor,
    aclrtStream stream);
```

---

## 4. 参数说明

### 4.1 aclnnSamplePermuteCustomGetWorkspaceSize

| 参数名 | 输入/输出 | 类型 | 说明 |
|--------|----------|------|------|
| x | 输入 | const aclTensor * | 输入张量，2D，shape 为 [m, n]，dtype 为 float32 或 bfloat16。数据格式支持 ND。 |
| y | 输入 | const aclTensor * | 输出张量（需预分配），shape 为 [n, m]，dtype 为 uint8。数据格式支持 ND。 |
| workspaceSize | 输出 | uint64_t * | 返回需要在 Device 上分配的 workspace 大小。 |
| executor | 输出 | aclOpExecutor ** | 返回算子执行器，包含算子计算流程的上下文信息。 |

### 4.2 aclnnSamplePermuteCustom

| 参数名 | 输入/输出 | 类型 | 说明 |
|--------|----------|------|------|
| workspace | 输入 | void * | 在 Device 上分配的 workspace 内存地址。大小由第一段接口返回的 workspaceSize 确定。 |
| workspaceSize | 输入 | uint64_t | 在 Device 上分配的 workspace 大小，由第一段接口返回。 |
| executor | 输入 | aclOpExecutor * | 算子执行器，由第一段接口返回。 |
| stream | 输入 | aclrtStream | 指定算子执行的 AscendCL stream。 |

---

## 5. 返回值

| 返回值 | 说明 |
|--------|------|
| ACLNN_SUCCESS (0) | 成功 |
| 其他值 | 失败，具体错误码参见 AscendCL 错误码说明 |

---

## 6. 约束说明

- 输入 x 必须为 2D tensor，shape 为 [m, n]。
- 输入 x 的 dtype 支持 float32 和 bfloat16。
- 输出 y 必须为 2D tensor，shape 为 [n, m]，dtype 必须为 uint8。
- 输入和输出的数据格式均为 ND。
- 调用第二段接口前必须先调用第一段接口获取 workspaceSize 和 executor。
- workspace 需要在 Device 侧分配，大小不小于第一段接口返回的 workspaceSize。

---

## 7. 调用示例

<!-- TODO: 待开发完成后补充调用示例 -->

```cpp
// 示例占位，待补充
#include "aclnnop/aclnn_sample_permute_custom.h"

// 1. 创建输入输出 tensor
// aclTensor *x = ...;  // [m, n], float32
// aclTensor *y = ...;  // [n, m], uint8

// 2. 获取 workspace 大小
// uint64_t workspaceSize = 0;
// aclOpExecutor *executor = nullptr;
// aclnnSamplePermuteCustomGetWorkspaceSize(x, y, &workspaceSize, &executor);

// 3. 分配 workspace
// void *workspace = nullptr;
// aclrtMalloc(&workspace, workspaceSize, ACL_MEM_MALLOC_HUGE_FIRST);

// 4. 执行算子
// aclnnSamplePermuteCustom(workspace, workspaceSize, executor, stream);

// 5. 同步等待
// aclrtSynchronizeStream(stream);
```
