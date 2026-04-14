---
name: cann-reference-and-test
description: CANNBot TestDesigner Agent 支撑技能。基于算子规格（REQUIREMENTS.md）生成 CPU reference 实现、测试用例和对拍逻辑。对应 CANNBot 设计方案中 TestDesigner Agent 的 skill 需求，覆盖 math_semantics 映射、数值稳定性技巧、四类测试用例生成、对拍逻辑标准、Backward reference、测试种子管理。
---

# CANN Reference & Test 生成技能

## 核心定位

> **TestDesigner Agent 的核心 Skill** - 生成 CPU reference 和完整测试方案

本技能对应 CANNBot 设计方案中 `cann-reference-and-test` Skill 的完整实现，支撑 TestDesigner Agent 完成以下工作：

1. **math_semantics 映射**：将 spec 中的数学语义精确转成 Python 实现
2. **数值稳定性技巧**：max-sub、log-sum-exp、重标定、Kahan 求和等技巧的实现模式
3. **四类测试用例生成**：random、boundary、extreme、dynamic_shape 的生成规范
4. **对拍逻辑标准**：`allclose` / `cosine_similarity` / `max_abs_diff` 等指标的选择规则
5. **Backward reference**：前向与反向 reference 的配对生成、gradient check 实现
6. **测试种子管理**：固定随机种子策略，确保测试可复现

---

## 工作流程

```
REQUIREMENTS.md 输入
    ↓
【阶段 1】需求解析
    - 提取算子规格、数学公式、输入输出规格
    - 确定数据类型支持、精度要求、边界条件
    ↓
【阶段 2】Reference 实现
    - 生成前向 reference.py
    - 实现数值稳定性技巧（如需要）
    - 生成 backward reference（如需要）
    ↓
【阶段 3】测试用例设计
    - 生成 random 测试用例（50-100 个）
    - 生成 boundary 测试用例（30-50 个）
    - 生成 extreme 测试用例（20-30 个）
    - 生成 dynamic_shape 测试用例（20-30 个）
    ↓
【阶段 4】对拍逻辑实现
    - 实现对拍脚本 compare_result.py
    - 实现 gen_test_data.py 数据生成脚本
    ↓
【阶段 5】验证报告生成
    - 生成 validation_report.json 模板
```

---

## 知识域

### 1. math_semantics 映射

#### 1.1 映射原则

| 规则 | 说明 |
|------|------|
| 精确映射 | 逐字逐句实现 spec 中的数学公式 |
| 完整实现 | 不省略任何中间步骤 |
| 类型保留 | 保持 spec 中的 dtype 语义 |

#### 1.2 常见算子映射模式

| 算子 | NumPy/PyTorch 实现 | 注意事项 |
|------|-------------------|----------|
| add | `x + y` | 广播规则 |
| mul | `x * y` | 逐元素乘法 |
| matmul | `np.matmul` 或 `@` | 矩阵乘法 |
| sum | `np.sum(x, axis=axis, keepdims=keepdims)` | axis、keepdims 参数 |
| mean | `np.mean(x, axis=axis, keepdims=keepdims)` | 同上 |
| max | `np.max(x, axis=axis, keepdims=keepdims)` | 同上 |
| softmax | `np.exp(x - np.max(x, axis=axis, keepdims=True)) / np.sum(...)` | **必须 max-sub** |
| layer_norm | `(x - mean) / np.sqrt(var + eps)` | 数值稳定 |
| sqrt | `np.sqrt(np.maximum(x, 0))` | 非负保护 |
| log | `np.log(np.maximum(x, eps))` | 零保护 |

#### 1.3 Reduce 映射规则

```python
# 单维度归约
def reduce_sum(x, axis, keepdims=False):
    return np.sum(x, axis=axis, keepdims=keepdims)

# 多维度归约
def reduce_sum_multi(x, axes, keepdims=False):
    return np.sum(x, axis=axes, keepdims=keepdims)

# 带 index 的归约（如 argmax）
def argmax(x, axis):
    return np.argmax(x, axis=axis)
```

#### 1.4 Broadcast 映射规则

```python
# 广播加法
def add(x, y):
    # NumPy 自动处理广播
    return x + y

# 显式广播处理（如需要手动对齐）
def add_explicit(x, y):
    # 确保形状兼容
    return np.broadcast_arrays(x, y)[0] + np.broadcast_arrays(x, y)[1]
```

