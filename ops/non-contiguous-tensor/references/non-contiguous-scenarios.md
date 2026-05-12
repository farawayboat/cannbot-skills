# 非连续 Tensor 场景详细说明

本文档详细说明四种非连续 Tensor 场景的生成原理、参数提取方法和使用示例。

## Tensor 连续性判断

**连续 Tensor 条件**：
```
stride[i] = stride[i+1] * size[i+1]  (对于所有 i)
```

**非连续 Tensor**：strides 不满足上述条件。

## 场景 A：Transpose（转置）

### 原理

构造存储形状为 view_shape 转置的 Tensor，然后进行转置操作。

### 生成步骤

1. 计算 storage_shape：`storage_shape = view_shape[::-1]`
2. 构造连续 Tensor：`storage_tensor = torch.randn(*storage_shape)`
3. 转置操作：`non_contiguous_tensor = storage_tensor.transpose(dim0, dim1)`
4. 提取参数

### 示例

**目标**：生成 view_shape=[2,3] 的非连续 Tensor

```python
import torch

# 1. 构造 storage_shape=[3,2] 的连续 Tensor
storage_tensor = torch.randn(3, 2)

# 2. 转置得到 view_shape=[2,3] 的非连续 Tensor
non_contiguous_tensor = storage_tensor.transpose(0, 1)

# 3. 提取参数
storage_shape = list(storage_tensor.shape)  # [3, 2]
offsets = non_contiguous_tensor.storage_offset()  # 0
strides = list(non_contiguous_tensor.stride())  # [1, 2]

print(f"view_shape: {list(non_contiguous_tensor.shape)}")  # [2, 3]
print(f"storage_shape: {storage_shape}")  # [3, 2]
print(f"offsets: {offsets}")  # 0
print(f"strides: {strides}")  # [1, 2]
```

**验证非连续性**：
- 连续条件：stride[0] = stride[1] * size[1] = 1 * 3 = 3
- 实际：stride[0] = 1 ≠ 3
- 结论：非连续

### 多维转置

```python
# 3维转置
view_shape = [2, 3, 4]
storage_tensor = torch.randn(4, 3, 2)  # storage_shape=[4,3,2]
non_contiguous_tensor = storage_tensor.permute(2, 1, 0)  # 转置所有维度

# 结果
view_shape: [2, 3, 4]
storage_shape: [4, 3, 2]
strides: [1, 4, 12]  # 非连续
```

## 场景 B：Broadcast（广播）

### 原理

使用 torch.as_strided 方法，强制 strides 全为 0。

### 生成步骤

1. 构造单个元素：`storage_tensor = torch.randn(1)`
2. 使用 as_strided：`torch.as_strided(storage_tensor, size=view_shape, stride=[0]*len(view_shape))`
3. 提取参数

### 示例

```python
import torch

# 1. 构造单个元素
storage_tensor = torch.randn(1)

# 2. 使用 as_strided 构造广播 Tensor
non_contiguous_tensor = torch.as_strided(
    storage_tensor, 
    size=[2, 3], 
    stride=[0, 0]
)

# 3. 提取参数
storage_shape = [1]
offsets = 0
strides = [0, 0]

print(f"view_shape: {list(non_contiguous_tensor.shape)}")  # [2, 3]
print(f"storage_shape: {storage_shape}")  # [1]
print(f"strides: {strides}")  # [0, 0]
```

**特点**：
- 所有元素指向同一存储位置
- strides 全为 0
- 常用于广播场景测试

## 场景 C：Slice（切片）

### 原理

通过切片操作生成非连续 Tensor。

### 场景覆盖表

| 起始点 | 步长 | 切片表达式 | 连续性 | 是否保留 |
|-------|------|-----------|--------|---------|
| 0 | 1 | `a[0:6:1]` | 连续 | ✓（需保留） |
| 0 | 2 | `a[0:6:2]` | 非连续 | ✓ |
| 2 | 1 | `a[2:8:1]` | 连续 | ✓（需保留） |
| 2 | 2 | `a[2:8:2]` | 非连续 | ✓ |

### 重要说明

**步长为 1 生成的连续 Tensor 也需要保留**，这是有效的测试场景。

