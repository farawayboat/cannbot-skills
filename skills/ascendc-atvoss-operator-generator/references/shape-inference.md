# Shape 推导规则详解

## 三种推导关系总结

```
┌─────────────────────────────────────────────────────────────┐
│                      atvoss 算子分类                         │
├───────────────┬──────────────────┬──────────────────────────┤
│  Elementwise  │    Broadcast     │        Reduce            │
│  输出=输入    │   输出=broadcast  │     输出=输入(轴归约)    │
└───────────────┴──────────────────┴──────────────────────────┘
```

## Elementwise Shape 规则

**规则**：输出 shape 与输入 shape 完全相同

```
输入:  Tensor(shape=(D0, D1, ..., Dn))
输出:  Tensor(shape=(D0, D1, ..., Dn))

示例:
  input:  (3, 4, 5)
  output: (3, 4, 5)  # 相同
```

## Broadcast Shape 规则

**规则**：从右向左对齐，短 shape 补 1，结果取最大值

### 详细算法

1. 令 `a_ndims = len(shape_a)`, `b_ndims = len(shape_b)`
2. 令 `n = max(a_ndims, b_ndims)`
3. 在两个 shape 左边补 1 直到长度为 n
4. 对于每个维度 i，结果为 `max(shape_a[i], shape_b[i])`
5. 若任一维度为 0 且另一维度不为 0，则该维度无法广播

### 示例

```
Case 1: (3, 4) + (4,)
  补1:   (3, 4) + (1, 4)
  结果:  (3, 4)

Case 2: (3, 1, 4) + (1, 2, 4)
  补1:   (3, 1, 4) + (1, 2, 4)
  结果:  (3, 2, 4)

Case 3: (2, 3, 4) + (4,)
  补1:   (2, 3, 4) + (1, 1, 4)
  结果:  (2, 3, 4)

Case 4: 无法广播
  (3, 4) + (2, 4) -> Error: 3 != 2 且都不是1
```

## Reduce Shape 规则

**规则**：沿指定 axis 归约后，该维度变为 1（或被移除）

### 归约轴处理

- `axis=0`: 沿第一维归约 → 第一维变为 1
- `axis=[0,2]`: 沿多个维归约 → 这些维都变为 1
- `keepdims=true`: 归约后维度保持为 1
- `keepdims=false`: 归约后维度直接移除

### 示例

```
输入: (3, 4, 5)

axis=0, keepdims=true  -> (1, 4, 5)
axis=0, keepdims=false -> (4, 5)

axis=1, keepdims=true  -> (3, 1, 5)
axis=1, keepdims=false -> (3, 5)

axis=[0,2], keepdims=true  -> (1, 4, 1)
axis=[0,2], keepdims=false -> (4,)

axis=-1 (最后维), keepdims=true  -> (3, 4, 1)
axis=-1 (最后维), keepdims=false -> (3, 4)
```

## 快速查询表

| 类型 | 判断条件 | 输出 Shape |
|------|---------|-----------|
| Elementwise | 单输入，输出=输入 | `output = input` |
| Broadcast | 多输入，需扩展对齐 | `output = broadcast(input1, input2)` |
| Reduce | 有 axis 参数，维度减小 | `output = reduce(input, axis)` |

## 代码判断逻辑

```python
def infer_shape(atvoss_type, input_shapes, axis=None, keepdims=True):
    if atvoss_type == "elementwise":
        return input_shapes[0]

    elif atvoss_type == "broadcast":
        return broadcast_shape(input_shapes[0], input_shapes[1])

    elif atvoss_type == "reduce":
        input_shape = input_shapes[0]
        if keepdims:
            result = [1 if i in axis else d for i, d in enumerate(input_shape)]
        else:
            result = [d for i, d in enumerate(input_shape) if i not in axis]
        return tuple(result)
```