---

### 2. 数值稳定性技巧

#### 2.1 技巧索引表

| 技巧 | 适用场景 | 实现方式 |
|------|---------|----------|
| **max-sub** | softmax、log_softmax | `exp(x - max(x))` |
| **log-sum-exp** | log(sum(exp(x))) | `max + log(sum(exp(x - max)))` |
| **重标定** | 除法归一化 | `x / (sum + eps)` |
| **Kahan 求和** | 高精度归约 | 补偿求和算法 |
| **eps 保护** | 除法、log、sqrt | `x / (y + eps)`、`log(x + eps)` |
| **clamp 保护** | sqrt、abs | `sqrt(max(x, 0))` |

#### 2.2 max-sub 模板

**适用场景**：softmax、log_softmax 等 exp 操作

```python
def softmax(x, axis=-1):
    """Softmax with max-sub numerical stability.

    数学公式：softmax(x_i) = exp(x_i) / sum(exp(x_j))

    数值稳定实现：
        1. 减去最大值防止溢出
        2. exp 操作在更小范围内进行
    """
    # 减去最大值
    max_x = np.max(x, axis=axis, keepdims=True)
    x_stable = x - max_x

    # exp 和 sum
    exp_x = np.exp(x_stable)
    sum_exp = np.sum(exp_x, axis=axis, keepdims=True)

    return exp_x / sum_exp
```

#### 2.3 log-sum-exp 模板

**适用场景**：log(softmax)、log-likelihood

```python
def logsumexp(x, axis=-1):
    """Numerically stable log(sum(exp(x))).

    数学公式：log(sum(exp(x)))

    使用 log-sum-exp 技巧：
        log(sum(exp(x))) = max + log(sum(exp(x - max)))
    """
    max_x = np.max(x, axis=axis, keepdims=True)
    return max_x + np.log(np.sum(np.exp(x - max_x), axis=axis, keepdims=True))
```

#### 2.4 Kahan 求和模板

**适用场景**：需要高精度的归约操作

```python
def kahan_sum(x, axis=None):
    """Kahan compensated summation for high precision.

    适用场景：FP16 归约、大量小数累加
    """
    if axis is None:
        # 单维 Kahan 求和
        s = 0.0
        c = 0.0  # 补偿项
        for xi in np.nditer(x):
            y = xi - c
            t = s + y
            c = (t - s) - y
            s = t
        return s
    else:
        # 多轴 Kahan 求和（需要沿轴循环）
        result = np.zeros(x.shape[:axis] + x.shape[axis+1:])
        for idx in np.ndindex(result.shape):
            slice_idx = idx[:axis] + (slice(None),) + idx[axis:]
            result[idx] = kahan_sum(x[slice_idx])
        return result
```

#### 2.5 eps 保护模板

```python
# 除法保护
def safe_divide(a, b, eps=1e-8):
    """带零保护的除法."""
    return a / (b + eps)

# log 保护
def safe_log(x, eps=1e-8):
    """带零保护的对数."""
    return np.log(np.maximum(x, eps))

# sqrt 保护
def safe_sqrt(x):
    """非负保护的平方根."""
    return np.sqrt(np.maximum(x, 0))
```

---

### 3. 四类测试用例生成

#### 3.1 Random 测试用例

**设计原则**：
- 覆盖所有支持的 dtype
- 覆盖常见网络 shape
- 覆盖不同值域
- 固定随机种子

**生成规范**：

```yaml
random:
  dtype_coverage: [float16, float32, bfloat16]
  shape_patterns:
    - small: [8, 16], [16, 32]
    - medium: [64, 128], [128, 256]
    - large: [512, 1024], [1024, 2048]
    - 1d_flat: [1024], [4096]
    - 4d_conv: [1, 64, 56, 56], [4, 128, 28, 28]
  value_ranges:
    - normal: [-1, 1], [0, 1]
    - wide: [-100, 100]
    - small: [1e-6, 1e-3]
  random_seed: 42
  count: 50-100
```

#### 3.2 Boundary 测试用例

**设计原则**：
- 最小合法 shape
- 单元素/单维度边界
- 对齐/非对齐边界
- dtype 转换边界