### 示例

**目标**：生成 view_shape=[3] 的切片 Tensor

```python
import torch

# 构造足够大的 storage_tensor
storage_tensor = torch.randn(10)

# 场景1：起始点=0，步长=1（连续）
tensor1 = storage_tensor[0:3:1]
# storage_shape=[10], offsets=0, strides=[1]

# 场景2：起始点=0，步长=2（非连续）
tensor2 = storage_tensor[0:6:2]
# storage_shape=[10], offsets=0, strides=[2]

# 场景3：起始点=2，步长=1（连续）
tensor3 = storage_tensor[2:5:1]
# storage_shape=[10], offsets=2, strides=[1]

# 场景4：起始点=2，步长=2（非连续）
tensor4 = storage_tensor[2:8:2]
# storage_shape=[10], offsets=2, strides=[2]
```

### 多维切片

```python
# 2维切片
storage_tensor = torch.randn(10, 10)
non_contiguous = storage_tensor[0:6:2, 2:8:2]
# view_shape=[3, 3]
# strides=[2, 20]（非连续）
```

## 场景 D：AsStrided

### 原理

使用 torch.as_strided 方法随机构造指定 view_shape 的非连续 Tensor。

### 约束条件

```
max_index = sum((size[i] - 1) * stride[i]) < storage_size
```

### 生成步骤

1. 随机生成 strides（需满足约束）
2. 计算最大索引，反推 storage_size
3. 使用 as_strided 构造 Tensor

### 示例

```python
import torch

# 目标 view_shape=[2,3]
view_shape = [2, 3]

# 随机生成 strides（从后向前）
strides = []
stride = 1
for i in range(len(view_shape) - 1, -1, -1):
    if i == len(view_shape) - 1:
        strides.insert(0, 2)  # 最后一维 stride=2
    else:
        min_stride = view_shape[i + 1] * strides[0]
        strides.insert(0, min_stride * 2)  # stride=6

# strides = [6, 2]

# 计算最大索引
max_index = (view_shape[0] - 1) * strides[0] + (view_shape[1] - 1) * strides[1]
# max_index = 1*6 + 2*2 = 10

# storage_size > max_index
storage_size = 20

# 构造 Tensor
storage_tensor = torch.randn(storage_size)
non_contiguous_tensor = torch.as_strided(
    storage_tensor,
    size=view_shape,
    stride=strides
)

print(f"view_shape: {list(non_contiguous_tensor.shape)}")  # [2, 3]
print(f"storage_shape: [{storage_size}]")  # [20]
print(f"strides: {strides}")  # [6, 2]
```

## 参数提取方法

### storage_shape

```python
# 方法1：从 storage tensor 获取
storage_shape = list(storage_tensor.shape)

# 方法2：从 view tensor 的 storage 获取
storage_shape = list(non_contiguous_tensor.storage().size())
```

### offsets

```python
# 方法：使用 storage_offset()
offsets = non_contiguous_tensor.storage_offset()
```

### strides

```python
# 方法：使用 stride()
strides = list(non_contiguous_tensor.stride())
```

## 用例参数映射

生成的参数需要映射到用例中的字段：

| 参数名称 | 用例字段名 |
|---------|-----------|
| storage_shape | tensor_storage_shapes |
| offsets | tensor_view_offsets |
| strides | tensor_view_strides |

## 示例输出

```yaml
non_contiguous_tensor:
  operator_name: aclnnAdd
  view_shape: [2, 3]
  
  transpose:
    tensor_storage_shape: [3, 2]
    tensor_view_offsets: 0
    tensor_view_strides: [1, 3]
    
  broadcast:
    tensor_storage_shape: [1]
    tensor_view_offsets: 0
    tensor_view_strides: [0, 0]
    
  slice:
    start_0_step_1:
      tensor_storage_shape: [10]
      tensor_view_offsets: 0
      tensor_view_strides: [1]
    start_0_step_2:
      tensor_storage_shape: [10]
      tensor_view_offsets: 0
      tensor_view_strides: [2]
      
  asstrided:
    tensor_storage_shape: [20]
    tensor_view_offsets: 0
    tensor_view_strides: [6, 2]
```