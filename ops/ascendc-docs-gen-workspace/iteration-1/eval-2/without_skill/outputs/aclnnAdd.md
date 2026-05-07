# aclnnAdd

## 功能说明

完成加法计算，支持逐元素相加，支持广播（broadcast）语义。

计算公式：

$$
out_i = self_i + \alpha \times other_i
$$

其中，$\alpha$ 为标量系数，当 $\alpha=1$ 时退化为普通加法。

## 函数原型

每个算子分为两段式接口，必须先调用"aclnnAddGetWorkspaceSize"接口获取计算所需 workspace 大小以及包含了算子计算流程的执行器，再调用"aclnnAdd"接口执行计算。

```cpp
aclnnStatus aclnnAddGetWorkspaceSize(
  const aclTensor  *self,
  const aclTensor  *other,
  const aclScalar  *alpha,
  aclTensor        *out,
  uint64_t         *workspaceSize,
  aclOpExecutor    **executor)
```

```cpp
aclnnStatus aclnnAdd(
  void           *workspace,
  uint64_t        workspaceSize,
  aclOpExecutor  *executor,
  aclrtStream     stream)
```

## aclnnAddGetWorkspaceSize

### 参数说明

| 参数名 | 输入/输出 | 描述 |
|--------|----------|------|
| self | 输入 | 第一个输入Tensor |
| other | 输入 | 第二个输入Tensor |
| alpha | 输入 | 加法系数 |
| out | 输出 | 输出Tensor |
| workspaceSize | 输出 | workspace大小 |
| executor | 输出 | 算子执行器 |

### 返回值

aclnnStatus：返回状态码。

## aclnnAdd

### 参数说明

| 参数名 | 输入/输出 | 描述 |
|--------|----------|------|
| workspace | 输入 | workspace内存地址 |
| workspaceSize | 输入 | workspace大小 |
| executor | 输入 | 算子执行器 |
| stream | 输入 | 执行Stream |

### 返回值

aclnnStatus：返回状态码。

## 约束说明

- 确定性说明：aclnnAdd默认确定性实现。

## 调用示例

```cpp
// aclnnAdd 示例代码
#include <acl/acl.h>
#include <acl/aclnn.h>

int main() {
    // 初始化ACL
    aclInit(nullptr);

    // 创建输入Tensor
    int64_t shape[] = {2, 3};
    aclTensor* self = aclCreateTensor(shape, 2, ACL_FLOAT, ACL_FORMAT_ND, nullptr, 2, nullptr);
    aclTensor* other = aclCreateTensor(shape, 2, ACL_FLOAT, ACL_FORMAT_ND, nullptr, 2, nullptr);

    // 创建输出Tensor
    aclTensor* out = aclCreateTensor(shape, 2, ACL_FLOAT, ACL_FORMAT_ND, nullptr, 2, nullptr);

    // 创建alpha标量
    aclScalar* alpha = aclCreateScalar(1.0f, ACL_FLOAT);

    // 获取workspace大小
    uint64_t workspaceSize = 0;
    aclOpExecutor* executor = nullptr;
    aclnnAddGetWorkspaceSize(self, other, alpha, out, &workspaceSize, &executor);

    // 申请device侧workspace内存
    void* workspace = nullptr;
    aclrtMalloc(&workspace, workspaceSize, ACL_MEM_MALLOC_HUGE_FIRST);

    // 创建Stream
    aclrtStream stream;
    aclrtCreateStream(&stream);

    // 执行算子
    aclnnAdd(workspace, workspaceSize, executor, stream);

    // 等待执行完成
    aclrtSynchronizeStream(stream);

    // 释放资源
    aclrtFree(workspace);
    aclDestroyTensor(self);
    aclDestroyTensor(other);
    aclDestroyTensor(out);
    aclDestroyScalar(alpha);
    aclDestroyOpExecutor(executor);
    aclrtDestroyStream(stream);

    aclFinalize();
    return 0;
}
```