**生成规范**：

```yaml
boundary:
  minimal_shapes:
    - [1], [1, 1], [1, 1, 1]
    - [2], [3], [5]  # 非对齐
  single_dimension:
    - [1, 1024], [1024, 1]
    - [1, 1, 256], [256, 1, 1]
  alignment_boundary:
    - [16], [32], [64]  # 32字节对齐
    - [17], [33], [65]  # 非对齐
  extreme_aspect_ratios:
    - [1, 65536], [65536, 1]
  count: 30-50
```

#### 3.3 Extreme 测试用例

**设计原则**：
- 全零/全同值
- NaN/Inf
- 极大/极小值
- 精度边界值

**生成规范**：

```yaml
extreme:
  special_values:
    - all_zeros: np.zeros(...)
    - all_ones: np.ones(...) * 0.5
    - all_same: np.full(...) * value
  nan_inf:
    - with_nan: 插入 np.nan
    - with_inf: 插入 np.inf
    - with_neg_inf: 插入 -np.inf
  dtype_limits:
    - max_value: np.finfo(dtype).max
    - min_value: np.finfo(dtype).min
    - smallest_positive: np.finfo(dtype).tiny
  near_zero:
    - tiny: np.full(..., 1e-6)
    - subnormal: 接近 subnormal 范围
  count: 20-30
```

#### 3.4 Dynamic Shape 测试用例

**设计原则**：
- 覆盖动态轴
- 测试不同维度组合
- 验证 shape 推导

**生成规范**：

```yaml
dynamic_shape:
  dynamic_axes: ["B", "M", "N"]  # 从 REQUIREMENTS.md 提取
  sampling_strategy:
    B: [1, 4, 16, 32, 64]
    M: [64, 128, 256, 512, 1024, 2048]
    N: [64, 128, 256, 512, 1024, 2048]
  combinatorial:
    - full_cartesian: 少量关键维度
    - pairwise: 大部分维度组合
    - random_sampling: 高维度场景
  count: 20-30
```

---

### 4. 对拍逻辑标准

#### 4.1 指标选择规则

| 场景 | 推荐指标 | 理由 |
|------|---------|------|
| 逐元素比较 | `allclose` | 综合容差判断 |
| 大向量比较 | `cosine_similarity` | 方向一致性 |
| 容忍个别极值 | `max_abs_diff` | 最大误差控制 |
| 梯度验证 | 有限差分 | 梯度正确性 |

#### 4.2 容差选择（参考 ops-precision-standard）

```python
def get_tolerance(dtype: np.dtype) -> tuple:
    """根据 dtype 获取容差."""
    tolerance_map = {
        np.float16: (1e-3, 1e-4),    # rtol, atol
        np.float32: (1e-5, 1e-6),
        np.bfloat16: (1e-2, 1e-3),
        np.int8: (0, 0),
        np.int16: (0, 0),
        np.int32: (0, 0),
    }
    return tolerance_map.get(dtype, (1e-5, 1e-6))
```

#### 4.3 对拍实现

```python
def compare(
    actual: np.ndarray,
    expected: np.ndarray,
    dtype: np.dtype,
    method: str = "allclose"
) -> dict:
    """对拍结果比较.

    Args:
        actual: NPU 输出
        expected: Reference 输出
        dtype: 数据类型
        method: 比对方法（allclose/cosine/max_diff）

    Returns:
        对拍结果字典
    """
    rtol, atol = get_tolerance(dtype)

    if method == "allclose":
        close = np.allclose(actual, expected, rtol=rtol, atol=atol)
        max_diff = np.max(np.abs(actual - expected))
        return {"pass": close, "max_diff": max_diff}

    elif method == "cosine":
        sim = cosine_similarity(actual, expected)
        return {"pass": sim > 0.999, "similarity": sim}

    elif method == "max_diff":
        max_diff = np.max(np.abs(actual - expected))
        return {"pass": max_diff < atol, "max_diff": max_diff}
```

---

### 5. Backward Reference

#### 5.1 配对生成规则

| 前向算子 | Backward 要点 |
|---------|-------------|
| elementwise (add, mul) | 链式法则直接应用 |
| reduction (sum, mean) | 广度到输入 shape |
| softmax | 需要 forward 的输出 |
| matmul | 分别对两个输入求导 |

