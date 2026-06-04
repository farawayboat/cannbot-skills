# 约束函数 assert 模板

`@solves` 函数在 `return` 前用 `assert` 表达核心约束不变量，引擎在因子值生成阶段自动拦截 `AssertionError`（跳过该组合并统计）。这样可以在约束函数内部完成自校验，无需额外引擎改动。

## assert 模板速查表

| target 后缀 | 必须 assert 的不变量 | 模板 |
|------------|---------------------|------|
| `.shape_list` | 所有 shape 广播兼容 | `assert _broadcast_result(shapes) is not None, f"not broadcast-compatible: {shapes}"` |
| `.shape` | `len(result)` 与预期维度一致 | `assert len(result) == expected_ndim, f"shape len {len(result)} != {expected_ndim}"` |
| `.dtype` | 等值约束时 `result == source` | `assert result == source_dtype, f"dtype {result} != {source_dtype}"` |
| `.length` | 非负且不超上界 | `assert 0 <= result <= upper_bound, f"length {result} out of [0, {upper_bound}]"` |
| `.value` | 在合法范围内 | `assert all(lo <= v <= hi for v in result), f"value out of range: {result}"` |
| `.dimensions` | 0 ≤ n ≤ 8 | `assert 0 <= result <= 8, f"dimensions {result} out of [0,8]"` |
| `.value_range` | 格式为 `[min, max]` 且 min ≤ max | `assert result[0] <= result[1], f"invalid range: {result}"` |

assert 消息必须包含实际值，便于定位问题（如 `f"shapes not broadcast-compatible: {shapes}"`）。

## 公共 assert（含 exist 检查的函数）

可选参数的约束函数需要先处理 `exist=False` 的情况：

```python
if not exist:
    return NOT_APPLICABLE
```

当 `exist=False` 时返回 `NOT_APPLICABLE`，引擎不对其做契约校验。

## 广播兼容性工具函数

```python
def _broadcast_result(shape_list):
    if not shape_list:
        return []
    result = list(shape_list[0])
    for s in shape_list[1:]:
        padded_s = [1] * (len(result) - len(s)) + list(s)
        padded_r = [1] * (len(s) - len(result)) + list(result)
        result = [max(a, b) for a, b in zip(padded_r, padded_s)]
    return result
```

## 完整示例（aclnnIndexPutImpl）

### indices.shape_list — 广播兼容性 assert

```python
@solves('indices.shape_list', sources=['selfRef.shape', 'indices.dimensions', 'indices.length'])
def solve_indices_shape_list(selfRef_shape, indices_dimensions, indices_length):
    # ... 生成 shapes ...
    if len(shapes) > 1:
        assert _broadcast_result(shapes) is not None, \
            f"not broadcast-compatible: {shapes}"
    return shapes
```

### values.dimensions — 维度范围 assert

```python
@solves('values.dimensions', sources=['selfRef.shape', 'indices.shape_list', 'indices.length'])
def solve_values_dimensions(selfRef_shape, indices_shape_list, indices_length):
    broadcast_ndim = max(len(s) for s in indices_shape_list) if indices_shape_list else 0
    remaining = max(len(selfRef_shape) - indices_length, 0)
    result = broadcast_ndim + remaining
    assert 0 <= result <= 8, f"values.dimensions={result} out of [0,8]"
    return result
```
