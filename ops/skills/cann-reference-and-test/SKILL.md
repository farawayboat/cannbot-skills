---
name: cann-reference-and-test
description: CANNBot TestDesigner Agent 支撑技能。基于算子规格（REQUIREMENTS.md）生成 CPU reference 实现、测试用例和对拍逻辑。对应 CANNBot 设计方案中 TestDesigner Agent 的 skill 需求，覆盖 math_semantics 映射、数值稳定性技巧、四类测试用例生成、对拍逻辑标准、Backward reference、测试种子管理。
---

# CANN Reference & Test 生成技能

> **严格按照 `ops-precision-standard` 精度标准实现**

## 核心定位

> **TestDesigner Agent 的核心 Skill** - 生成 CPU reference 和完整测试方案

本技能对应 CANNBot 设计方案中 `cann-reference-and-test` Skill 的完整实现，**严格遵循** `ops-precision-standard` 精度标准。

---

## 精度标准（严格按照 ops-precision-standard）

### 1. 标准类型

从 REQUIREMENTS.md 读取 `precision_standard` 字段确定使用哪种标准：

| 标准 | 类型 | Threshold 来源 | 使用场景 |
|------|------|---------------|----------|
| **community** | 单标杆 | ops-precision-standard/reference/float_compute_community.md | 开源验证 |
| **enterprise** | 双标杆 Ratio | ops-precision-standard/reference/float_compute.md | 商用验收 |

### 2. 误差指标定义

使用 **MERE/MARE** 指标：

```python
# 平均相对误差（MERE）
MERE = avg(|actual - golden| / (|golden| + 1e-7))

# 最大相对误差（MARE）
MARE = max(|actual - golden| / (|golden| + 1e-7))
```

### 3. 社区标准通过条件

调用 `/ops-precision-standard` 获取各 dtype 的 Threshold 值：

```python
# 判定条件（Threshold 值从 ops-precision-standard 获取）
threshold = get_threshold_from_standard(dtype, "community")
mare_threshold = 10 * threshold

is_pass = (mere < threshold) and (mare < mare_threshold)
```

### 4. 商用标准通过条件

| 精度等级 | 适用场景 | MARE Ratio | MERE Ratio | RMSE Ratio |
|---------|---------|-----------|-----------|-----------|
| **L0** | 常规算子 | ≤10 | ≤2 | ≤2 |
| **L1** | 重要算子 | ≤5 | ≤1.5 | ≤1.5 |
| **L2** | 关键算子 | ≤2 | ≤1.2 | ≤1.2 |

---

## 核心功能

### 1. math_semantics 映射

将 spec 中的数学语义精确转成 Python 实现，**严格遵循** REQUIREMENTS.md 中的 math_semantics。

### 2. 数值稳定性技巧

| 技巧 | 适用场景 | 实现方式 |
|------|---------|----------|
| **max-sub** | softmax、log_softmax | `exp(x - max(x))` |
| **log-sum-exp** | log(sum(exp(x))) | `max + log(sum(exp(x - max)))` |
| **eps 保护** | 除法、log、sqrt | `x / (y + eps)` |

### 3. 四类测试用例生成

- **random**: 随机 shape + dtype + 值域
- **boundary**: 边界 shape、极小维度
- **extreme**: 全零、全同值、NaN、Inf
- **dynamic_shape**: 可变维度组合

### 4. 对拍逻辑标准

使用 **MERE/MARE 指标**，**不是 allclose**：

```python
def compare_results(actual, expected, dtype, standard="community"):
    """按照 ops-precision-standard 进行对拍.

    Args:
        actual: NPU 输出
        expected: Reference 输出
        dtype: 数据类型
        standard: 精度标准（从 REQUIREMENTS.md 获取）
    """
    # 从 ops-precision-standard 获取阈值
    threshold = get_threshold_from_standard(dtype, standard)
    mare_threshold = 10 * threshold

    # 计算 MERE
    mere = np.mean(np.abs(actual - expected) / (np.abs(expected) + 1e-7))

    # 计算 MARE
    mare = np.max(np.abs(actual - expected) / (np.abs(expected) + 1e-7))

    return {
        "pass": (mere < threshold) and (mare < mare_threshold),
        "mere": mere,
        "mare": mare,
        "threshold": threshold,
        "mare_threshold": mare_threshold
    }
```

---

## 精度阈值获取

**重要**：Threshold 值必须从 `ops-precision-standard` skill 获取，不要硬编码。

```python
def get_threshold_by_dtype(dtype: np.dtype, standard: str = "community") -> float:
    """根据 dtype 和标准类型获取 Threshold.

    Args:
        dtype: 数据类型
        standard: 精度标准（community/enterprise），从 REQUIREMENTS.md 获取

    Returns:
        Threshold 值（从 ops-precision-standard 获取）

    Note:
        INT 类型返回 0（精确匹配）
        实际实现时调用 /ops-precision-standard skill 获取准确值
    """
    # INT 类型精确匹配
    if dtype.kind in ('i', 'u'):
        return 0.0

    # 从 ops-precision-standard 获取阈值
    # 示例（实际应调用 skill）：
    #   community: FP16=2^-10, BF16=2^-7, FP32=2^-13
    #   enterprise: 见 float_compute.md
    return get_from_precision_standard(dtype, standard)
```

### 标准选择流程

```
REQUIREMENTS.md
    │
    ├─ precision_standard: "community" → float_compute_community.md
    │
    └─ precision_standard: "enterprise" → float_compute.md (L0/L1/L2)
```

---

## 与其他组件的关系

| 组件 | 关系 | 说明 |
|------|------|------|
| `ops-precision-standard` | **严格遵循** | 所有阈值和精度标准从此 skill 获取 |
| `ascendc-st-design` | 并行 | ST 测试用例设计（aclnn 测试框架） |
| `pypto-golden-generate` | 参考模式 | Golden 生成模式参考 |

### 标准选择决策流程

```
REQUIREMENTS.md
    │
    ├─ precision_standard 字段
    │
    ├─ "community" → ops-precision-standard/reference/float_compute_community.md
    │                  ↓
    │              单标杆 Threshold (MERE < 2^-n, MARE < 10*2^-n)
    │
    └─ "enterprise" → ops-precision-standard/reference/float_compute.md
                       ↓
                   双标杆 Ratio (NPU误差 / Benchmark误差 < L0/L1/L2)
```

---

## 参考资料

| 参考 | 路径 | 说明 |
|------|------|------|
| 精度标准选择 | `ops-precision-standard/SKILL.md` | 决策树 |
| 社区标准 | `ops-precision-standard/reference/float_compute_community.md` | MERE/MARE Threshold |
| 商用标准 | `ops-precision-standard/reference/float_compute.md` | L0/L1/L2 分级 |
| 特殊场景 | `ops-precision-standard/reference/special_cases.md` | 小值域、INF/NAN |