#### 5.2 Gradient Check 实现

```python
def gradient_check(
    forward_func: callable,
    backward_func: callable,
    x: np.ndarray,
    eps: float = 1e-5
) -> bool:
    """使用有限差分验证梯度正确性.

    Args:
        forward_func: 前向函数
        backward_func: 反向函数
        x: 输入点
        eps: 差分步长

    Returns:
        梯度是否正确
    """
    # 前向计算
    y = forward_func(x)

    # 创建输出梯度（全1）
    grad_output = np.ones_like(y)

    # 解析梯度
    grad_analytical = backward_func(x, grad_output)

    # 数值梯度（中心差分）
    grad_numerical = np.zeros_like(x)
    it = np.nditer(x, flags=['multi_index'])
    while not it.finished:
        idx = it.multi_index
        x_plus = x.copy()
        x_minus = x.copy()
        x_plus[idx] += eps
        x_minus[idx] -= eps

        y_plus = forward_func(x_plus)
        y_minus = forward_func(x_minus)

        grad_numerical[idx] = (y_plus - y_minus) / (2 * eps)
        it.iternext()

    # 比较
    rtol, atol = get_tolerance(x.dtype)
    return np.allclose(grad_analytical, grad_numerical, rtol=rtol, atol=atol)
```

---

### 6. 测试种子管理

#### 6.1 种子策略

```python
# 全局种子设置
np.random.seed(42)
torch.manual_seed(42)  # 如使用 PyTorch

# 确保每次运行结果一致
# 便于问题复现和调试
```

#### 6.2 可复现性保证

```python
class TestGenerator:
    """可复现的测试用例生成器."""

    def __init__(self, seed: int = 42):
        self.seed = seed
        self.rng = np.random.RandomState(seed)

    def generate_random(self, shape, dtype, value_range):
        """生成随机数据（使用固定种子）."""
        low, high = value_range
        return self.rng.uniform(low, high, size=shape).astype(dtype)
```

---

## 输出规范

### 文件结构

```
ops/{operator_name}/tests/
├── reference.py                  # CPU reference 实现
├── test_cases.yaml               # 测试用例定义
├── validation_report.json        # 验证报告模板
└── scripts/
    ├── gen_test_data.py          # 测试数据生成脚本
    └── compare_result.py         # 对拍脚本
```

### reference.py 模板

```python
#!/usr/bin/env python3
"""{operator_name} CPU Reference 实现.

基于 REQUIREMENTS.md 生成
生成时间：{timestamp}
"""

import numpy as np
from typing import Optional, Tuple, List


def {operator_name}_reference(
    x: np.ndarray,
    dtype: np.dtype = np.float32,
    **kwargs
) -> np.ndarray:
    """{operator_name} CPU reference 实现.

    数学公式：
        {formula_from_requirements}

    Args:
        x: 输入 tensor
        dtype: 输出数据类型
        **kwargs: 其他参数

    Returns:
        输出 tensor
    """
    # 实现数学语义
    # 应用数值稳定性技巧（如需要）
    pass


# Backward（如需要）
def {operator_name}_backward_reference(
    x: np.ndarray,
    grad_output: np.ndarray,
    **kwargs
) -> np.ndarray:
    """{operator_name} backward reference."""
    pass


# 验证入口
if __name__ == "__main__":
    test_input = np.random.randn(4, 4).astype(np.float32)
    result = {operator_name}_reference(test_input)
    print(f"Reference output: {result}")
```

---

## 与其他组件的关系

| 组件 | 关系 | 说明 |
|------|------|------|
| `ops-precision-standard` | 依赖 | 获取精度标准 |
| `ascendc-st-design` | 并行 | ST 测试用例设计（aclnn 测试框架） |
| `ascendc-whitebox-design` | 并行 | 白盒测试（基于源码） |
| `pypto-golden-generate` | 参考模式 | Golden 生成模式参考 |

---

## 参考资料

| 参考 | 路径 |
|------|------|
| 精度标准 | `ops-precision-standard/reference/` |
| 需求模板 | `ascendc-docs-gen/references/requirement-analysis-template.md` |
| Golden 模板 | `pypto-golden-generate/templates/golden-template.py` |
| ST 测试设计 | `ascendc-st-design/SKILL.md` |
